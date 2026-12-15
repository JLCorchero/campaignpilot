"""Pruebas del perfil `demo_groq`, `load_eval_set` demo y `demo_calibrate.py` (T6.2, rojo)."""

import ast
import json
import re
import shutil
from pathlib import Path

import pytest

from campaignpilot.agent.loop import AgentConfig
from campaignpilot.detector import load_detector_config
from campaignpilot.evaluation.canary import _PROFILE_SETTINGS
from campaignpilot.evaluation.demo_profile import (
    DEMO_AGENT_CONFIG,
    DEMO_PROFILES,
    build_demo_provider,
    make_demo_bench_profile,
    validate_demo_run,
)
from campaignpilot.evaluation.offline_double import OfflineBenchDouble
from campaignpilot.evaluation.runner import (
    BenchProfile,
    EvalSet,
    EvalSetError,
    RunMismatchError,
    load_eval_set,
    run_bench,
)
from campaignpilot.llm.cache import CachedProvider
from campaignpilot.scenarios import load_scenarios

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_DEMO = ROOT / "eval" / "scenarios" / "manifest_demo_v1.json"
SCENARIOS_V0 = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"
SPEC_PATH = ROOT / "SPEC.md"
DEMO_PROFILE_PATH = ROOT / "src" / "campaignpilot" / "evaluation" / "demo_profile.py"
DEMO_CALIBRATE_PATH = ROOT / "scripts" / "demo_calibrate.py"


def _small_demo_eval_set(set_name: str = "calibration_demo_dev") -> EvalSet:
    specs = load_scenarios(SCENARIOS_V0)[:2]
    return EvalSet(name=set_name, specs=specs, sha256="sha-demo-prueba", subset=None)


# --- CA-1: Sets, sistemas, bloques y coste cero sin MeteredProvider ---


def test_ca1_demo_agent_config_matches_demo_budget():
    """CA-1: `DEMO_AGENT_CONFIG` usa `max_tokens=4096` y `time_budget_s=900.0`."""
    defaults = AgentConfig()
    assert DEMO_AGENT_CONFIG.max_tokens == 4096
    assert DEMO_AGENT_CONFIG.time_budget_s == 900.0
    assert DEMO_AGENT_CONFIG.max_steps == defaults.max_steps
    assert DEMO_AGENT_CONFIG.max_tool_calls == defaults.max_tool_calls


@pytest.mark.parametrize(
    ("set_name", "systems", "block"),
    [
        ("calibration_demo_dev", ("A",), None),
        ("calibration_demo_holdout", ("A",), 0),
        ("calibration_demo_holdout", ("A",), 3),
    ],
)
def test_ca1_validate_demo_run_accepts_valid_inputs(set_name, systems, block):
    """CA-1: acepta `calibration_demo_dev` y `calibration_demo_holdout` (bloque 0..3) con A."""
    validate_demo_run(set_name, systems, block=block)


@pytest.mark.parametrize(
    ("set_name", "systems", "block"),
    [
        ("test", ("A",), None),
        ("calibration", ("A",), None),
        ("unknown", ("A",), None),
        ("calibration_demo_dev", ("B",), None),
        ("calibration_demo_dev", ("C",), None),
        ("calibration_demo_dev", ("A", "B"), None),
        ("calibration_demo_dev", (), None),
        ("calibration_demo_dev", ("A",), 0),
        ("calibration_demo_holdout", ("A",), None),
        ("calibration_demo_holdout", ("A",), -1),
        ("calibration_demo_holdout", ("A",), 4),
        ("calibration_demo_holdout", ("A",), True),
    ],
)
def test_ca1_validate_demo_run_rejects_invalid_sets_systems_and_blocks(set_name, systems, block):
    """CA-1 (frontera negativa): rechaza sets, sistemas B/C y bloques fuera de 0..3."""
    with pytest.raises(ValueError):
        validate_demo_run(set_name, systems, block=block)


def test_ca1_run_bench_allows_no_metered_only_for_zero_cost_profile(tmp_path):
    """CA-1: `run_bench` admite omitir `MeteredProvider` solo si `profile.zero_cost=True`."""
    eval_set = _small_demo_eval_set()
    double = OfflineBenchDouble()
    provider = CachedProvider(double, tmp_path / "cache")
    demo_profile = make_demo_bench_profile("demo_groq")

    summary = run_bench(
        eval_set,
        demo_profile,
        provider,
        tmp_path / "run_ok",
        systems=("A",),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=DEMO_AGENT_CONFIG,
    )
    assert summary.completed == {"A": 2}
    assert summary.cost_usd == 0.0
    assert summary.billed_calls == 0

    # Frontera negativa: un perfil de pago (zero_cost=False) sin MeteredProvider debe fallar.
    paid_profile = BenchProfile(
        name="haiku",
        model="offline-model",
        provider_name="offline_double",
        route=None,
        price_in=1.0,
        price_out=2.0,
        zero_cost=False,
    )
    with pytest.raises(ValueError, match="MeteredProvider"):
        run_bench(
            eval_set,
            paid_profile,
            provider,
            tmp_path / "run_fail",
            systems=("A",),
            git_sha="deadbeef",
            detector_config=load_detector_config(),
            agent_config=DEMO_AGENT_CONFIG,
        )


# --- CA-2: Aislamiento de claves (AST y entorno solo con EVAL_*_API_KEY) ---


def test_ca2_ast_no_eval_keys_or_bench_provider():
    """CA-2: `demo_profile.py` y `demo_calibrate.py` no referencian claves ni proveedores eval."""
    forbidden_tokens = (
        "EVAL_ANTHROPIC_API_KEY",
        "EVAL_OPENROUTER_API_KEY",
        "load_eval_api_key",
        "bench_provider",
    )
    for path in (DEMO_PROFILE_PATH, DEMO_CALIBRATE_PATH):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        for token in forbidden_tokens:
            assert token not in names, f"{path.name} referencia {token}"
            assert token not in source, f"{path.name} contiene {token}"


def test_ca2_rejects_env_with_only_eval_api_keys():
    """CA-2 (frontera negativa): entorno solo con `EVAL_*_API_KEY` falla pidiendo `GROQ_API_KEY`."""
    eval_only_env = {
        "EVAL_ANTHROPIC_API_KEY": "sk-ant-eval",
        "EVAL_OPENROUTER_API_KEY": "sk-or-eval",
    }
    with pytest.raises(ValueError) as exc_info:
        build_demo_provider(eval_only_env)
    assert "GROQ_API_KEY" in str(exc_info.value)


# --- CA-3: Reanudación sin repetir llamadas ---


def test_ca3_resume_does_not_repeat_calls(tmp_path):
    """CA-3: relanzar `run_bench` sobre el mismo directorio no repite llamadas al doble."""
    eval_set = _small_demo_eval_set()
    out_dir = tmp_path / "run_resume"
    profile = make_demo_bench_profile("demo_groq")

    first_double = OfflineBenchDouble()
    first_provider = CachedProvider(first_double, tmp_path / "cache")
    first_summary = run_bench(
        eval_set,
        profile,
        first_provider,
        out_dir,
        systems=("A",),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=DEMO_AGENT_CONFIG,
    )
    assert first_summary.completed == {"A": 2}
    assert first_double.calls > 0

    second_double = OfflineBenchDouble()
    second_provider = CachedProvider(second_double, tmp_path / "cache")
    second_summary = run_bench(
        eval_set,
        profile,
        second_provider,
        out_dir,
        systems=("A",),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=DEMO_AGENT_CONFIG,
    )
    assert second_summary.completed == {"A": 2}
    assert second_double.calls == 0

    # Frontera negativa: cambiar un campo de metadatos al reanudar lanza RunMismatchError.
    altered = BenchProfile(
        name=profile.name,
        model="otro-modelo",
        provider_name=profile.provider_name,
        route=profile.route,
        price_in=0.0,
        price_out=0.0,
        zero_cost=True,
    )
    with pytest.raises(RunMismatchError):
        run_bench(
            eval_set,
            altered,
            second_provider,
            out_dir,
            systems=("A",),
            git_sha="deadbeef",
            detector_config=load_detector_config(),
            agent_config=DEMO_AGENT_CONFIG,
        )


# --- CA-6: `load_eval_set` con `manifest_demo_v1.json` y bloque de `holdout` ---


def test_ca6_load_eval_set_dev_and_holdout_blocks():
    """CA-6: `load_eval_set` carga `dev` (24) y cada bloque `0..3` de `holdout` (10 ids exactos)."""
    manifest = json.loads(MANIFEST_DEMO.read_text(encoding="utf-8"))
    dev_set = load_eval_set(MANIFEST_DEMO, "calibration_demo_dev")
    assert len(dev_set.specs) == 24
    expected_dev_ids = manifest["sets"]["calibration_demo_dev"]["ids"]
    assert [spec.scenario_id for spec in dev_set.specs] == expected_dev_ids

    seen_blocks: list[list[str]] = []
    for block_idx in range(4):
        block_set = load_eval_set(MANIFEST_DEMO, "calibration_demo_holdout", block=block_idx)
        ids = [spec.scenario_id for spec in block_set.specs]
        assert ids == manifest["holdout_blocks"][block_idx]
        assert len(ids) == 10
        seen_blocks.append(ids)

    # Los 4 bloques son disjuntos y cubren los 40 ids.
    assert len({sid for block in seen_blocks for sid in block}) == 40


@pytest.mark.parametrize("bad_block", [None, -1, 4, True])
def test_ca6_load_eval_set_rejects_invalid_holdout_block(bad_block):
    """CA-6 (frontera negativa): `holdout` sin bloque o fuera de 0..3 falla."""
    with pytest.raises((ValueError, EvalSetError)):
        load_eval_set(MANIFEST_DEMO, "calibration_demo_holdout", block=bad_block)


def test_ca6_load_eval_set_rejects_corrupted_hash(tmp_path):
    """CA-6 (frontera negativa): un byte mutado en el YAML de demo dispara `EvalSetError`."""
    demo_files = (
        "manifest_demo_v1.json",
        "calibration_demo_dev.yaml",
        "calibration_demo_holdout.yaml",
    )
    for name in demo_files:
        shutil.copy2(MANIFEST_DEMO.parent / name, tmp_path / name)
    dev_yaml = tmp_path / "calibration_demo_dev.yaml"
    dev_yaml.write_text(dev_yaml.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    with pytest.raises(EvalSetError):
        load_eval_set(tmp_path / "manifest_demo_v1.json", "calibration_demo_dev")


# --- CA-7: Contrato de SPEC separado de `_PROFILE_SETTINGS` ---


def test_ca7_spec_contract_demo_profile_matches_registry_and_stays_separate():
    """CA-7: la línea `Perfil de calibración de la demo` de SPEC coincide con `DEMO_PROFILES`."""
    spec_text = SPEC_PATH.read_text(encoding="utf-8")
    lines = [
        line
        for line in spec_text.splitlines()
        if line.strip().startswith("- **Perfil de calibración de la demo:**")
    ]
    assert len(lines) == 1
    before_paren = lines[0].split(" (", 1)[0]
    spec_profiles = set(re.findall(r"`([^`]+)`", before_paren))
    assert spec_profiles == set(DEMO_PROFILES)
    assert set(DEMO_PROFILES).isdisjoint(set(_PROFILE_SETTINGS))
