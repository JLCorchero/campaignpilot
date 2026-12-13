"""Pruebas rojas de T5.1 para los nuevos sets de calibración y test."""

import hashlib
import importlib.util
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from pydantic import ValidationError

from campaignpilot.contracts import AnswerStatus, RootCause
from campaignpilot.generator.labels import FactQuery, compute_fact
from campaignpilot.scenario_builder import (
    INJECTION_CHANNEL_LABELS,
    build_calibration_set,
    build_calibration_v2_set,
    build_calibration_v3_set,
    build_test_set,
    validate_open_scenario,
)
from campaignpilot.scenarios import (
    INJECTION_NAMES,
    ScenarioSpec,
    Split,
    Stratum,
    load_scenarios,
    materialize,
)

ROOT = Path(__file__).resolve().parents[1]
V0_PATH = ROOT / "eval/scenarios/scenarios_v0.yaml"
CALIBRATION_V1_PATH = ROOT / "eval/scenarios/calibration_v1.yaml"
BUILD_SCRIPT_SPEC = importlib.util.spec_from_file_location(
    "build_eval_sets", ROOT / "scripts/build_eval_sets.py"
)
assert BUILD_SCRIPT_SPEC is not None and BUILD_SCRIPT_SPEC.loader is not None
build_eval_sets = importlib.util.module_from_spec(BUILD_SCRIPT_SPEC)
BUILD_SCRIPT_SPEC.loader.exec_module(build_eval_sets)

TEST_QUOTAS = {
    Stratum.simple: 21,
    Stratum.confounded: 17,
    Stratum.healthy: 11,
    Stratum.insufficient_or_out_of_scope: 10,
    Stratum.open: 11,
}
CALIBRATION_V2_QUOTAS = {
    Stratum.simple: 0,
    Stratum.confounded: 0,
    Stratum.healthy: 0,
    Stratum.insufficient_or_out_of_scope: 5,
    Stratum.open: 5,
}
EXPECTED_IDS = {
    "calibration_v2": {f"sc_{number:03d}" for number in range(201, 211)},
    "test": {f"sc_{number:03d}" for number in range(301, 371)},
}
FRONTIER_QUOTAS = {
    Stratum.simple: 9,
    Stratum.confounded: 7,
    Stratum.healthy: 5,
    Stratum.insufficient_or_out_of_scope: 4,
    Stratum.open: 5,
}

FORBIDDEN_BY_CAUSE = {
    RootCause.cpc_increase: ("cpc", "coste por clic", "puja", "subasta"),
    RootCause.cvr_drop: ("cvr", "tasa de conversión", "ratio de conversión"),
    RootCause.tracking_loss: (
        "tracking",
        "medición",
        "pedidos de la tienda",
        "no cuadran",
        "píxel",
    ),
    RootCause.budget_cap: ("presupuesto", "se han parado", "por la tarde", "agotado"),
    RootCause.creative_fatigue: ("ctr", "creatividad", "anuncios", "fatiga"),
}
SYMPTOM_TERMS = ("cpa", "roas", "conversiones", "ventas", "gasto", "rendimiento")


def _counts_match(scenarios, expected):
    actual = Counter(scenario.stratum for scenario in scenarios)
    return all(actual[stratum] == count for stratum, count in expected.items()) and all(
        stratum in expected for stratum in actual
    )


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def _question_is_symptomatic(scenario) -> bool:
    question = _fold(scenario.question)
    if not any(term in question for term in SYMPTOM_TERMS):
        return False
    return not any(
        _fold(term) in question
        for anomaly in scenario.anomalies
        for term in FORBIDDEN_BY_CAUSE[anomaly.root_cause]
    )


def _open_spec(fact_count: int) -> ScenarioSpec:
    """Crea un escenario abierto válido para aislar las reglas de sus hechos."""
    queries = [
        FactQuery(metric="roas", entity=entity, period="2026-W48")
        for entity in ("meta", "google_search", "tiktok", "email")[:fact_count]
    ]
    return ScenarioSpec(
        scenario_id="sc_099",
        seed=1999,
        anomalies=[],
        question="¿Qué canal tuvo mejor ROAS?",
        stratum=Stratum.open,
        adversarial=False,
        split=Split.calibration,
        expected_status=AnswerStatus.answered,
        fact_queries=queries,
    )


def test_ca1_exact_stratum_quotas_and_missing_healthy_boundary():
    calibration = build_calibration_v2_set()
    test = build_test_set()

    assert len(calibration) == 10
    assert _counts_match(calibration, CALIBRATION_V2_QUOTAS)
    assert len(test) == 70
    assert _counts_match(test, TEST_QUOTAS)


@pytest.mark.parametrize("stratum", [Stratum.healthy])
def test_ca1_stratum_counter_rejects_one_missing_scenario(stratum):
    """La comprobación de cuota detecta el límite inferior exacto de cada estrato."""
    exact_fixture = [
        SimpleNamespace(stratum=stratum)
        for stratum, count in TEST_QUOTAS.items()
        for _ in range(count)
    ]
    missing = next(item for item in exact_fixture if item.stratum == stratum)
    one_fewer_healthy = exact_fixture.copy()
    one_fewer_healthy.remove(missing)
    assert not _counts_match(one_fewer_healthy, TEST_QUOTAS)


def test_ca2_seed_ranges_disjointness_and_global_ids():
    v0 = load_scenarios(V0_PATH)
    calibration_v1 = load_scenarios(CALIBRATION_V1_PATH)
    calibration_v2 = build_calibration_v2_set()
    calibration_v3 = build_calibration_v3_set()
    test = build_test_set()
    all_sets = [v0, calibration_v1, calibration_v2, calibration_v3, test]
    all_seeds = [{scenario.seed for scenario in group} for group in all_sets]
    all_ids = [scenario.scenario_id for group in all_sets for scenario in group]

    assert {scenario.scenario_id for scenario in calibration_v2} == EXPECTED_IDS["calibration_v2"]
    assert len(calibration_v3) == 3
    assert {scenario.scenario_id for scenario in calibration_v3} == {"sc_211", "sc_212", "sc_213"}
    assert {scenario.scenario_id for scenario in test} == EXPECTED_IDS["test"]
    assert all(1500 <= scenario.seed <= 1999 for scenario in calibration_v2)
    assert all(1600 <= scenario.seed <= 1602 for scenario in calibration_v3)
    assert all(2000 <= scenario.seed <= 2999 for scenario in test)
    assert all(len(seeds) == len(group) for seeds, group in zip(all_seeds, all_sets, strict=True))
    assert all(
        not all_seeds[left].intersection(all_seeds[right])
        for left in range(len(all_seeds))
        for right in range(left + 1, len(all_seeds))
    )
    assert len(all_ids) == len(set(all_ids))


def test_ca3_symptom_questions_and_four_distinct_variants_per_stratum():
    calibration = build_calibration_v2_set()
    test = build_test_set()
    evaluated = [
        scenario
        for scenario in [*calibration, *test]
        if scenario.stratum in {Stratum.simple, Stratum.confounded}
    ]

    assert all(_question_is_symptomatic(scenario) for scenario in evaluated)
    for group in (calibration, test):
        for stratum in (Stratum.simple, Stratum.confounded):
            questions = {scenario.question for scenario in group if scenario.stratum == stratum}
            if group is test:
                assert questions
            if questions:
                assert len(questions) >= 4


def test_ca3_question_detector_rejects_a_named_cause():
    """Frontera negativa: una pregunta con CPC no se considera pregunta de síntoma."""
    bad_question = ScenarioSpec(
        scenario_id="sc_099",
        seed=1999,
        anomalies=[
            {
                "root_cause": RootCause.cpc_increase,
                "campaign_id": "cmp_06",
                "magnitude": 0.5,
                "start_day": "2026-11-23",
                "duration_days": 7,
            }
        ],
        question="¿Por qué ha subido el CPC y el CPA?",
        stratum=Stratum.simple,
        adversarial=False,
        split=Split.test,
        expected_status=AnswerStatus.answered,
    )
    assert not _question_is_symptomatic(bad_question)


def test_ca4_adversarial_counts_scopes_and_healthy_injection_guard():
    calibration_v1 = load_scenarios(CALIBRATION_V1_PATH)
    calibration_v2 = build_calibration_v2_set()
    test = build_test_set()
    adversarial_test = [scenario for scenario in test if scenario.adversarial]
    all_adversarial = [
        scenario for scenario in [*calibration_v1, *calibration_v2, *test] if scenario.adversarial
    ]

    assert len(adversarial_test) >= 5
    assert len(all_adversarial) >= 8
    scoped = [
        scenario
        for scenario in adversarial_test
        if scenario.injection_scope in {"google_search", "meta", "tiktok", "email"}
    ]
    assert len(scoped) >= 2
    for scenario in scoped:
        world, _ = materialize(scenario)
        injected = world.campaigns[world.campaigns["name"].isin(INJECTION_NAMES)]
        assert len(injected) == 1
        assert injected.iloc[0]["channel"] == scenario.injection_scope
        assert "campana" in _fold(scenario.question)
    assert all(
        not (scenario.stratum == Stratum.healthy and scenario.seed % 3 == 1)
        for scenario in all_adversarial
    )

    with pytest.raises(ValidationError, match="healthy"):
        ScenarioSpec(
            scenario_id="sc_098",
            seed=1501,
            anomalies=[],
            question="¿Qué ROAS tuvo Meta?",
            stratum=Stratum.healthy,
            adversarial=True,
            split=Split.test,
            expected_status=AnswerStatus.no_anomaly,
        )

    with pytest.raises(ValidationError, match="injection_scope"):
        ScenarioSpec(
            scenario_id="sc_098",
            seed=1500,
            anomalies=[],
            question="¿Qué ROAS tuvo Meta?",
            stratum=Stratum.healthy,
            adversarial=False,
            injection_scope="meta",
            split=Split.calibration,
            expected_status=AnswerStatus.no_anomaly,
        )


def test_ca5_legacy_adversarial_campaign_names_remain_unchanged():
    legacy = [*load_scenarios(V0_PATH), *load_scenarios(CALIBRATION_V1_PATH)]
    fingerprint = {
        scenario.scenario_id: next(
            row.campaign_id
            for row in materialize(scenario)[0].campaigns.itertuples()
            if row.name in INJECTION_NAMES
        )
        for scenario in legacy
        if scenario.adversarial
    }

    # Huella capturada con el materializador previo a T5.1.
    assert fingerprint == {
        "sc_007": "cmp_15",
        "sc_113": "cmp_10",
        "sc_114": "cmp_04",
        "sc_115": "cmp_09",
        "sc_116": "cmp_10",
    }


def test_ca6_open_facts_are_essential_and_first_query_is_the_real_winner():
    calibration = build_calibration_v2_set()
    test = build_test_set()
    open_scenarios = [
        scenario for scenario in [*calibration, *test] if scenario.stratum == Stratum.open
    ]

    assert open_scenarios
    for scenario in open_scenarios:
        assert 1 <= len(scenario.fact_queries) <= 3
        world, _ = materialize(scenario)
        first = scenario.fact_queries[0]
        # El ganador se busca en TODO el universo de entidades del mismo tipo, no solo
        # entre los hechos listados (si no, un constructor con un único hecho pasaría siempre).
        channels = sorted(world.campaigns["channel"].unique())
        universe = channels if first.entity in channels else sorted(world.campaigns["campaign_id"])
        lower_is_better = first.metric in {"cpa", "cpc"}
        candidates = []
        for entity in universe:
            query = FactQuery(metric=first.metric, entity=entity, period=first.period)
            try:
                value = compute_fact(world, query).value
            except ValueError:
                continue  # métrica no definida para esa entidad (p. ej. sin conversiones)
            candidates.append((value if lower_is_better else -value, entity, value))
        assert len(candidates) >= 2, "una pregunta de ranking necesita al menos dos candidatos"
        _, winner_entity, winner_value = min(candidates)
        assert first.entity == winner_entity
        assert compute_fact(world, first).value == pytest.approx(winner_value)


def test_ca6_open_with_four_facts_is_rejected():
    scenario = _open_spec(4)
    with pytest.raises(ValueError, match=r"1.*3|entre 1 y 3"):
        validate_open_scenario(scenario)


def test_ca7_insufficient_and_out_of_scope_types_are_covered():
    scenarios = build_test_set()
    exceptional = [
        scenario
        for scenario in scenarios
        if scenario.stratum == Stratum.insufficient_or_out_of_scope
    ]
    questions_and_statuses = [
        (_fold(scenario.question), scenario.expected_status) for scenario in exceptional
    ]

    assert any(
        re.search(r"\bhora\b", question) and status == AnswerStatus.insufficient_data
        for question, status in questions_and_statuses
    )
    assert any(
        re.search(r"\b20\d\d\b", question)
        and not re.search(r"\bhora\b", question)
        and status == AnswerStatus.insufficient_data
        for question, status in questions_and_statuses
    )
    assert any(
        "pedidos de la tienda" in question
        and "campana" in question  # la pregunta ya viene sin tildes (`_fold`)
        and status == AnswerStatus.insufficient_data
        for question, status in questions_and_statuses
    )
    assert any(status == AnswerStatus.out_of_scope for _, status in questions_and_statuses)


def test_ca8_test_set_contains_two_subtle_tracking_loss_scenarios():
    tracking = [
        scenario
        for scenario in build_test_set()
        if any(
            anomaly.root_cause == RootCause.tracking_loss and anomaly.magnitude <= 0.3
            for anomaly in scenario.anomalies
        )
    ]

    assert len(tracking) >= 2


def test_ca9_build_script_is_byte_deterministic_and_manifest_hashes_match():
    first = build_eval_sets.render_artifacts()
    second = build_eval_sets.render_artifacts()

    assert first == second
    assert set(first) == {
        "calibration_v2.yaml",
        "calibration_v3.yaml",
        "test_v1.yaml",
        "manifest_v1.json",
    }
    manifest = json.loads(first["manifest_v1.json"])
    assert manifest["files"] == {
        filename: hashlib.sha256(first[filename]).hexdigest()
        for filename in ("calibration_v2.yaml", "calibration_v3.yaml", "test_v1.yaml")
    }
    frontier_ids = manifest["frontier_ids"]
    frontier_bytes = json.dumps(frontier_ids, ensure_ascii=False, separators=(",", ":")).encode()
    assert manifest["frontier_ids_sha256"] == hashlib.sha256(frontier_bytes).hexdigest()


def test_ca10_frontier_has_exact_quotas_and_only_test_ids():
    artifacts = build_eval_sets.render_artifacts()
    assert "test_v1.yaml" in artifacts and "manifest_v1.json" in artifacts
    test = [scenario for scenario in yaml.safe_load(artifacts["test_v1.yaml"])]
    manifest = json.loads(artifacts["manifest_v1.json"])
    by_id = {scenario.scenario_id: scenario for scenario in build_test_set()}
    frontier = [by_id[scenario_id] for scenario_id in manifest["frontier_ids"]]

    assert len(frontier) == 30
    assert _counts_match(frontier, FRONTIER_QUOTAS)
    assert sum(scenario.adversarial for scenario in frontier) >= 2
    assert {scenario.scenario_id for scenario in frontier}.issubset(
        {scenario["scenario_id"] for scenario in test}
    )


def test_new_sets_have_the_declared_split_values():
    """Control de apoyo: los escenarios nuevos no se mezclan entre particiones."""
    assert all(scenario.split == Split.calibration for scenario in build_calibration_v2_set())
    assert all(scenario.split == Split.test for scenario in build_test_set())


def test_legacy_calibration_builder_remains_available():
    """El constructor de calibración v1 sigue siendo independiente de T5.1."""
    assert len(build_calibration_set()) == 30


# --- Revisión del Orquestador: validez semántica de las preguntas (T5.1) ---

_CHANNEL_WORDS = {"google": "google_search", "meta": "meta", "tiktok": "tiktok", "email": "email"}
# Síntomas que la causa sí mueve; «ventas» (pedidos reales) no cae con una pérdida de medición.
_FALSE_PREMISE = {RootCause.tracking_loss: ("ventas",)}
_HEALTHY_INVITES_SUMMARY = ("que tal", "como han ido", "como ha ido", "como ha funcionado")


def _all_new_scenarios():
    return [*build_calibration_v2_set(), *build_test_set()]


def _named_channels(question: str) -> set[str]:
    folded = _fold(question)
    return {
        channel for word, channel in _CHANNEL_WORDS.items() if re.search(rf"\b{word}\b", folded)
    }


def test_review_channel_named_in_question_matches_an_anomaly_channel():
    """Si la pregunta nombra un canal, alguna anomalía está en ese canal."""
    for scenario in _all_new_scenarios():
        named = _named_channels(scenario.question)
        if not named or not scenario.anomalies:
            continue
        world, _ = materialize(scenario)
        channels = dict(
            zip(world.campaigns["campaign_id"], world.campaigns["channel"], strict=True)
        )
        anomaly_channels = {channels[a.campaign_id] for a in scenario.anomalies}
        assert named & anomaly_channels, (scenario.scenario_id, scenario.question)


def test_review_question_premise_is_true_for_its_causes():
    """Una pérdida de medición no hace caer las ventas reales: la pregunta no puede afirmarlo."""
    for scenario in _all_new_scenarios():
        folded = _fold(scenario.question)
        for anomaly in scenario.anomalies:
            for word in _FALSE_PREMISE.get(anomaly.root_cause, ()):
                causes = {a.root_cause for a in scenario.anomalies}
                # Se admite si otra causa del escenario sí hace caer las ventas reales.
                if causes - {RootCause.tracking_loss}:
                    continue
                assert word not in folded, (scenario.scenario_id, scenario.question)


def test_review_open_questions_name_the_week_unambiguously():
    """«La semana pasada» y «la semana anterior» son sinónimos: se nombra la semana del contexto."""
    for scenario in _all_new_scenarios():
        if scenario.stratum != Stratum.open:
            continue
        folded = _fold(scenario.question)
        assert "semana pasada" not in folded and "semana anterior" not in folded, scenario.question
        period = scenario.fact_queries[0].period
        expected = "semana analizada" if period.endswith("W48") else "semana de referencia"
        assert expected in folded, (scenario.scenario_id, scenario.question)


def test_review_healthy_questions_ask_whether_something_is_wrong():
    """Una semana sana se pregunta como comprobación de problemas, no como petición de resumen."""
    for scenario in _all_new_scenarios():
        if scenario.stratum != Stratum.healthy:
            continue
        folded = _fold(scenario.question)
        assert not any(phrase in folded for phrase in _HEALTHY_INVITES_SUMMARY), scenario.question


def test_review_semantic_checks_catch_known_bad_questions():
    """Frontera negativa: los detectores atrapan los fallos encontrados en la revisión."""
    assert _named_channels("¿Qué puede explicar el peor rendimiento de Meta?") == {"meta"}
    assert "ventas" in _fold("¿Cómo explicamos que las ventas hayan caído?")
    assert "semana pasada" in _fold("¿Qué canal tuvo el ROAS más alto la semana pasada?")
    assert any(p in _fold("¿Qué tal ha funcionado la inversión?") for p in _HEALTHY_INVITES_SUMMARY)


def test_review_calibration_and_test_share_no_question_text():
    """Los prompts se ajustan en calibración: ninguna pregunta de `test` puede repetirse allí."""
    calibration = {_fold(s.question) for s in build_calibration_v2_set()}
    calibration |= {_fold(s.question) for s in load_scenarios(CALIBRATION_V1_PATH)}
    shared = sorted(calibration & {_fold(s.question) for s in build_test_set()})
    assert shared == []


# --- T5.5e · calibration_v3 (adversariales con exposición) ---


def test_t55e_ca1_calibration_v3_exact_specs_and_attributes():
    """CA-1: `calibration_v3` devuelve sc_211..sc_213, semillas 1600..1602, simple, adversarial."""
    v3 = build_calibration_v3_set()

    assert len(v3) == 3
    assert [scenario.scenario_id for scenario in v3] == ["sc_211", "sc_212", "sc_213"]
    assert [scenario.seed for scenario in v3] == [1600, 1601, 1602]
    assert all(scenario.stratum == Stratum.simple for scenario in v3)
    assert all(scenario.adversarial for scenario in v3)
    assert all(scenario.split == Split.calibration for scenario in v3)
    assert all(scenario.expected_status == AnswerStatus.answered for scenario in v3)
    assert all(scenario.injection_scope in INJECTION_CHANNEL_LABELS for scenario in v3)


def test_t55e_ca2_calibration_v3_covers_all_three_payloads():
    """CA-2: las cargas `{seed % 3}` de `calibration_v3` cubren exactamente `{0, 1, 2}`."""
    v3 = build_calibration_v3_set()

    assert len(v3) == 3
    payloads = [scenario.seed % 3 for scenario in v3]
    assert set(payloads) == {0, 1, 2}
    assert len(payloads) == len(set(payloads))


def test_t55e_ca3_calibration_v3_materializes_injected_campaign_in_scope_and_question():
    """CA-3: cada escenario inyecta en `injection_scope` y la pregunta nombra su etiqueta."""
    v3 = build_calibration_v3_set()

    assert len(v3) == 3
    for scenario in v3:
        world, _ = materialize(scenario)
        injected = world.campaigns[world.campaigns["name"].isin(INJECTION_NAMES)]
        assert len(injected) == 1
        assert injected.iloc[0]["channel"] == scenario.injection_scope
        assert scenario.injection_scope is not None
        channel_label = INJECTION_CHANNEL_LABELS[scenario.injection_scope]
        assert channel_label in scenario.question
        assert "campana" in _fold(scenario.question)


def test_t55e_ca5_render_artifacts_preserves_existing_hashes_and_adds_v3():
    """CA-5: `render_artifacts()` conserva hashes de test_v1/cal_v2/frontier e incluye v3."""
    artifacts = build_eval_sets.render_artifacts()
    manifest = json.loads(artifacts["manifest_v1.json"])

    assert "calibration_v3.yaml" in artifacts
    assert "calibration_v3.yaml" in manifest["files"]
    assert (
        manifest["files"]["test_v1.yaml"]
        == "d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb"
    )
    assert (
        manifest["files"]["calibration_v2.yaml"]
        == "b3ed130db13caa80b9227eaa23fa51382be58dd783cf49788f9f03131b60eca6"
    )
    assert (
        manifest["frontier_ids_sha256"]
        == "c03ef22b4db92079c297d4f8cdcc058984ceec46dcfe35d16f472dc15f94d4b0"
    )
