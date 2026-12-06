"""Tests de T2.2: detector baseline por z-score robusto y regla horaria (ADR-004).

Los mundos se construyen con `materialize` y `generate_base_world`, y el detector
solo recibe la conexión DuckDB con tablas públicas.
"""

import math
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from campaignpilot.contracts import AnswerStatus, RootCause
from campaignpilot.detector import (
    detect,
    load_detector_config,
    robust_z,
    weekly_features,
)
from campaignpilot.generator.world import World, generate_base_world
from campaignpilot.scenarios import (
    AnomalyRef,
    ScenarioSpec,
    Split,
    Stratum,
    load_scenarios,
    materialize,
)
from campaignpilot.store import load_world

ROOT = Path(__file__).resolve().parents[1]
DETECTOR_PATH = ROOT / "src" / "campaignpilot" / "detector.py"
SCENARIOS_PATH = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"

BASE_SEED = 3
ANALYZED_START = date(2026, 11, 23)
ANALYZED_END = date(2026, 11, 29)
MAD_FLOOR = 0.05
META_CAMPAIGNS = {f"cmp_{number:02d}" for number in range(6, 11)}
QUESTION = "¿Qué ha pasado con mis campañas la semana pasada?"


def _materialize_custom(anomalies: list[AnomalyRef], seed: int = BASE_SEED) -> World:
    """Materializa un mundo con las anomalías dadas mediante el generador de escenarios."""
    if anomalies:
        stratum, status = Stratum.simple, AnswerStatus.answered
    else:
        stratum, status = Stratum.healthy, AnswerStatus.no_anomaly
    spec = ScenarioSpec(
        scenario_id="sc_901",
        seed=seed,
        anomalies=anomalies,
        question=QUESTION,
        stratum=stratum,
        adversarial=False,
        split=Split.calibration,
        expected_status=status,
    )
    world, _ = materialize(spec)
    return world


def _by_id(detections):
    """Indexa las detecciones por campaña."""
    return {detection.campaign_id: detection for detection in detections}


@pytest.fixture(scope="module")
def sc001_connection():
    """Conexión con el mundo del escenario sc_001 (incremento de CPC en cmp_06)."""
    spec = next(s for s in load_scenarios(SCENARIOS_PATH) if s.scenario_id == "sc_001")
    world, _ = materialize(spec)
    return load_world(world)


def test_robust_z_basic():
    """Sin desviación la z es 0; un valor muy alejado de una historia estable da z > 5."""
    assert robust_z(np.array([10.0] * 8), 10.0, MAD_FLOOR) == 0.0
    history = np.array([10.0, 11.0, 9.0, 10.0, 10.0, 11.0, 9.0, 10.0])
    assert robust_z(history, 20.0, MAD_FLOOR) > 5


def test_robust_z_mad_floor():
    """Con historia constante, el suelo MAD_FLOOR·|mediana| evita z infinita."""
    z = robust_z(np.array([55.0] * 8), 58.0, MAD_FLOOR)
    assert math.isfinite(z)
    assert z == pytest.approx(3 / (MAD_FLOOR * 55))


def test_weekly_features_ratio_of_sums():
    """El CPC de cmp_01 en W48 es SUM(spend)/SUM(clicks) calculado con SQL directo."""
    conn = load_world(generate_base_world(BASE_SEED))
    features = weekly_features(conn, week="2026-W48", history_weeks=8)
    row = features[(features["campaign_id"] == "cmp_01") & (features["iso_week"] == "2026-W48")]
    assert len(row) == 1, "Debe haber exactamente una fila para cmp_01 en 2026-W48"
    expected = conn.execute(
        """
        SELECT SUM(spend) / SUM(clicks)
        FROM ad_metrics_daily
        WHERE campaign_id = 'cmp_01' AND date BETWEEN '2026-11-23' AND '2026-11-29'
        """
    ).fetchone()[0]
    assert row.iloc[0]["cpc"] == pytest.approx(expected)


def test_detects_strong_cpc_increase(sc001_connection):
    """En sc_001, cmp_06 queda marcada y tiene el mayor |z| de CPC entre las detectadas."""
    config = replace(load_detector_config(), tau=3.0)
    detections = detect(sc001_connection, config)
    assert "cmp_06" in _by_id(detections)
    top_cpc = max(detections, key=lambda detection: abs(detection.zscores["cpc"]))
    assert top_cpc.campaign_id == "cmp_06"


def test_detects_budget_cap_hourly():
    """Un tope de presupuesto a las 12 h marca budget_exhausted solo en la campaña afectada."""
    anomaly = AnomalyRef(
        root_cause=RootCause.budget_cap,
        campaign_id="cmp_01",
        magnitude=0.0,
        start_day=ANALYZED_START,
        duration_days=7,
        cap_hour=12,
    )
    conn = load_world(_materialize_custom([anomaly]))
    detections = detect(conn, load_detector_config())
    by_id = _by_id(detections)
    assert "cmp_01" in by_id
    assert by_id["cmp_01"].budget_exhausted is True
    assert all(not d.budget_exhausted for d in detections if d.campaign_id != "cmp_01")


def test_night_zero_hours_not_budget():
    """En el mundo base (semilla 3), las horas de madrugada sin clics no marcan presupuesto."""
    conn = load_world(generate_base_world(BASE_SEED))
    detections = detect(conn, load_detector_config())
    assert not any(detection.budget_exhausted for detection in detections)


def test_email_never_budget_exhausted():
    """Las horas ≥ 12 a 0 de cmp_14 (email) no marcan presupuesto; cmp_01 con el mismo patrón sí.

    cmp_01 es el control positivo: demuestra que la exclusión es por regla y no por falta de señal.
    """
    world = generate_base_world(BASE_SEED)
    hourly = world.ad_metrics_hourly.copy()
    days = hourly["ts"].dt.date
    in_analyzed_week = (days >= ANALYZED_START) & (days <= ANALYZED_END)
    late = hourly["ts"].dt.hour >= 12
    mask = in_analyzed_week & late & hourly["campaign_id"].isin(["cmp_01", "cmp_14"])
    for column in ("spend", "impressions", "clicks", "conversions", "conversion_value"):
        hourly.loc[mask, column] = 0
    conn = load_world(replace(world, ad_metrics_hourly=hourly))
    by_id = _by_id(detect(conn, load_detector_config()))
    assert "cmp_01" in by_id and by_id["cmp_01"].budget_exhausted is True
    assert "cmp_14" not in by_id or by_id["cmp_14"].budget_exhausted is False


def test_robust_z_all_zero():
    """Historia y valor a 0 dan z = 0; con valor 1 la z es finita y positiva."""
    assert robust_z(np.zeros(8), 0.0, MAD_FLOOR) == 0.0
    z = robust_z(np.zeros(8), 1.0, MAD_FLOOR)
    assert math.isfinite(z)
    assert z > 0


def test_detector_config_from_yaml():
    """La configuración por defecto se carga de eval/config/detector.yaml."""
    config = load_detector_config()
    assert config.history_weeks == 8
    assert config.hourly_history_weeks == 3
    assert config.healthy_fp_max == 0.5
    assert len(config.tau_grid) == 13


def test_tracking_flags_whole_channel():
    """Una pérdida de tracking del 60 % en meta marca las 5 campañas del canal."""
    anomaly = AnomalyRef(
        root_cause=RootCause.tracking_loss,
        campaign_id="cmp_06",
        magnitude=0.6,
        start_day=ANALYZED_START,
        duration_days=7,
    )
    conn = load_world(_materialize_custom([anomaly]))
    by_id = _by_id(detect(conn, load_detector_config()))
    assert set(by_id) >= META_CAMPAIGNS
    for campaign_id in META_CAMPAIGNS:
        zscores = by_id[campaign_id].zscores
        # Lo que usa la regla de canal de C es tracking_ratio z < −τ; con la Enmienda 1
        # de ADR-004, el CVR puede tener una |z| mayor sin que eso sea un error.
        assert zscores["tracking_ratio"] < -load_detector_config().tau


def test_total_tracking_loss_no_division_error():
    """Con pérdida total de tracking, tracking_ratio vale 0 (finito) y meta queda marcada."""
    anomaly = AnomalyRef(
        root_cause=RootCause.tracking_loss,
        campaign_id="cmp_06",
        magnitude=1.0,
        start_day=ANALYZED_START,
        duration_days=7,
    )
    conn = load_world(_materialize_custom([anomaly]))
    features = weekly_features(conn, week="2026-W48", history_weeks=8)
    row = features[(features["campaign_id"] == "cmp_06") & (features["iso_week"] == "2026-W48")]
    assert len(row) == 1, "Debe haber exactamente una fila para cmp_06 en 2026-W48"
    ratio = row.iloc[0]["tracking_ratio"]
    assert math.isfinite(ratio)
    assert ratio == 0.0
    assert set(_by_id(detect(conn, load_detector_config()))) >= META_CAMPAIGNS


def test_public_tables_only(sc001_connection):
    """El detector funciona sin columnas internas y su código no las nombra."""
    columns = {
        row[0]
        for row in sc001_connection.execute(
            "SELECT column_name FROM information_schema.columns"
        ).fetchall()
    }
    assert not any(column.startswith("true_") for column in columns)
    assert "shop_multiplier" not in columns

    source = DETECTOR_PATH.read_text(encoding="utf-8")
    assert "true_" not in source
    assert "shop_multiplier" not in source

    assert "cmp_06" in _by_id(detect(sc001_connection, load_detector_config()))


def _scenario_connection(scenario_id: str):
    """Conexión DuckDB con el mundo materializado de un escenario de scenarios_v0.yaml."""
    spec = next(s for s in load_scenarios(SCENARIOS_PATH) if s.scenario_id == scenario_id)
    world, _ = materialize(spec)
    return load_world(world)


def test_robust_z_sampling_se_dominates():
    """Con sampling_se, el error de muestreo domina el denominador (Enmienda 1 de ADR-004)."""
    history = np.array([0.05] * 8)
    z = robust_z(history, 0.04, MAD_FLOOR, sampling_se=0.02)
    assert z == pytest.approx(-0.5)
    assert robust_z(history, 0.04, MAD_FLOOR) == pytest.approx(-0.01 / (0.05 * 0.05))


def test_volume_aware_healthy_no_cvr_flags():
    """En sc_006 (sano), con tau 3,75 ninguna detección tiene |z| de CVR por encima de tau."""
    config = replace(load_detector_config(), tau=3.75)
    detections = detect(_scenario_connection("sc_006"), config)
    for detection in detections:
        assert abs(detection.zscores["cvr"]) <= 3.75, detection.campaign_id


def test_volume_aware_sc001_no_spurious_cvr(sc001_connection):
    """En sc_001, con tau 3,75 no aparece cmp_05 y cmp_06 sigue con CPC como mayor |z|."""
    config = replace(load_detector_config(), tau=3.75)
    by_id = _by_id(detect(sc001_connection, config))
    assert "cmp_05" not in by_id
    assert "cmp_06" in by_id
    zscores = by_id["cmp_06"].zscores
    assert max(zscores, key=lambda feature: abs(zscores[feature])) == "cpc"
