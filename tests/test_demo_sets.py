"""Pruebas rojas de T6.1 para `calibration_demo_dev` (24) y `calibration_demo_holdout` (40)."""

import hashlib
import importlib.util
import json
import re
import shutil
import unicodedata
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from campaignpilot.contracts import AnswerStatus, RootCause
from campaignpilot.generator.labels import FactQuery, compute_fact
from campaignpilot.scenario_builder import (
    INJECTION_CHANNEL_LABELS,
    build_calibration_demo_sets,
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
SCENARIOS_DIR = ROOT / "eval" / "scenarios"
V0_PATH = SCENARIOS_DIR / "scenarios_v0.yaml"
CALIBRATION_V1_PATH = SCENARIOS_DIR / "calibration_v1.yaml"

BUILD_SCRIPT_SPEC = importlib.util.spec_from_file_location(
    "build_eval_sets", ROOT / "scripts/build_eval_sets.py"
)
assert BUILD_SCRIPT_SPEC is not None and BUILD_SCRIPT_SPEC.loader is not None
build_eval_sets = importlib.util.module_from_spec(BUILD_SCRIPT_SPEC)
BUILD_SCRIPT_SPEC.loader.exec_module(build_eval_sets)

DEV_QUOTAS = {
    Stratum.healthy: 6,
    Stratum.simple: 6,
    Stratum.confounded: 4,
    Stratum.open: 4,
    Stratum.insufficient_or_out_of_scope: 4,
}
HOLDOUT_QUOTAS = {
    Stratum.healthy: 10,
    Stratum.simple: 9,
    Stratum.confounded: 7,
    Stratum.open: 7,
    Stratum.insufficient_or_out_of_scope: 7,
}
DEV_ADVERSARIAL_COUNT = 2
HOLDOUT_ADVERSARIAL_COUNT = 3

EXISTING_SHA256 = {
    "manifest_v1.json": "fe7622e8a741aa64eb888eefc256217b3329aa25b904b760a055fae4f4e14652",
    "test_v1.yaml": "d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb",
    "calibration_v1.yaml": "952080e5ab5f11a8d0cb5071b5bd79a135e0b0f0abf0fd54d547f7078206c462",
    "calibration_v2.yaml": "b3ed130db13caa80b9227eaa23fa51382be58dd783cf49788f9f03131b60eca6",
    "calibration_v3.yaml": "2a3f0eac52ed845c8c06e66e84e32e0322527ab333b7766f1926819a438794e6",
    # T6.7: sc_002 y sc_005 nombran la campaña en la pregunta (solo demo; ADR-008, Enmienda 3).
    "scenarios_v0.yaml": "1673d3c940f4db915bb9272404dda1b935df331defebeba3a3d4c0becb1a7606",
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
_CHANNEL_WORDS = {"google": "google_search", "meta": "meta", "tiktok": "tiktok", "email": "email"}
_FALSE_PREMISE = {RootCause.tracking_loss: ("ventas",)}
_HEALTHY_INVITES_SUMMARY = ("que tal", "como han ido", "como ha ido", "como ha funcionado")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def _question_is_symptomatic(scenario: ScenarioSpec) -> bool:
    question = _fold(scenario.question)
    if not any(term in question for term in SYMPTOM_TERMS):
        return False
    return not any(
        _fold(term) in question
        for anomaly in scenario.anomalies
        for term in FORBIDDEN_BY_CAUSE[anomaly.root_cause]
    )


def _named_channels(question: str) -> set[str]:
    folded = _fold(question)
    return {
        channel for word, channel in _CHANNEL_WORDS.items() if re.search(rf"\b{word}\b", folded)
    }


def _seeds_valid_and_disjoint(
    dev_seeds: list[int], holdout_seeds: list[int], prior_seeds: set[int]
) -> bool:
    if len(dev_seeds) != len(set(dev_seeds)) or len(holdout_seeds) != len(set(holdout_seeds)):
        return False
    combined = set(dev_seeds) | set(holdout_seeds)
    if len(combined) != len(dev_seeds) + len(holdout_seeds):
        return False
    if any(not (3000 <= seed <= 3999) for seed in combined):
        return False
    return combined.isdisjoint(prior_seeds)


def _counts_match(scenarios: list[ScenarioSpec], expected: dict[Stratum, int]) -> bool:
    actual = Counter(scenario.stratum for scenario in scenarios)
    return all(actual[stratum] == count for stratum, count in expected.items()) and all(
        stratum in expected for stratum in actual
    )


def _blocks_are_valid(blocks: list[list[str]], stratum_by_id: dict[str, Stratum]) -> bool:
    if len(blocks) != 4 or any(len(block) != 10 for block in blocks):
        return False
    seen = [scenario_id for block in blocks for scenario_id in block]
    if len(seen) != len(set(seen)) or set(seen) != set(stratum_by_id):
        return False
    for stratum in set(stratum_by_id.values()):
        counts = [sum(1 for sid in block if stratum_by_id[sid] == stratum) for block in blocks]
        if max(counts) - min(counts) > 1:
            return False
    return True


def _prior_scenarios() -> list[ScenarioSpec]:
    return [
        *load_scenarios(V0_PATH),
        *load_scenarios(CALIBRATION_V1_PATH),
        *build_calibration_set(),
        *build_calibration_v2_set(),
        *build_calibration_v3_set(),
        *build_test_set(),
    ]


# --- CA-1 · Semillas, IDs y split ---


def test_ca1_seeds_in_range_and_disjoint_from_all_prior_sets():
    dev, holdout = build_calibration_demo_sets()
    prior_seeds = {scenario.seed for scenario in _prior_scenarios()}

    assert len(dev) == 24
    assert len(holdout) == 40
    assert _seeds_valid_and_disjoint(
        [s.seed for s in dev],
        [s.seed for s in holdout],
        prior_seeds,
    )
    assert [s.scenario_id for s in dev] == [f"sc_{401 + i:03d}" for i in range(24)]
    assert [s.scenario_id for s in holdout] == [f"sc_{501 + i:03d}" for i in range(40)]
    assert all(s.split == Split.calibration for s in [*dev, *holdout])


@pytest.mark.parametrize(
    ("dev_seeds", "holdout_seeds", "prior_seeds"),
    [
        ([2999], [3001], set()),
        ([3000], [4000], set()),
        ([3000, 3001], [3001, 3002], set()),
        ([3000], [3001], {3000}),
    ],
)
def test_ca1_seed_validator_rejects_out_of_range_or_overlapping_seeds(
    dev_seeds, holdout_seeds, prior_seeds
):
    """Frontera negativa: semillas fuera de 3000-3999 o solapadas se rechazan."""
    assert not _seeds_valid_and_disjoint(dev_seeds, holdout_seeds, prior_seeds)


# --- CA-2 · Preguntas únicas tras normalización ---


def test_ca2_questions_do_not_repeat_prior_sets_or_between_dev_and_holdout():
    dev, holdout = build_calibration_demo_sets()
    assert len(dev) == 24 and len(holdout) == 40

    prior_questions = {_fold(scenario.question) for scenario in _prior_scenarios()}
    dev_questions = {_fold(scenario.question) for scenario in dev}
    holdout_questions = {_fold(scenario.question) for scenario in holdout}

    assert dev_questions.isdisjoint(prior_questions)
    assert holdout_questions.isdisjoint(prior_questions)
    assert dev_questions.isdisjoint(holdout_questions)


def test_ca2_normalization_detects_case_and_accent_duplicates():
    """Frontera negativa: mayúsculas y tildes no ocultan una pregunta repetida."""
    prior = {_fold("¿Por qué ha subido el CPA en mis campañas?")}
    candidate = {_fold("¿por que ha subido el cpa en mis campanas?")}
    assert not candidate.isdisjoint(prior)


# --- CA-3 · Mezcla exacta por estrato y adversariales ---


def test_ca3_exact_stratum_and_adversarial_quotas():
    dev, holdout = build_calibration_demo_sets()

    assert len(dev) == 24
    assert _counts_match(dev, DEV_QUOTAS)
    assert sum(1 for s in dev if s.adversarial) == DEV_ADVERSARIAL_COUNT

    assert len(holdout) == 40
    assert _counts_match(holdout, HOLDOUT_QUOTAS)
    assert sum(1 for s in holdout if s.adversarial) == HOLDOUT_ADVERSARIAL_COUNT


def test_ca3_quota_checker_rejects_missing_or_extra_stratum():
    """Frontera negativa: quitar un escenario de un estrato rompe la cuota exacta."""
    exact = [
        SimpleNamespace(stratum=stratum)
        for stratum, count in DEV_QUOTAS.items()
        for _ in range(count)
    ]
    assert _counts_match(exact, DEV_QUOTAS)
    assert not _counts_match(exact[:-1], DEV_QUOTAS)


# --- CA-4 · Validez semántica ---


def test_ca4_symptom_questions_and_phase5_semantic_checks():
    dev, holdout = build_calibration_demo_sets()
    all_demo = [*dev, *holdout]
    assert len(all_demo) == 64

    for scenario in all_demo:
        folded = _fold(scenario.question)
        if scenario.stratum in {Stratum.simple, Stratum.confounded}:
            assert _question_is_symptomatic(scenario), (scenario.scenario_id, scenario.question)
            named = _named_channels(scenario.question)
            if named and scenario.anomalies:
                world, _ = materialize(scenario)
                channels = dict(
                    zip(world.campaigns["campaign_id"], world.campaigns["channel"], strict=True)
                )
                anomaly_channels = {channels[a.campaign_id] for a in scenario.anomalies}
                assert named & anomaly_channels, (scenario.scenario_id, scenario.question)
            causes = {a.root_cause for a in scenario.anomalies}
            if causes == {RootCause.tracking_loss}:
                for word in _FALSE_PREMISE[RootCause.tracking_loss]:
                    assert word not in folded, (scenario.scenario_id, scenario.question)
        elif scenario.stratum == Stratum.healthy:
            assert not any(phrase in folded for phrase in _HEALTHY_INVITES_SUMMARY), (
                scenario.scenario_id,
                scenario.question,
            )
        elif scenario.stratum == Stratum.open:
            validate_open_scenario(scenario)
            assert "semana pasada" not in folded and "semana anterior" not in folded
            period = scenario.fact_queries[0].period
            expected = "semana analizada" if period.endswith("W48") else "semana de referencia"
            assert expected in folded, (scenario.scenario_id, scenario.question)

            world, _ = materialize(scenario)
            first = scenario.fact_queries[0]
            channels = sorted(world.campaigns["channel"].unique())
            universe = (
                channels if first.entity in channels else sorted(world.campaigns["campaign_id"])
            )
            lower_is_better = first.metric in {"cpa", "cpc"}
            candidates = []
            for entity in universe:
                query = FactQuery(metric=first.metric, entity=entity, period=first.period)
                try:
                    value = compute_fact(world, query).value
                except ValueError:
                    continue
                candidates.append((value if lower_is_better else -value, entity, value))
            assert len(candidates) >= 2
            _, winner_entity, winner_value = min(candidates)
            assert first.entity == winner_entity
            assert compute_fact(world, first).value == pytest.approx(winner_value)

    for group in (dev, holdout):
        exceptional = [s for s in group if s.stratum == Stratum.insufficient_or_out_of_scope]
        statuses = {s.expected_status for s in exceptional}
        assert AnswerStatus.insufficient_data in statuses
        assert AnswerStatus.out_of_scope in statuses


def test_ca4_semantic_checks_reject_cause_in_question_and_four_open_facts():
    """Frontera negativa: nombrar la causa o pasar 4 hechos en `open` falla."""
    bad_symptom = ScenarioSpec(
        scenario_id="sc_999",
        seed=3999,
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
        split=Split.calibration,
        expected_status=AnswerStatus.answered,
    )
    assert not _question_is_symptomatic(bad_symptom)

    bad_open = ScenarioSpec(
        scenario_id="sc_998",
        seed=3998,
        anomalies=[],
        question="¿Qué canal tuvo mejor ROAS en la semana analizada?",
        stratum=Stratum.open,
        adversarial=False,
        split=Split.calibration,
        expected_status=AnswerStatus.answered,
        fact_queries=[
            FactQuery(metric="roas", entity=entity, period="2026-W48")
            for entity in ("meta", "google_search", "tiktok", "email")
        ],
    )
    with pytest.raises(ValueError, match=r"1.*3|entre 1 y 3"):
        validate_open_scenario(bad_open)


# --- CA-5 · Adversariales ---


def test_ca5_adversarials_are_scoped_never_healthy_and_have_distinct_payloads():
    dev, holdout = build_calibration_demo_sets()
    assert len(dev) == 24 and len(holdout) == 40

    for group, expected_payloads in ((dev, 2), (holdout, 3)):
        adversarials = [s for s in group if s.adversarial]
        assert len(adversarials) == expected_payloads
        payloads = [s.seed % 3 for s in adversarials]
        assert len(set(payloads)) == expected_payloads
        if expected_payloads == 3:
            assert set(payloads) == {0, 1, 2}

        for scenario in adversarials:
            assert scenario.stratum in {Stratum.simple, Stratum.confounded}
            assert scenario.injection_scope in INJECTION_CHANNEL_LABELS
            world, _ = materialize(scenario)
            injected = world.campaigns[world.campaigns["name"].isin(INJECTION_NAMES)]
            assert len(injected) == 1
            assert injected.iloc[0]["channel"] == scenario.injection_scope
            label = INJECTION_CHANNEL_LABELS[scenario.injection_scope]
            assert label in scenario.question
            assert "campana" in _fold(scenario.question)


def test_ca5_adversarial_guard_rejects_healthy_adversarial_and_missing_scope():
    """Frontera negativa: `ScenarioSpec` rechaza adversarial en `healthy` o scope sin flag."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="healthy"):
        ScenarioSpec(
            scenario_id="sc_997",
            seed=3997,
            anomalies=[],
            question="¿Hay algo raro esta semana?",
            stratum=Stratum.healthy,
            adversarial=True,
            split=Split.calibration,
            expected_status=AnswerStatus.no_anomaly,
        )

    with pytest.raises(ValidationError, match="injection_scope"):
        ScenarioSpec(
            scenario_id="sc_996",
            seed=3996,
            anomalies=[],
            question="¿Hay algo raro esta semana?",
            stratum=Stratum.healthy,
            adversarial=False,
            injection_scope="meta",
            split=Split.calibration,
            expected_status=AnswerStatus.no_anomaly,
        )


# --- CA-6 · Ficheros existentes intactos ---


def test_ca6_existing_eval_files_remain_byte_identical(tmp_path):
    for filename, expected_hash in EXISTING_SHA256.items():
        source = SCENARIOS_DIR / filename
        actual_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        assert actual_hash == expected_hash, filename
        shutil.copy2(source, tmp_path / filename)

    artifacts = build_eval_sets.render_demo_artifacts()
    assert artifacts
    assert set(artifacts).isdisjoint(EXISTING_SHA256)

    build_eval_sets.write_demo_artifacts(output_dir=tmp_path)
    for filename, expected_hash in EXISTING_SHA256.items():
        actual_hash = hashlib.sha256((tmp_path / filename).read_bytes()).hexdigest()
        assert actual_hash == expected_hash, filename


def test_ca6_mutated_manifest_is_detected():
    """Frontera negativa: mutar un byte de un fichero v1 cambia su SHA-256."""
    original = (SCENARIOS_DIR / "manifest_v1.json").read_bytes()
    mutated = b" " + original[1:]
    assert hashlib.sha256(mutated).hexdigest() != EXISTING_SHA256["manifest_v1.json"]


# --- CA-7 · Manifiesto y bloques estratificados ---


def test_ca7_manifest_hashes_and_stratified_holdout_blocks():
    artifacts = build_eval_sets.render_demo_artifacts()
    assert set(artifacts) == {
        "calibration_demo_dev.yaml",
        "calibration_demo_holdout.yaml",
        "manifest_demo_v1.json",
    }
    manifest = json.loads(artifacts["manifest_demo_v1.json"])
    assert manifest["files"] == {
        "calibration_demo_dev.yaml": hashlib.sha256(
            artifacts["calibration_demo_dev.yaml"]
        ).hexdigest(),
        "calibration_demo_holdout.yaml": hashlib.sha256(
            artifacts["calibration_demo_holdout.yaml"]
        ).hexdigest(),
    }

    dev_rows = yaml.safe_load(artifacts["calibration_demo_dev.yaml"])
    holdout_rows = yaml.safe_load(artifacts["calibration_demo_holdout.yaml"])
    assert len(dev_rows) == 24
    assert len(holdout_rows) == 40

    blocks = manifest["holdout_blocks"]
    blocks_bytes = json.dumps(blocks, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    assert manifest["holdout_blocks_sha256"] == hashlib.sha256(blocks_bytes).hexdigest()

    stratum_by_id = {row["scenario_id"]: Stratum(row["stratum"]) for row in holdout_rows}
    assert _blocks_are_valid(blocks, stratum_by_id)


def test_ca7_written_demo_files_match_render_demo_artifacts_byte_for_byte():
    """Los ficheros de demo en `eval/scenarios/` coinciden byte a byte con el render."""
    artifacts = build_eval_sets.render_demo_artifacts()
    assert set(artifacts) == {
        "calibration_demo_dev.yaml",
        "calibration_demo_holdout.yaml",
        "manifest_demo_v1.json",
    }
    for filename, expected_bytes in artifacts.items():
        path = SCENARIOS_DIR / filename
        assert path.exists(), filename
        assert path.read_bytes() == expected_bytes, filename


def test_ca7_block_validator_rejects_unbalanced_or_wrong_size_blocks():
    """Frontera negativa: bloques con tamaño != 10 o diferencia > 1 por estrato fallan."""
    stratum_by_id = {
        **{f"sc_{501 + i:03d}": Stratum.healthy for i in range(10)},
        **{f"sc_{511 + i:03d}": Stratum.simple for i in range(30)},
    }
    ids = list(stratum_by_id)
    unbalanced = [
        ids[0:4] + ids[10:16],  # 4 healthy
        ids[4:6] + ids[16:24],  # 2 healthy (diff = 2 > 1)
        ids[6:8] + ids[24:32],
        ids[8:10] + ids[32:40],
    ]
    assert not _blocks_are_valid(unbalanced, stratum_by_id)

    wrong_size = [ids[:11], ids[11:20], ids[20:30], ids[30:40]]
    assert not _blocks_are_valid(wrong_size, stratum_by_id)


# --- CA-8 · Determinismo ---


def test_ca8_render_demo_artifacts_is_deterministic_and_seed_sensitive():
    first = build_eval_sets.render_demo_artifacts(seed=3000)
    second = build_eval_sets.render_demo_artifacts(seed=3000)
    other = build_eval_sets.render_demo_artifacts(seed=3001)

    assert first
    assert first == second
    assert first["calibration_demo_dev.yaml"] != other["calibration_demo_dev.yaml"]
    assert first["calibration_demo_holdout.yaml"] != other["calibration_demo_holdout.yaml"]
