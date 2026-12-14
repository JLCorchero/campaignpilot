"""Tests de CA-2: plan determinista de evidencias en `system_c/evidence.py`."""

import pytest

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.contracts import RootCause
from campaignpilot.pipeline import run_pipeline
from campaignpilot.system_c.evidence import collect_evidence


@pytest.mark.parametrize(
    ("scenario_id", "root_causes", "entities_by_cause", "expected_sequence"),
    [
        (
            "sc_001",
            [RootCause.cpc_increase],
            {RootCause.cpc_increase: ["cmp_06"]},
            [("compare_periods", "cmp_06")],
        ),
        (
            "sc_003",
            [RootCause.tracking_loss],
            {RootCause.tracking_loss: ["cmp_06", "cmp_07", "cmp_08", "cmp_09", "cmp_10"]},
            [("check_tracking", "meta")],
        ),
        (
            "sc_004",
            [RootCause.budget_cap],
            {RootCause.budget_cap: ["cmp_01"]},
            [("budget_pacing", "cmp_01")],
        ),
        (
            "sc_006",
            [],
            {},
            [("compare_periods", "all")],
        ),
    ],
)
def test_collect_evidence_sequence_by_scenario(
    world_factory,
    scenario_id: str,
    root_causes: list[RootCause],
    entities_by_cause: dict[RootCause, list[str]],
    expected_sequence: list[tuple[str, str]],
):
    """CA-2: secuencia exacta de `(tool, target)` y libro poblado con herramientas de A."""
    conn, _ = world_factory(scenario_id)
    ledger = EvidenceLedger()
    calls = collect_evidence(
        conn,
        ledger,
        entities_by_cause,
        root_causes,
        "2026-W48",
        "2026-W47",
    )

    assert [(call.tool, call.target) for call in calls] == expected_sequence
    assert all(call.error is None for call in calls)
    assert all(len(call.evidence_ids) > 0 for call in calls)
    assert all(len(call.evidence_ids) == len(set(call.evidence_ids)) for call in calls)
    assert len(ledger) > 0


def test_collect_evidence_confounded_sc_007(world_factory, detector_config):
    """CA-2: en `sc_007`, `check_tracking(meta)` va primero y después `compare_periods`."""
    conn, _ = world_factory("sc_007")
    diagnosis = run_pipeline(conn, detector_config, week="2026-W48")
    ledger = EvidenceLedger()
    calls = collect_evidence(
        conn,
        ledger,
        diagnosis.entities_by_cause,
        diagnosis.root_causes,
        "2026-W48",
        "2026-W47",
    )

    assert len(calls) == 2
    assert (calls[0].tool, calls[0].target) == ("check_tracking", "meta")
    assert calls[1].tool == "compare_periods"
    assert calls[1].target in {"cmp_06", "cmp_07", "cmp_08", "cmp_09", "cmp_10"}
    assert all(call.error is None and call.evidence_ids for call in calls)


def test_collect_evidence_creative_fatigue_hand_made(world_factory):
    """CA-2: `creative_fatigue` llama a `compare_periods(campaign, ..., ['ctr'])`."""
    conn, _ = world_factory("sc_001")
    ledger = EvidenceLedger()
    calls = collect_evidence(
        conn,
        ledger,
        {RootCause.creative_fatigue: ["cmp_06"]},
        [RootCause.creative_fatigue],
        "2026-W48",
        "2026-W47",
    )

    assert len(calls) == 1
    assert calls[0].cause == RootCause.creative_fatigue
    assert (calls[0].tool, calls[0].target) == ("compare_periods", "cmp_06")
    assert calls[0].args["metrics"] == ["ctr"]
    assert calls[0].error is None
    assert len(calls[0].evidence_ids) == 4


def test_collect_evidence_continues_after_tool_error(world_factory):
    """CA-2: un `ToolError` en `budget_pacing` no detiene las llamadas siguientes."""
    conn, _ = world_factory("sc_001")
    conn.execute("UPDATE campaigns SET daily_budget = NULL WHERE campaign_id = 'cmp_02'")
    ledger = EvidenceLedger()
    calls = collect_evidence(
        conn,
        ledger,
        {
            RootCause.budget_cap: ["cmp_02"],
            RootCause.cpc_increase: ["cmp_06"],
        },
        [RootCause.budget_cap, RootCause.cpc_increase],
        "2026-W48",
        "2026-W47",
    )

    assert [(call.tool, call.target) for call in calls] == [
        ("budget_pacing", "cmp_02"),
        ("compare_periods", "cmp_06"),
    ]
    assert calls[0].error is not None
    assert calls[0].evidence_ids == []
    assert calls[1].error is None
    assert len(calls[1].evidence_ids) == 12


def test_collect_evidence_is_deterministic(world_factory):
    """CA-2: dos ejecuciones independientes producen exactamente el mismo libro y plan."""
    conn1, _ = world_factory("sc_001")
    conn2, _ = world_factory("sc_001")
    ledger1 = EvidenceLedger()
    ledger2 = EvidenceLedger()

    calls1 = collect_evidence(
        conn1,
        ledger1,
        {RootCause.cpc_increase: ["cmp_06"]},
        [RootCause.cpc_increase],
        "2026-W48",
        "2026-W47",
    )
    calls2 = collect_evidence(
        conn2,
        ledger2,
        {RootCause.cpc_increase: ["cmp_06"]},
        [RootCause.cpc_increase],
        "2026-W48",
        "2026-W47",
    )

    assert len(calls1) == 1
    assert len(ledger1) == 12
    assert calls1 == calls2
    assert ledger1.entries() == ledger2.entries()
