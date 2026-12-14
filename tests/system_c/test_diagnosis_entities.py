"""Tests de CA-1: `Diagnosis.entities_by_cause` en `pipeline.py`."""

import pytest

from campaignpilot.contracts import AnswerStatus, RootCause
from campaignpilot.pipeline import run_pipeline

META_CAMPAIGNS = [f"cmp_{number:02d}" for number in range(6, 11)]


@pytest.mark.parametrize(
    ("scenario_id", "expected_causes", "expected_exact_map"),
    [
        ("sc_001", [RootCause.cpc_increase], {RootCause.cpc_increase: ["cmp_06"]}),
        ("sc_003", [RootCause.tracking_loss], {RootCause.tracking_loss: META_CAMPAIGNS}),
        ("sc_004", [RootCause.budget_cap], {RootCause.budget_cap: ["cmp_01"]}),
        ("sc_007", [RootCause.tracking_loss, RootCause.cpc_increase], None),
    ],
)
def test_diagnosis_entities_by_cause_populated(
    world_factory,
    detector_config,
    scenario_id: str,
    expected_causes: list[RootCause],
    expected_exact_map: dict[RootCause, list[str]] | None,
):
    """CA-1: `entities_by_cause` refleja las causas recortadas y sus campañas ordenadas."""
    conn, _ = world_factory(scenario_id)
    diagnosis = run_pipeline(conn, detector_config, week="2026-W48")

    assert diagnosis.status == AnswerStatus.answered
    assert diagnosis.root_causes == expected_causes
    assert set(diagnosis.entities_by_cause) == set(diagnosis.root_causes)
    for campaigns in diagnosis.entities_by_cause.values():
        assert campaigns
        assert campaigns == sorted(campaigns)
    union_entities = set().union(*diagnosis.entities_by_cause.values())
    assert union_entities == set(diagnosis.affected_entities)

    if expected_exact_map is not None:
        assert diagnosis.entities_by_cause == expected_exact_map
    else:
        assert diagnosis.entities_by_cause[RootCause.tracking_loss] == META_CAMPAIGNS
        cpc_campaigns = diagnosis.entities_by_cause[RootCause.cpc_increase]
        assert len(cpc_campaigns) == 1
        assert cpc_campaigns[0] in META_CAMPAIGNS


@pytest.mark.parametrize("scenario_id", ["sc_005", "sc_006", "sc_008"])
def test_diagnosis_entities_by_cause_empty_on_no_anomaly(
    world_factory,
    detector_config,
    scenario_id: str,
):
    """CA-1: en `no_anomaly`, `entities_by_cause` es `{}`."""
    conn, _ = world_factory(scenario_id)
    diagnosis = run_pipeline(conn, detector_config, week="2026-W48")

    assert diagnosis.status == AnswerStatus.no_anomaly
    assert diagnosis.entities_by_cause == {}
