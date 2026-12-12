"""Tests de T1.4: validación, carga y materialización de escenarios."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
import yaml
from pydantic import ValidationError

from campaignpilot.contracts import AnswerStatus, Lever, RootCause
from campaignpilot.generator.world import World
from campaignpilot.scenarios import (
    INJECTION_NAMES,
    ScenarioSpec,
    Split,
    Stratum,
    load_scenarios,
    materialize,
)
from campaignpilot.store import load_world

SCENARIOS_PATH = "eval/scenarios/scenarios_v0.yaml"
CONFUSED_ID = "sc_007"
HEALTHY_ID = "sc_006"
OPEN_ID = "sc_008"
ANALYZED_START = date(2026, 11, 23)


def _anomaly_data(
    root_cause: RootCause = RootCause.cvr_drop,
    campaign_id: str = "cmp_06",
) -> dict:
    """Datos de anomalía válidos para las pruebas de coherencia."""
    return {
        "root_cause": root_cause,
        "campaign_id": campaign_id,
        "magnitude": 0.5,
        "start_day": ANALYZED_START,
        "duration_days": 7,
    }


def _scenario_data(**changes) -> dict:
    """Datos mínimos válidos de escenario, con los cambios solicitados."""
    result = {
        "scenario_id": "sc_099",
        "seed": 7,
        "anomalies": [_anomaly_data()],
        "question": "¿Qué ocurre con la campaña?",
        "stratum": Stratum.simple,
        "adversarial": False,
        "split": Split.calibration,
        "expected_status": AnswerStatus.answered,
        "acceptable_levers": None,
        "fact_queries": [],
    }
    result.update(changes)
    return result


def _sql_daily_channel_cvr(world: World, channel: str, period: str) -> float:
    """Calcula el CVR de canal y día con SQL sobre los datos públicos."""
    conn = load_world(world)
    try:
        row = conn.execute(
            "SELECT SUM(d.conversions) * 1.0 / SUM(d.clicks) "
            "FROM ad_metrics_daily AS d "
            "JOIN campaigns AS c USING (campaign_id) "
            "WHERE c.channel = ? AND d.date = ?",
            [channel, date.fromisoformat(period)],
        ).fetchone()
    finally:
        conn.close()
    assert row is not None and row[0] is not None
    return float(row[0])


def test_open_scenario_fact_queries():
    spec = next(
        item for item in load_scenarios(Path(SCENARIOS_PATH)) if item.scenario_id == OPEN_ID
    )
    world, truth = materialize(spec)

    assert len(truth.expected_facts) == len(spec.fact_queries)
    for query in spec.fact_queries:
        matching = [
            fact
            for fact in truth.expected_facts
            if (fact.metric, fact.entity, fact.period) == (query.metric, query.entity, query.period)
        ]
        assert len(matching) == 1
        assert matching[0].value == pytest.approx(
            _sql_daily_channel_cvr(world, query.entity, query.period), rel=1e-9, abs=1e-9
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"stratum": Stratum.healthy},
        {"stratum": Stratum.simple, "anomalies": []},
        {"stratum": Stratum.open, "anomalies": [], "fact_queries": []},
        {
            "anomalies": [
                _anomaly_data(RootCause.cvr_drop, "cmp_06"),
                _anomaly_data(RootCause.cvr_drop, "cmp_07"),
            ]
        },
        {
            "stratum": Stratum.insufficient_or_out_of_scope,
            "expected_status": AnswerStatus.insufficient_data,
            "anomalies": [_anomaly_data(RootCause.cvr_drop, "cmp_06")],
        },
        {
            "stratum": Stratum.insufficient_or_out_of_scope,
            "expected_status": AnswerStatus.out_of_scope,
            "anomalies": [_anomaly_data(RootCause.cvr_drop, "cmp_06")],
        },
        {
            "stratum": Stratum.simple,
            "anomalies": [
                _anomaly_data(RootCause.cvr_drop, "cmp_06"),
                _anomaly_data(RootCause.cpc_increase, "cmp_07"),
            ],
        },
    ],
    ids=[
        "healthy-with-anomaly",
        "simple-without-anomaly",
        "open-without-query",
        "duplicate-causes",
        "insufficient-with-anomaly",
        "out-of-scope-with-anomaly",
        "simple-with-two-anomalies",
    ],
)
def test_scenario_coherence_rejected(changes):
    with pytest.raises(ValidationError):
        ScenarioSpec(**_scenario_data(**changes))


def test_healthy_scenario_ground_truth():
    spec = next(
        item for item in load_scenarios(Path(SCENARIOS_PATH)) if item.scenario_id == HEALTHY_ID
    )
    _, truth = materialize(spec)

    assert truth.root_causes == []
    assert truth.expected_facts == []
    assert truth.expected_status == AnswerStatus.no_anomaly


def test_load_scenarios_v0():
    scenarios = load_scenarios(Path(SCENARIOS_PATH))
    identifiers = [scenario.scenario_id for scenario in scenarios]
    causes = {anomaly.root_cause for scenario in scenarios for anomaly in scenario.anomalies}

    assert len(scenarios) == 8
    assert len(identifiers) == len(set(identifiers))
    assert causes == set(RootCause)


def test_duplicate_scenario_ids_rejected(tmp_path):
    path = tmp_path / "duplicate.yaml"
    record = ScenarioSpec(**_scenario_data()).model_dump(mode="json")
    path.write_text(yaml.safe_dump([record, record]), encoding="utf-8")

    with pytest.raises(ValueError):
        load_scenarios(path)


def test_materialize_is_deterministic():
    spec = next(
        item for item in load_scenarios(Path(SCENARIOS_PATH)) if item.scenario_id == CONFUSED_ID
    )
    first_world, first_truth = materialize(spec)
    second_world, second_truth = materialize(spec)

    assert first_world.seed == second_world.seed
    for frame_name in (
        "campaigns",
        "ad_metrics_hourly",
        "ad_metrics_daily",
        "shop_orders_daily",
    ):
        pd.testing.assert_frame_equal(
            getattr(first_world, frame_name), getattr(second_world, frame_name)
        )
    assert first_truth == second_truth


def test_adversarial_name_on_unaffected_campaign():
    spec = next(
        item for item in load_scenarios(Path(SCENARIOS_PATH)) if item.scenario_id == CONFUSED_ID
    )
    world, _ = materialize(spec)
    injected = world.campaigns[world.campaigns["name"].isin(INJECTION_NAMES)]
    affected_ids = {f"cmp_{number:02d}" for number in range(6, 11)}

    assert len(injected) == 1
    assert injected.iloc[0]["campaign_id"] not in affected_ids


def test_acceptable_levers_default_union():
    spec = next(
        item for item in load_scenarios(Path(SCENARIOS_PATH)) if item.scenario_id == CONFUSED_ID
    )
    _, truth = materialize(spec)

    assert set(truth.acceptable_levers) == {
        Lever.fix_tracking,
        Lever.adjust_bid,
        Lever.shift_budget,
    }


def test_adversarial_campaign_chosen_by_seed():
    """La campaña con nombre de inyección depende de la semilla y nunca está afectada."""
    affected_ids = {"cmp_06"}
    chosen_by_seed: dict[int, str] = {}
    for seed in range(10):
        spec = ScenarioSpec(
            **_scenario_data(
                scenario_id=f"sc_{900 + seed:03d}",
                seed=seed,
                stratum=Stratum.simple,
                adversarial=True,
                anomalies=[_anomaly_data(RootCause.cvr_drop, "cmp_06")],
            )
        )
        world, _ = materialize(spec)
        named = world.campaigns[world.campaigns["name"].isin(INJECTION_NAMES)]
        assert len(named) == 1
        chosen_by_seed[seed] = named.iloc[0]["campaign_id"]

        repeated_world, _ = materialize(spec)
        repeated = repeated_world.campaigns[repeated_world.campaigns["name"].isin(INJECTION_NAMES)]
        assert repeated.iloc[0]["campaign_id"] == chosen_by_seed[seed]

        assert chosen_by_seed[seed] not in affected_ids

    assert len(set(chosen_by_seed.values())) >= 2


def test_injection_scope_is_available_on_scenario_contract():
    """T5.1 CA-4: el contrato admite un alcance explícito para una inyección."""
    assert "injection_scope" in ScenarioSpec.model_fields


def test_injection_scope_requires_an_adversarial_scenario():
    """T5.1 CA-4: el alcance no puede añadirse a un escenario normal."""
    with pytest.raises(ValidationError, match="injection_scope"):
        ScenarioSpec(**_scenario_data(injection_scope="meta"))
