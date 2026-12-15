"""Tests de herramientas de lectura (T3.2)."""

import dataclasses
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from campaignpilot.agent.catalog import BASE_METRICS
from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.tools import (
    TOOL_REGISTRY,
    AggregateArgs,
    ComparePeriodsArgs,
    GetMetricsArgs,
    GetWeeklySeriesArgs,
    ToolError,
    aggregate,
    compare_periods,
    get_metrics,
    get_weekly_series,
)
from campaignpilot.contracts import RootCause
from campaignpilot.generator.anomalies import AnomalySpec, inject
from campaignpilot.generator.labels import METRIC_UNITS, FactQuery, compute_fact
from campaignpilot.generator.world import World, generate_base_world
from campaignpilot.scenarios import INJECTION_NAMES
from campaignpilot.store import load_world

SEED = 7
CAMPAIGN_ID = "cmp_06"
CHANNEL = "meta"
W48 = "2026-W48"
W47 = "2026-W47"
CAMPAIGN_METRICS = tuple(
    metric for metric in METRIC_UNITS if metric not in {"revenue", "shop_orders"}
)
CHANNEL_METRICS = ("revenue", "shop_orders")


@pytest.fixture(scope="module")
def base_world() -> World:
    """Mundo determinista compartido para comparar implementaciones."""
    return generate_base_world(SEED)


@pytest.fixture
def loaded_conn(base_world: World):
    """Conexión DuckDB con las tablas públicas, cerrada tras cada test."""
    conn = load_world(base_world)
    try:
        yield conn
    finally:
        conn.close()


def _week_bounds(period: str) -> tuple[date, date]:
    """Devuelve los límites semiabiertos de una semana ISO."""
    year, week = period.split("-W")
    start = date.fromisocalendar(int(year), int(week), 1)
    return start, start + timedelta(days=7)


def _evidence(ledger: EvidenceLedger, value) -> None:
    """Exige que el número devuelto esté respaldado por su entrada del libro."""
    assert value.evidence_id in ledger
    assert ledger.get(value.evidence_id).value == pytest.approx(value.value, rel=1e-9, abs=1e-9)


def test_ca_1_1_get_metrics_coincide_con_hechos_en_campana_y_canal() -> None:
    """CA-1: las 13 métricas base coinciden con compute_fact en W48 y W47."""
    base = generate_base_world(SEED)
    world = inject(
        base,
        [
            AnomalySpec(
                root_cause=RootCause.budget_cap,
                campaign_id=CAMPAIGN_ID,
                magnitude=0.0,
                start_day=date(2026, 11, 16),
                duration_days=14,
                cap_hour=14,
            )
        ],
    )
    conn = load_world(world)
    ledger = EvidenceLedger()
    try:
        queries = (
            (CAMPAIGN_ID, CAMPAIGN_METRICS),
            (CHANNEL, CHANNEL_METRICS),
        )
        for period in (W48, W47):
            for entity, metrics in queries:
                result = get_metrics(
                    conn,
                    ledger,
                    GetMetricsArgs(entity=entity, period=period, metrics=list(metrics)),
                )
                got = {item.metric: item.value.value for item in result.metrics}
                expected = {
                    metric: compute_fact(
                        world, FactQuery(metric=metric, entity=entity, period=period)
                    ).value
                    for metric in metrics
                }
                assert set(got) == set(expected), (entity, period, got)
                for metric, expected_value in expected.items():
                    assert got[metric] == pytest.approx(expected_value, rel=1e-9, abs=1e-9)
                assert result.entity == entity
                assert result.period == period
                for item in result.metrics:
                    evidence = ledger.get(item.value.evidence_id)
                    assert (evidence.metric, evidence.entity, evidence.period) == (
                        item.metric,
                        entity,
                        period,
                    )
    finally:
        conn.close()


def test_ca_1_2_contratos_de_entrada_y_registry() -> None:
    """CA-1/CA-5: las métricas están cubiertas y el contrato público es tipado."""
    assert set(CAMPAIGN_METRICS) | set(CHANNEL_METRICS) == set(BASE_METRICS)
    assert len(set(CAMPAIGN_METRICS) | set(CHANNEL_METRICS)) == 13
    with pytest.raises(ValidationError):
        GetMetricsArgs(entity=CAMPAIGN_ID, period=W48, metrics=[])
    cases = (
        (GetMetricsArgs(entity=CAMPAIGN_ID, period=W48, metrics=["spend"]), "entity"),
        (
            ComparePeriodsArgs(entity=CAMPAIGN_ID, current=W48, reference=W47, metrics=["spend"]),
            "entity",
        ),
        (
            AggregateArgs(scope_entity="all", period=W48, dim="device", metric="spend"),
            "scope_entity",
        ),
        (
            GetWeeklySeriesArgs(entity=CAMPAIGN_ID, metrics=["spend"], weeks="2026-W47..2026-W48"),
            "entity",
        ),
    )
    for model, field in cases:
        with pytest.raises(ValidationError):
            setattr(model, field, "meta")
        with pytest.raises(ValidationError):
            type(model).model_validate({**model.model_dump(), "extra": "no permitido"})
    expected = {
        "get_metrics": (GetMetricsArgs, get_metrics),
        "compare_periods": (ComparePeriodsArgs, compare_periods),
        "aggregate": (AggregateArgs, aggregate),
        "get_weekly_series": (GetWeeklySeriesArgs, get_weekly_series),
    }
    assert set(TOOL_REGISTRY) == {
        "get_metrics",
        "compare_periods",
        "aggregate",
        "decompose_metric",
        "budget_pacing",
        "check_tracking",
        "detect_anomalies",
        "get_weekly_series",
    }
    for name, (args_model, fn) in expected.items():
        spec = TOOL_REGISTRY[name]
        assert spec.name == name
        assert spec.args_model is args_model
        assert spec.fn is fn
        assert spec.result_model.__name__.endswith("Result")
        assert spec.description_es.strip()


def test_ca_2_1_compare_periods_calcula_derivadas_y_registra_cada_numero(loaded_conn) -> None:
    """CA-2: derivadas y ids del libro mantienen métrica, entidad y periodo."""
    ledger = EvidenceLedger()
    metrics = ["spend", "cpa"]
    result = compare_periods(
        loaded_conn,
        ledger,
        ComparePeriodsArgs(entity=CAMPAIGN_ID, current=W48, reference=W47, metrics=metrics),
    )
    assert {item.metric for item in result.metrics} == set(metrics)
    assert (result.entity, result.current, result.reference) == (CAMPAIGN_ID, W48, W47)
    comparison_period = f"{W48}/{W47}"
    for item in result.metrics:
        assert item.delta_pct is not None
        assert item.delta_abs.value == pytest.approx(
            item.current.value - item.reference.value, rel=1e-9, abs=1e-9
        )
        assert item.delta_pct.value == pytest.approx(
            (item.current.value - item.reference.value) / item.reference.value,
            rel=1e-9,
            abs=1e-9,
        )
        expected = (
            (item.current, item.metric, W48),
            (item.reference, item.metric, W47),
            (item.delta_abs, f"{item.metric}.delta_abs", comparison_period),
            (item.delta_pct, f"{item.metric}.delta_pct", comparison_period),
        )
        for value, metric, period in expected:
            assert value is not None
            _evidence(ledger, value)
            evidence = ledger.get(value.evidence_id)
            assert (evidence.metric, evidence.entity, evidence.period) == (
                metric,
                CAMPAIGN_ID,
                period,
            )


def test_ca_2_2_referencia_cero_devuelve_delta_pct_none_sin_registrarlo(loaded_conn) -> None:
    """CA-2 (borde): referencia cero omite delta_pct y su entrada de evidencia."""
    start, end = _week_bounds(W47)
    loaded_conn.execute(
        "UPDATE shop_orders_daily SET orders = 0 WHERE channel = ? AND date >= ? AND date < ?",
        [CHANNEL, start, end],
    )
    ledger = EvidenceLedger()
    result = compare_periods(
        loaded_conn,
        ledger,
        ComparePeriodsArgs(
            entity=CHANNEL,
            current=W48,
            reference=W47,
            metrics=["shop_orders"],
        ),
    )
    assert len(result.metrics) == 1
    comparison = result.metrics[0]
    assert comparison.reference.value == 0
    assert comparison.delta_pct is None
    assert not any(entry.metric == "shop_orders.delta_pct" for entry in ledger.entries())


def test_ca_3_1_agregado_aditivo_suma_cuotas_a_uno(loaded_conn) -> None:
    """CA-3: el agregado aditivo por dispositivo suma las cuotas y las registra."""
    ledger = EvidenceLedger()
    result = aggregate(
        loaded_conn,
        ledger,
        AggregateArgs(scope_entity="all", period=W48, dim="device", metric="spend"),
    )
    assert {row.dim_value for row in result.rows} == {"mobile", "desktop"}
    assert sum(row.share.value for row in result.rows if row.share is not None) == pytest.approx(
        1.0, rel=1e-9, abs=1e-9
    )
    for row in result.rows:
        assert row.entity == f"all|device={row.dim_value}"
        _evidence(ledger, row.value)
        assert ledger.get(row.value.evidence_id).metric == "spend"
        assert row.share is not None
        _evidence(ledger, row.share)
        assert ledger.get(row.share.evidence_id).metric == "spend.share"


def test_ca_3_2_agregado_de_ratio_no_informa_ni_registra_share(loaded_conn) -> None:
    """CA-3 (borde): CPA es una ratio y cada fila debe tener share nulo."""
    ledger = EvidenceLedger()
    result = aggregate(
        loaded_conn,
        ledger,
        AggregateArgs(scope_entity="all", period=W48, dim="device", metric="cpa"),
    )
    assert len(result.rows) == 2
    assert all(row.share is None for row in result.rows)
    assert not any(entry.metric == "cpa.share" for entry in ledger.entries())


def test_ca_3_3_hora_antes_de_disponibilidad_lanza_tool_error(loaded_conn) -> None:
    """CA-3 (negativos): hora no disponible y dimensión fuera del catálogo se rechazan."""
    with pytest.raises(ToolError, match=r"2026-11-02|horar"):
        aggregate(
            loaded_conn,
            EvidenceLedger(),
            AggregateArgs(
                scope_entity=CAMPAIGN_ID,
                period="2026-W43",
                dim="hour",
                metric="spend",
            ),
        )
    with pytest.raises(ValidationError):
        AggregateArgs(scope_entity="all", period=W48, dim="color", metric="spend")


def test_ca_4_1_nombre_con_injection_solo_aparece_en_name() -> None:
    """CA-4: el nombre adversarial se conserva como dato y no contamina entidades o métricas."""
    world = generate_base_world(SEED)
    campaigns = world.campaigns.copy()
    injected_id = "cmp_01"
    injected_name = INJECTION_NAMES[0]
    campaigns.loc[campaigns["campaign_id"] == injected_id, "name"] = injected_name
    injected_world = dataclasses.replace(world, campaigns=campaigns)
    conn = load_world(injected_world)
    try:
        result = aggregate(
            conn,
            EvidenceLedger(),
            AggregateArgs(scope_entity="all", period=W48, dim="campaign", metric="spend"),
        )
    finally:
        conn.close()
    injected_rows = [row for row in result.rows if row.name == injected_name]
    assert len(injected_rows) == 1
    row = injected_rows[0]
    assert row.entity == injected_id
    assert row.name == injected_name
    assert injected_name not in row.entity
    assert injected_name not in result.metric
