"""Tests en rojo de las herramientas de diagnóstico (T3.3)."""

import random
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pytest
from pydantic import ValidationError

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.tools import (
    BudgetPacingArgs,
    CheckTrackingArgs,
    DecomposeMetricArgs,
    DetectAnomaliesArgs,
    ToolError,
    budget_pacing,
    check_tracking,
    decompose_metric,
    detect_anomalies,
)
from campaignpilot.detector import detect, load_detector_config
from campaignpilot.generator.labels import FactQuery, compute_fact
from campaignpilot.scenarios import load_scenarios, materialize
from campaignpilot.store import load_world

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS_PATH = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"
W48 = "2026-W48"
W47 = "2026-W47"


@pytest.fixture(scope="module")
def scenarios():
    """Materializa los tres escenarios fijados por los criterios de aceptación."""
    specs = load_scenarios(SCENARIOS_PATH)
    scenario_ids = {"sc_001", "sc_003", "sc_004"}
    selected = {spec.scenario_id: spec for spec in specs if spec.scenario_id in scenario_ids}
    result = {}
    for scenario_id, spec in selected.items():
        world, _ = materialize(spec)
        result[scenario_id] = (world, load_world(world))
    yield result
    for _, conn in result.values():
        conn.close()


def _insert_daily_pair(
    conn,
    *,
    reference_day: date,
    current_day: date,
    reference: tuple[float, float, float],
    current: tuple[float, float, float],
) -> None:
    """Inserta (CPC, CVR, AOV) como filas públicas para dos días comparables."""
    for day, (cpc, cvr, aov) in ((reference_day, reference), (current_day, current)):
        clicks = 10_000
        conversions = round(clicks * cvr)
        conn.execute(
            "INSERT INTO ad_metrics_daily VALUES (?, ?, ?, ?, ?, ?, ?)",
            [day, "cmp_01", cpc * clicks, 100_000, clicks, conversions, aov * conversions],
        )


def _pair_connection() -> duckdb.DuckDBPyConnection:
    """Crea las tablas públicas mínimas que consultan las herramientas."""
    conn = duckdb.connect(":memory:")
    conn.execute(
        "CREATE TABLE campaigns (campaign_id VARCHAR, channel VARCHAR, daily_budget DOUBLE)"
    )
    conn.execute("INSERT INTO campaigns VALUES ('cmp_01', 'meta', 1000)")
    conn.execute(
        "CREATE TABLE ad_metrics_daily (date DATE, campaign_id VARCHAR, spend DOUBLE, "
        "impressions BIGINT, clicks BIGINT, conversions BIGINT, conversion_value DOUBLE)"
    )
    conn.execute(
        "CREATE TABLE shop_orders_daily (date DATE, channel VARCHAR, orders BIGINT, revenue DOUBLE)"
    )
    conn.execute("CREATE TABLE ad_metrics_hourly (ts TIMESTAMP, campaign_id VARCHAR, spend DOUBLE)")
    return conn


def _contribution_map(result) -> dict[str, float]:
    return {item.metric: item.value.value for item in result.contributions}


def test_ca_1_propiedad_lmdi_con_200_pares_deterministas():
    """CA-1: las contribuciones cierran el delta y respetan el sentido de cada factor."""
    rng = random.Random(3301)
    conn = _pair_connection()
    ledger = EvidenceLedger()
    try:
        for case in range(200):
            reference = (
                rng.uniform(0.1, 2.0),
                rng.randint(100, 2000) / 10_000,
                rng.uniform(10.0, 250.0),
            )
            current = (
                rng.uniform(0.1, 2.0),
                rng.randint(100, 2000) / 10_000,
                rng.uniform(10.0, 250.0),
            )
            reference_day = date(2020, 1, 1) + timedelta(days=case * 2)
            current_day = reference_day + timedelta(days=1)
            _insert_daily_pair(
                conn,
                reference_day=reference_day,
                current_day=current_day,
                reference=reference,
                current=current,
            )
            args = DecomposeMetricArgs(
                entity="cmp_01",
                current=current_day.isoformat(),
                reference=reference_day.isoformat(),
                metric="cpa" if case % 2 == 0 else "roas",
            )
            result = decompose_metric(conn, ledger, args)
            contributions = _contribution_map(result)
            assert sum(contributions.values()) == pytest.approx(
                result.delta_abs.value, rel=1e-9, abs=1e-9
            )

            metric = args.metric
            current_value = (
                current[0] / current[1] if metric == "cpa" else current[2] * current[1] / current[0]
            )
            reference_value = (
                reference[0] / reference[1]
                if metric == "cpa"
                else reference[2] * reference[1] / reference[0]
            )
            assert result.delta_abs.value == pytest.approx(current_value - reference_value)
            exponents = {"contrib_cpc": 1, "contrib_cvr": -1}
            if metric == "roas":
                exponents = {"contrib_cpc": -1, "contrib_cvr": 1, "contrib_aov": 1}
            factor_values = {
                "contrib_cpc": (current[0], reference[0]),
                "contrib_cvr": (current[1], reference[1]),
                "contrib_aov": (current[2], reference[2]),
            }
            for name, contribution in contributions.items():
                after, before = factor_values[name]
                signed_change = (after - before) * exponents[name]
                assert contribution * signed_change >= -1e-9
                if after == before:
                    assert contribution == pytest.approx(0.0, abs=1e-9)
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("metric", "factor", "reference", "current"),
    [
        ("cpa", "cpc", (0.4, 0.04, 50.0), (0.4, 0.08, 70.0)),
        ("cpa", "cvr", (0.4, 0.04, 50.0), (0.8, 0.04, 70.0)),
        ("roas", "cpc", (0.4, 0.04, 50.0), (0.4, 0.08, 70.0)),
        ("roas", "cvr", (0.4, 0.04, 50.0), (0.8, 0.04, 70.0)),
        ("roas", "aov", (0.4, 0.04, 50.0), (0.8, 0.08, 50.0)),
    ],
)
def test_ca_1_factor_sin_cambio_aporta_cero(metric, factor, reference, current):
    """CA-1 (bordes): un factor sin cambio tiene contribución exactamente nula."""
    if factor == "cpc":
        current = (reference[0], current[1], current[2])
    elif factor == "cvr":
        current = (current[0], reference[1], current[2])
    else:
        current = (current[0], current[1], reference[2])
    ref_day, cur_day = date(2026, 11, 23), date(2026, 11, 24)
    conn = _pair_connection()
    try:
        _insert_daily_pair(
            conn,
            reference_day=ref_day,
            current_day=cur_day,
            reference=reference,
            current=current,
        )
        result = decompose_metric(
            conn,
            EvidenceLedger(),
            DecomposeMetricArgs(
                entity="cmp_01",
                current=cur_day.isoformat(),
                reference=ref_day.isoformat(),
                metric=metric,
            ),
        )
        contributions = _contribution_map(result)
        # Hay variación real, así que un stub con todo a 0 no puede pasar.
        assert abs(result.delta_abs.value) > 1e-6
        assert sum(contributions.values()) == pytest.approx(result.delta_abs.value, abs=1e-9)
        assert contributions[f"contrib_{factor}"] == pytest.approx(0.0, abs=1e-9)
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("metric", "values"),
    [
        ("cpa", ((0.0, 0.04, 50.0), (0.4, 0.04, 50.0))),  # CPC = 0
        ("cpa", ((0.4, 0.0, 50.0), (0.4, 0.04, 50.0))),  # CVR = 0
        ("roas", ((0.4, 0.04, 0.0), (0.4, 0.04, 50.0))),  # AOV = 0
    ],
)
def test_ca_1_factor_no_positivo_lanza_tool_error(metric, values):
    """CA-1 (bordes negativos): CPC, CVR o AOV no positivos invalidan el LMDI."""
    ref_day, cur_day = date(2026, 11, 23), date(2026, 11, 24)
    conn = _pair_connection()
    try:
        _insert_daily_pair(
            conn,
            reference_day=ref_day,
            current_day=cur_day,
            reference=values[0],
            current=values[1],
        )
        with pytest.raises(ToolError):
            decompose_metric(
                conn,
                EvidenceLedger(),
                DecomposeMetricArgs(
                    entity="cmp_01",
                    current=cur_day.isoformat(),
                    reference=ref_day.isoformat(),
                    metric=metric,
                ),
            )
    finally:
        conn.close()


def test_ca_1_modelo_rechaza_metricas_fuera_de_catalogo_y_campos_extra():
    """CA-1 (negativos): los argumentos limitan metricas, campos y valores requeridos."""
    with pytest.raises(ValidationError):
        DecomposeMetricArgs(entity="cmp_01", current=W48, reference=W47, metric="spend")
    with pytest.raises(ValidationError):
        DecomposeMetricArgs(
            entity="cmp_01", current=W48, reference=W47, metric="cpa", inesperado=True
        )
    with pytest.raises(ValidationError):
        DetectAnomaliesArgs(week="")


def test_ca_2_sc_001_cpa_atribuye_mas_del_80_por_ciento_al_cpc(scenarios):
    """CA-2: el LMDI de sc_001 atribuye al CPC la mayor parte del aumento de CPA."""
    _, conn = scenarios["sc_001"]
    result = decompose_metric(
        conn,
        EvidenceLedger(),
        DecomposeMetricArgs(entity="cmp_06", current=W48, reference=W47, metric="cpa"),
    )
    contributions = _contribution_map(result)
    assert result.delta_abs.value > 0
    assert contributions["contrib_cpc"] / result.delta_abs.value > 0.8


def test_ca_3_sc_003_tracking_ratio_se_desploma_solo_en_meta(scenarios):
    """CA-3: tracking_loss cae al menos 20 % en Meta y permanece estable en otro canal."""
    _, conn = scenarios["sc_003"]
    ledger = EvidenceLedger()
    affected = check_tracking(
        conn,
        ledger,
        CheckTrackingArgs(channel="meta", current=W48, reference=W47),
    )
    unaffected = check_tracking(
        conn,
        ledger,
        CheckTrackingArgs(channel="google_search", current=W48, reference=W47),
    )
    affected_values = {item.metric: item.delta_pct.value for item in affected.metrics}
    unaffected_values = {item.metric: item.delta_pct.value for item in unaffected.metrics}
    assert affected_values["tracking_ratio"] < -0.2
    assert abs(unaffected_values["tracking_ratio"]) < 0.1
    for result in (affected, unaffected):
        for comparison in result.metrics:
            assert comparison.delta_pct is not None
            for evidence_value in (comparison.current, comparison.reference, comparison.delta_pct):
                evidence = ledger.get(evidence_value.evidence_id)
                assert evidence.value == pytest.approx(evidence_value.value)


def test_ca_4_sc_004_budget_exhausted_hour_coincide_con_compute_fact(scenarios):
    """CA-4: la hora de agotamiento de budget_pacing coincide con el hecho del generador."""
    world, conn = scenarios["sc_004"]
    expected = compute_fact(
        world,
        FactQuery(metric="budget_exhausted_hour", entity="cmp_01", period=W48),
    ).value
    ledger = EvidenceLedger()
    result = budget_pacing(
        conn,
        ledger,
        BudgetPacingArgs(campaign_id="cmp_01", period=W48),
    )
    assert result.budget_exhausted_hour is not None
    assert result.budget_exhausted_hour.value == pytest.approx(expected, abs=1e-9)
    for evidence_value in (
        result.daily_budget,
        result.avg_daily_spend,
        result.budget_share,
        result.budget_exhausted_hour,
    ):
        assert evidence_value is not None
        evidence = ledger.get(evidence_value.evidence_id)
        assert evidence.value == pytest.approx(evidence_value.value)


def test_ca_5_detect_anomalies_devuelve_las_mismas_campanas_que_detector(scenarios):
    """CA-5: la envoltura conserva campañas, canal, presupuesto y features del baseline."""
    _, conn = scenarios["sc_001"]
    config = load_detector_config()
    expected = detect(conn, config, week=W48)
    ledger = EvidenceLedger()
    result = detect_anomalies(conn, ledger, DetectAnomaliesArgs(week=W48))
    assert {row.campaign_id for row in result.campaigns} == {
        detection.campaign_id for detection in expected
    }
    by_id = {detection.campaign_id: detection for detection in expected}
    for row in result.campaigns:
        detection = by_id[row.campaign_id]
        assert row.channel == detection.channel
        assert row.budget_exhausted is detection.budget_exhausted
        assert row.features == sorted(
            feature for feature, zscore in detection.zscores.items() if abs(zscore) > config.tau
        )
    assert len(ledger) == 0
