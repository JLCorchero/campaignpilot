"""Tests de T2.4: reglas del pipeline C determinista."""

from datetime import date
from pathlib import Path

import pytest

from campaignpilot.contracts import AnswerStatus, Lever, RootCause
from campaignpilot.detector import load_detector_config
from campaignpilot.evaluation.detection import evaluate_pipeline
from campaignpilot.pipeline import PIPELINE_LEVERS, run_pipeline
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
SCENARIOS_PATH = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"
META_CAMPAIGNS = {f"cmp_{number:02d}" for number in range(6, 11)}


def _scenario(scenario_id: str) -> ScenarioSpec:
    """Carga un escenario por identificador del set v0."""
    return next(spec for spec in load_scenarios(SCENARIOS_PATH) if spec.scenario_id == scenario_id)


def _diagnose_spec(spec: ScenarioSpec):
    """Materializa un escenario y ejecuta C sobre sus tablas públicas."""
    world, _ = materialize(spec)
    conn = load_world(world)
    try:
        return run_pipeline(conn, load_detector_config())
    finally:
        conn.close()


@pytest.mark.parametrize(
    "scenario_id",
    [
        "sc_001",
        "sc_002",
        "sc_003",
        "sc_004",
        # Limitación documentada del baseline (ADR-004): MAD_FLOOR = 5 % enmascara una
        # caída de CTR del 16 % en una semana. Es estricto: si C empieza a acertar, el
        # test falla y obliga a revisar la limitación.
        pytest.param(
            "sc_005",
            marks=pytest.mark.xfail(strict=True, reason="MAD_FLOOR enmascara la fatiga leve"),
        ),
    ],
)
def test_pipeline_simple_causes(scenario_id):
    """La causa principal diagnosticada coincide con la anomalía simple conocida."""
    spec = _scenario(scenario_id)
    diagnosis = _diagnose_spec(spec)

    assert diagnosis.root_causes and diagnosis.root_causes[0] == spec.anomalies[0].root_cause


def test_pipeline_healthy_no_anomaly():
    """Una semana sana no genera causas ni palancas."""
    diagnosis = _diagnose_spec(_scenario("sc_006"))

    assert diagnosis.status == AnswerStatus.no_anomaly
    assert diagnosis.root_causes == []
    assert diagnosis.levers == []


def test_pipeline_confounded_both_causes():
    """El tracking afecta todo Meta sin impedir diagnosticar el CPC de una campaña."""
    diagnosis = _diagnose_spec(_scenario("sc_007"))

    assert set(diagnosis.root_causes) == {RootCause.tracking_loss, RootCause.cpc_increase}
    assert set(diagnosis.affected_entities) >= META_CAMPAIGNS


def test_pipeline_email_fatigue_not_cpc():
    """La fatiga creativa se detecta en email, pero no se atribuye allí una subida de CPC."""
    spec = ScenarioSpec(
        scenario_id="sc_901",
        seed=31,
        anomalies=[
            AnomalyRef(
                root_cause=RootCause.creative_fatigue,
                campaign_id="cmp_14",
                magnitude=0.4,
                start_day=date(2026, 11, 23),
                duration_days=7,
            )
        ],
        question="¿Ha perdido eficacia la creatividad de email?",
        stratum=Stratum.simple,
        adversarial=False,
        split=Split.calibration,
        expected_status=AnswerStatus.answered,
    )

    diagnosis = _diagnose_spec(spec)

    assert diagnosis.root_causes == [RootCause.creative_fatigue]
    assert RootCause.cpc_increase not in diagnosis.root_causes


def test_evaluate_pipeline_metrics():
    """La evaluación devuelve métricas acotadas y acierta el estado sano de sc_006."""
    specs = [_scenario(f"sc_{number:03d}") for number in range(1, 7)]

    metrics = evaluate_pipeline(specs, load_detector_config())

    for metric_name in ("primary_cause_accuracy", "cause_f1", "status_accuracy"):
        assert 0.0 <= metrics["simple"][metric_name] <= 1.0
        assert 0.0 <= metrics["healthy"][metric_name] <= 1.0
    assert metrics["healthy"]["status_accuracy"] == 1.0


def test_pipeline_ignores_question():
    """Cambiar solo la pregunta no altera el diagnóstico del mismo mundo."""
    spec = _scenario("sc_001")
    alternative = spec.model_copy(update={"question": "¿Qué ocurre con la inversión?"})
    first_world, _ = materialize(spec)
    second_world, _ = materialize(alternative)
    first_conn = load_world(first_world)
    second_conn = load_world(second_world)
    config = load_detector_config()
    try:
        first = run_pipeline(first_conn, config)
        second = run_pipeline(second_conn, config)
    finally:
        first_conn.close()
        second_conn.close()

    assert first.status == AnswerStatus.answered, "Debe haber diagnóstico real, no vacío"
    assert first == second


def test_pipeline_levers_own_mapping():
    """C mantiene su propio mapeo completo de causas a palancas."""
    assert set(PIPELINE_LEVERS) == set(RootCause)
    assert {
        RootCause.tracking_loss: (Lever.fix_tracking,),
        RootCause.budget_cap: (Lever.raise_budget,),
        RootCause.cpc_increase: (Lever.adjust_bid,),
        RootCause.cvr_drop: (Lever.review_landing,),
        RootCause.creative_fatigue: (Lever.refresh_creative,),
    } == PIPELINE_LEVERS
    assert "campaignpilot.generator" not in (ROOT / "src/campaignpilot/pipeline.py").read_text(
        encoding="utf-8"
    )
