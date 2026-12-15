"""Tests del oráculo de verdad independiente sobre DuckDB (T5.5a1)."""

import time
from pathlib import Path

import duckdb
import pytest
from pydantic import ValidationError

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.tools import (
    AggregateArgs,
    BudgetPacingArgs,
    CheckTrackingArgs,
    ComparePeriodsArgs,
    DecomposeMetricArgs,
    GetMetricsArgs,
    GetWeeklySeriesArgs,
    aggregate,
    budget_pacing,
    check_tracking,
    compare_periods,
    decompose_metric,
    get_metrics,
    get_weekly_series,
)
from campaignpilot.evaluation.oracle import OracleValue, truth, within_tolerance
from campaignpilot.scenarios import load_scenarios, materialize
from campaignpilot.store import load_world

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS_V0 = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"
TEST_V1 = ROOT / "eval" / "scenarios" / "test_v1.yaml"
CALIBRATION_DEMO_DEV = ROOT / "eval" / "scenarios" / "calibration_demo_dev.yaml"

_CA1_COMPARE_ENTITIES = (
    "all",
    "meta",
    "cmp_06",
    "meta|device=mobile",
    "all|weekday=fri",
    "all|channel=meta",
    "cmp_06|hour=10",
)
_CA1_BASE_METRICS = [
    "spend",
    "clicks",
    "conversions",
    "ctr",
    "cpc",
    "cvr",
    "cpa",
    "roas",
    "conversion_value",
]
_CA1_SHOP_METRICS = ["revenue", "shop_orders"]
_CA1_AGGREGATES = (
    ("all", "weekday", "spend"),
    ("all", "hour", "spend"),
    ("all", "device", "cpa"),
    ("all", "channel", "conversions"),
    ("meta", "campaign", "spend"),
)


def _load_scenario_conn(path: Path, scenario_id: str):
    """Materializa un escenario en DuckDB en memoria y devuelve `(conn, truth)`."""
    spec = next(item for item in load_scenarios(path) if item.scenario_id == scenario_id)
    world, ground_truth = materialize(spec)
    return load_world(world), ground_truth


def _make_minimal_conn() -> duckdb.DuckDBPyConnection:
    """Crea una conexión DuckDB mínima en memoria con el esquema público vacío."""
    conn = duckdb.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE campaigns (
            campaign_id VARCHAR,
            name VARCHAR,
            channel VARCHAR,
            objective VARCHAR,
            daily_budget DOUBLE,
            start_date DATE,
            end_date DATE
        );
        CREATE TABLE ad_metrics_daily (
            date DATE,
            campaign_id VARCHAR,
            device VARCHAR,
            spend DOUBLE,
            impressions BIGINT,
            clicks BIGINT,
            conversions BIGINT,
            conversion_value DOUBLE
        );
        CREATE TABLE ad_metrics_hourly (
            ts TIMESTAMP,
            campaign_id VARCHAR,
            device VARCHAR,
            spend DOUBLE,
            impressions BIGINT,
            clicks BIGINT,
            conversions BIGINT,
            conversion_value DOUBLE
        );
        CREATE TABLE shop_orders_daily (
            date DATE,
            channel VARCHAR,
            orders BIGINT,
            revenue DOUBLE
        );
        """
    )
    return conn


@pytest.mark.parametrize("scenario_id", ["sc_001", "sc_003", "sc_004", "sc_006"])
def test_ca1_cross_validation_against_agent_tools(scenario_id: str):
    """CA-1: cada entrada del libro generada por las herramientas de A coincide con el oráculo."""
    conn, _ = _load_scenario_conn(SCENARIOS_V0, scenario_id)
    try:
        ledger = EvidenceLedger()
        for entity in _CA1_COMPARE_ENTITIES:
            metrics = list(_CA1_BASE_METRICS)
            if entity in {"all", "meta"}:
                metrics.extend(_CA1_SHOP_METRICS)
            compare_periods(
                conn,
                ledger,
                ComparePeriodsArgs(
                    entity=entity,
                    current="2026-W48",
                    reference="2026-W47",
                    metrics=metrics,
                ),
            )
        for scope, dim, metric in _CA1_AGGREGATES:
            aggregate(
                conn,
                ledger,
                AggregateArgs(
                    scope_entity=scope,
                    period="2026-W48",
                    dim=dim,
                    metric=metric,
                ),
            )
        for entity in ("cmp_06", "all"):
            for metric in ("cpa", "roas"):
                decompose_metric(
                    conn,
                    ledger,
                    DecomposeMetricArgs(
                        entity=entity,
                        current="2026-W48",
                        reference="2026-W47",
                        metric=metric,
                    ),
                )
        for period in ("2026-W48", "2026-11-02..2026-11-08", "2026-11-25"):
            budget_pacing(
                conn,
                ledger,
                BudgetPacingArgs(campaign_id="cmp_01", period=period),
            )
        check_tracking(
            conn,
            ledger,
            CheckTrackingArgs(channel="meta", current="2026-W48", reference="2026-W47"),
        )
        get_metrics(
            conn,
            ledger,
            GetMetricsArgs(entity="all", period="2026-11-03", metrics=["spend", "cpa"]),
        )

        entries = ledger.entries()
        assert entries, "La batería debe registrar evidencias en el libro"
        for entry in entries:
            result = truth(conn, entry.metric, entry.entity, entry.period)
            if entry.metric.endswith(".share") and "|" not in entry.entity:
                assert result.status == "ambiguo", (
                    f"{scenario_id} {entry.metric} {entry.entity} {entry.period}: {result}"
                )
                assert result.value is None
            else:
                assert result.status == "ok", (
                    f"{scenario_id} {entry.metric} {entry.entity} {entry.period}: {result}"
                )
                assert result.value is not None
                assert within_tolerance(entry.value, result.value), (
                    f"{scenario_id} {entry.metric} {entry.entity} {entry.period}: "
                    f"tool={entry.value} oracle={result.value}"
                )
    finally:
        conn.close()


def test_ca2_cross_validation_against_generator_test_v1():
    """CA-2: todo ExpectedFact de test_v1.yaml coincide con el oráculo dentro de la tolerancia."""
    t0 = time.perf_counter()
    scenarios = load_scenarios(TEST_V1)
    assert scenarios, "test_v1.yaml no puede estar vacío"
    checked = 0
    for spec in scenarios:
        world, ground_truth = materialize(spec)
        conn = load_world(world)
        try:
            for fact in ground_truth.expected_facts:
                result = truth(conn, fact.metric, fact.entity, fact.period)
                assert result.status == "ok", (
                    f"{spec.scenario_id} {fact.metric} {fact.entity} {fact.period}: {result}"
                )
                assert result.value is not None
                assert within_tolerance(result.value, fact.value), (
                    f"{spec.scenario_id} {fact.metric} {fact.entity} {fact.period}: "
                    f"oracle={result.value} expected={fact.value}"
                )
                checked += 1
        finally:
            conn.close()
    elapsed = time.perf_counter() - t0
    assert checked > 0
    assert elapsed >= 0.0


@pytest.mark.parametrize(
    ("metric", "entity", "period", "expected_status", "mutate_sql"),
    [
        ("cpc", "cmp_06", "2026-W48/2026-W47", "no_catalogo", None),
        ("cpc.delta_abs", "cmp_06", "2026-W48", "no_catalogo", None),
        ("spend.share", "all|channel=meta", "2026-W48/2026-W47", "no_catalogo", None),
        ("cvr.contrib_aov", "cmp_06", "2026-W48/2026-W47", "no_catalogo", None),
        ("cpa.contrib_aov", "cmp_06", "2026-W48/2026-W47", "no_catalogo", None),
        ("ctr.contrib_cpc", "cmp_06", "2026-W48/2026-W47", "no_catalogo", None),
        ("foo", "all", "2026-W48", "no_catalogo", None),
        ("cpc", "campaña 6", "2026-W48", "no_catalogo", None),
        ("cpc.delta_abs.delta_pct", "all", "2026-W48/2026-W47", "no_catalogo", None),
        ("cpc.delta_abs", "all", "2026-W48/2026-11-25", "no_catalogo", None),
        ("shop_orders", "cmp_06", "2026-W48", "no_disponible", None),
        ("revenue", "meta|device=mobile", "2026-W48", "no_disponible", None),
        ("spend", "all|hour=10", "2026-10-05", "no_disponible", None),
        ("daily_budget", "meta", "2026-W48", "no_disponible", None),
        (
            "cpa",
            "cmp_06",
            "2026-11-25",
            "no_disponible",
            "UPDATE ad_metrics_daily SET conversions = 0 "
            "WHERE campaign_id = 'cmp_06' AND date = DATE '2026-11-25'",
        ),
        ("spend.share", "cmp_06", "2026-W48", "ambiguo", None),
    ],
)
def test_ca3_status_table(
    metric: str,
    entity: str,
    period: str,
    expected_status: str,
    mutate_sql: str | None,
):
    """CA-3: tabla parametrizada de estados `no_catalogo`, `no_disponible` y `ambiguo`."""
    conn, _ = _load_scenario_conn(SCENARIOS_V0, "sc_001")
    try:
        if mutate_sql is not None:
            conn.execute(mutate_sql)
        result = truth(conn, metric, entity, period)
        assert result.status == expected_status
        assert result.value is None
        assert result.detalle.strip() != ""
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("value", "truth_value", "expected"),
    [
        (1001.0, 1000.0, True),
        (1001.002, 1000.0, False),
        (1e-6, 0.0, True),
        (3e-6, 0.0, False),
        (-1001.0, -1000.0, True),
        (-1001.002, -1000.0, False),
    ],
)
def test_ca4_within_tolerance_boundaries(value: float, truth_value: float, expected: bool):
    """CA-4: fronteras positiva, cero y negativa de `within_tolerance`."""
    assert within_tolerance(value, truth_value) is expected


def test_oracle_value_model_invariants():
    """Valida que `OracleValue` sea inmutable y exija coherencia entre `status` y `value`."""
    ok_val = OracleValue(status="ok", value=12.5, detalle="Calculado")
    with pytest.raises(ValidationError):
        ok_val.value = 1.0  # type: ignore[misc]
    with pytest.raises(ValidationError):
        OracleValue(status="ok", value=None, detalle="Falta valor")
    with pytest.raises(ValidationError):
        OracleValue(status="ok", value=float("nan"), detalle="No finito")
    with pytest.raises(ValidationError):
        OracleValue(status="no_disponible", value=1.0, detalle="Sobra valor")


@pytest.mark.parametrize(
    ("metric", "entity", "period"),
    [
        ("cpa.delta_pct", "cmp_01", "2026-11-10/2026-11-09"),
        ("tracking_ratio", "meta", "2026-11-09"),
        ("spend.share", "all|channel=meta", "2026-11-09"),
        ("cpa.contrib_cpc", "cmp_01", "2026-11-10/2026-11-09"),
        ("roas.contrib_aov", "cmp_01", "2026-11-10/2026-11-09"),
        ("daily_budget", "cmp_01", "2026-11-09"),
        ("budget_exhausted_hour", "cmp_01", "2026-11-09"),
    ],
)
def test_zero_denominators_and_missing_data_return_no_disponible(
    metric: str, entity: str, period: str
):
    """Denominadores nulos, factores <= 0 y días sin agotamiento devuelven `no_disponible`."""
    conn = _make_minimal_conn()
    try:
        conn.execute(
            """
            INSERT INTO campaigns VALUES (
                'cmp_01', 'Meta Test', 'meta', 'conversions',
                0.0, DATE '2026-10-01', DATE '2026-12-31'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO ad_metrics_daily VALUES
            (DATE '2026-11-09', 'cmp_01', 'mobile', 0.0, 100, 0, 0, 0.0),
            (DATE '2026-11-10', 'cmp_01', 'mobile', 100.0, 100, 10, 5, 250.0)
            """
        )
        conn.execute(
            """
            INSERT INTO ad_metrics_hourly VALUES
            (TIMESTAMP '2026-11-09 23:00:00', 'cmp_01', 'mobile', 5.0, 10, 1, 0, 0.0)
            """
        )
        conn.execute(
            """
            INSERT INTO shop_orders_daily VALUES
            (DATE '2026-11-09', 'meta', 0, 0.0)
            """
        )
        result = truth(conn, metric, entity, period)
        assert result.status == "no_disponible"
        assert result.value is None
        assert result.detalle.strip() != ""
    finally:
        conn.close()


def test_budget_exhausted_hour_median_and_zero_spend_day():
    """`budget_exhausted_hour` usa 0 en días sin gasto, excluye last=23 y toma la mediana."""
    conn = _make_minimal_conn()
    try:
        conn.execute(
            """
            INSERT INTO campaigns VALUES (
                'cmp_01', 'Meta Test', 'meta', 'conversions',
                50.0, DATE '2026-10-01', DATE '2026-12-31'
            )
            """
        )
        # 2026-11-02: sin gasto (>0) -> hora 0
        # 2026-11-03: last = 14 -> hora 15
        # 2026-11-04: last = 23 -> excluido
        # Mediana de [0, 15] = 7.5
        conn.execute(
            """
            INSERT INTO ad_metrics_hourly VALUES
            (TIMESTAMP '2026-11-02 10:00:00', 'cmp_01', 'mobile', 0.0, 10, 0, 0, 0.0),
            (TIMESTAMP '2026-11-03 08:00:00', 'cmp_01', 'mobile', 10.0, 50, 5, 1, 20.0),
            (TIMESTAMP '2026-11-03 14:00:00', 'cmp_01', 'mobile', 12.0, 50, 5, 1, 20.0),
            (TIMESTAMP '2026-11-04 23:00:00', 'cmp_01', 'mobile', 8.0, 30, 2, 0, 0.0)
            """
        )
        result = truth(conn, "budget_exhausted_hour", "cmp_01", "2026-11-02..2026-11-04")
        assert result.status == "ok"
        assert result.value is not None
        assert within_tolerance(result.value, 7.5)
    finally:
        conn.close()


_DEV_SCENARIO_IDS = [item.scenario_id for item in load_scenarios(CALIBRATION_DEMO_DEV)]


@pytest.mark.parametrize("scenario_id", _DEV_SCENARIO_IDS)
def test_ca7_get_weekly_series_coincide_con_oraculo_en_calibration_demo_dev(scenario_id: str):
    """CA-7 (T6.3): `get_weekly_series` coincide con `oracle.truth` en los 24 escenarios `dev`."""
    conn, _ = _load_scenario_conn(CALIBRATION_DEMO_DEV, scenario_id)
    try:
        ledger = EvidenceLedger()
        get_weekly_series(
            conn,
            ledger,
            GetWeeklySeriesArgs(
                entity="all",
                metrics=["spend", "clicks", "ctr", "cpa"],
                weeks="2026-W45..2026-W48",
            ),
        )
        get_weekly_series(
            conn,
            ledger,
            GetWeeklySeriesArgs(
                entity="meta",
                metrics=["revenue", "shop_orders"],
                weeks="2026-W46..2026-W48",
            ),
        )
        entries = ledger.entries()
        assert len(entries) == 4 * 4 + 3 * 2
        for entry in entries:
            result = truth(conn, entry.metric, entry.entity, entry.period)
            assert result.status == "ok", (
                f"{scenario_id} {entry.metric} {entry.entity} {entry.period}: {result}"
            )
            assert result.value is not None
            assert within_tolerance(entry.value, result.value), (
                f"{scenario_id} {entry.metric} {entry.entity} {entry.period}: "
                f"tool={entry.value} oracle={result.value}"
            )
    finally:
        conn.close()
