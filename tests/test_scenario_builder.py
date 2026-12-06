"""Tests de T2.1: set de calibración de la Fase 2 (ADR-004).

Mezcla esperada: 16 escenarios `simple` (12 no adversariales y 4 adversariales, que
ADR-004 cuenta aparte), 6 `healthy` y 8 `confounded`. Total: 30.
"""

from collections import Counter
from pathlib import Path

from campaignpilot.contracts import AnswerStatus, RootCause
from campaignpilot.generator.anomalies import load_ranges
from campaignpilot.scenario_builder import build_calibration_set
from campaignpilot.scenarios import AnomalyRef, Split, Stratum, load_scenarios, materialize

CALIBRATION_PATH = (
    Path(__file__).resolve().parents[1] / "eval" / "scenarios" / "calibration_v1.yaml"
)
EXPECTED_TOTAL = 30
EXPECTED_STRATA = {Stratum.simple: 16, Stratum.healthy: 6, Stratum.confounded: 8}
EXPECTED_ADVERSARIAL = 4
EXPECTED_IDS = {f"sc_{number}" for number in range(101, 131)}


def _is_subtle(anomaly: AnomalyRef, ranges: dict) -> bool:
    """Indica si la anomalía usa una magnitud (o una hora de tope) del rango sutil."""
    if anomaly.root_cause == RootCause.budget_cap:
        low, high = ranges["budget_cap"]["cap_hour"]["subtle"]
        return anomaly.cap_hour is not None and low <= anomaly.cap_hour <= high
    low, high = ranges[anomaly.root_cause.value]["subtle"]
    return low <= anomaly.magnitude <= high


def test_calibration_mix():
    """La mezcla cumple ADR-004: estratos, adversariales, causas, sutiles y confundidos."""
    scenarios = build_calibration_set()
    assert len(scenarios) == EXPECTED_TOTAL
    assert Counter(s.stratum for s in scenarios) == Counter(EXPECTED_STRATA)
    assert sum(s.adversarial for s in scenarios) == EXPECTED_ADVERSARIAL
    assert all(s.stratum == Stratum.simple for s in scenarios if s.adversarial)

    simple = [s for s in scenarios if s.stratum == Stratum.simple]
    for cause in RootCause:
        count = sum(anomaly.root_cause == cause for s in simple for anomaly in s.anomalies)
        assert count >= 2, f"La causa {cause.value} aparece {count} veces en simple"

    ranges = load_ranges()
    subtle = [s for s in simple if _is_subtle(s.anomalies[0], ranges)]
    assert len(subtle) >= 2, f"Hay {len(subtle)} escenarios simple con magnitud sutil"

    confounded = [s for s in scenarios if s.stratum == Stratum.confounded]
    pairs = [s for s in confounded if len(s.anomalies) == 2]
    for spec in pairs:
        campaigns = [anomaly.campaign_id for anomaly in spec.anomalies]
        assert len(set(campaigns)) == 2, f"{spec.scenario_id} repite campaña"
    tracking_cpc = [
        s
        for s in confounded
        if {anomaly.root_cause for anomaly in s.anomalies}
        == {RootCause.tracking_loss, RootCause.cpc_increase}
    ]
    assert len(tracking_cpc) >= 3, f"Hay {len(tracking_cpc)} confundidos tracking+cpc"


def test_calibration_seeds_and_ids():
    """Las semillas están en [1000, 1999], los ids son únicos y todos son de calibración."""
    scenarios = build_calibration_set()
    assert len(scenarios) == EXPECTED_TOTAL
    assert all(1000 <= s.seed <= 1999 for s in scenarios)
    identifiers = [s.scenario_id for s in scenarios]
    assert len(set(identifiers)) == len(identifiers)
    assert set(identifiers) == EXPECTED_IDS
    assert all(s.split == Split.calibration for s in scenarios)


def test_calibration_deterministic():
    """Dos llamadas consecutivas devuelven exactamente la misma lista."""
    first = build_calibration_set()
    second = build_calibration_set()
    assert len(first) == EXPECTED_TOTAL
    assert first == second


def test_calibration_yaml_roundtrip():
    """El YAML guardado se carga igual que el set generado en memoria."""
    assert CALIBRATION_PATH.exists(), (
        "Falta eval/scenarios/calibration_v1.yaml: lo genera scripts/build_calibration.py "
        "en la etapa verde"
    )
    assert load_scenarios(CALIBRATION_PATH) == build_calibration_set()


def test_calibration_all_materialize():
    """Cada escenario se materializa y su verdad es coherente con su estrato."""
    scenarios = build_calibration_set()
    assert len(scenarios) == EXPECTED_TOTAL
    for spec in scenarios:
        _, truth = materialize(spec)
        assert truth.expected_status == spec.expected_status, spec.scenario_id
        if spec.stratum == Stratum.healthy:
            assert truth.expected_status == AnswerStatus.no_anomaly, spec.scenario_id
            assert truth.root_causes == [], spec.scenario_id
        else:
            expected = {anomaly.root_cause for anomaly in spec.anomalies}
            assert set(truth.root_causes) == expected, spec.scenario_id
