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
    DEMO_PAID_CAP_USD,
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
    """CA-2: la ruta gratuita (`build_demo_provider`) no toca claves ni proveedores de evaluación,
    y `demo_calibrate.py` no lee claves de evaluación directamente.

    Desde T6.5c, `demo_profile.py` también aloja la ruta de pago puntual
    (`build_demo_paid_provider`, Enmienda 3 de ADR-008) y `demo_calibrate.py` la invoca con
    `--profile demo_openrouter_groq`; por eso solo la función gratuita tiene prohibido llamarla.
    """
    key_tokens = (
        "EVAL_ANTHROPIC_API_KEY",
        "EVAL_OPENROUTER_API_KEY",
        "load_eval_api_key",
        "bench_provider",
    )
    paid_tokens = ("build_profile", "build_demo_paid_provider")
    profile_tree = ast.parse(DEMO_PROFILE_PATH.read_text(encoding="utf-8"))
    free_path = [
        node
        for node in ast.walk(profile_tree)
        if isinstance(node, ast.FunctionDef) and node.name == "build_demo_provider"
    ]
    assert len(free_path) == 1, "demo_profile.py debe definir build_demo_provider una sola vez"
    calibrate_tree = ast.parse(DEMO_CALIBRATE_PATH.read_text(encoding="utf-8"))
    checks = (
        ("build_demo_provider", free_path[0], key_tokens + paid_tokens),
        ("demo_calibrate.py", calibrate_tree, key_tokens),
    )
    for label, tree, forbidden_tokens in checks:
        names = (
            {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
            | {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
            | {
                node.value
                for node in ast.walk(tree)
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
            }
        )
        for token in forbidden_tokens:
            assert token not in names, f"{label} referencia {token}"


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


# --- T6.5: CA-6, CA-7 y CA-8 (ablación «sin serie» y variante CLI) ---


class _RecordingDouble(OfflineBenchDouble):
    """Doble offline que registra cada `ChatRequest` recibido para inspección."""

    def __init__(self) -> None:
        super().__init__()
        self.requests = []

    def chat(self, request):
        self.requests.append(request)
        return super().chat(request)


def _load_demo_calibrate_module():
    """Carga `scripts/demo_calibrate.py` por ruta para probar su CLI sin alterar `sys.path`."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("demo_calibrate", DEMO_CALIBRATE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("extra_args", "expected_subdir"),
    [
        (["--set", "dev"], "dev"),
        (["--set", "dev", "--provider", "openrouter_groq"], "dev-orq"),
        (["--set", "holdout", "--block", "0", "--provider", "openrouter_groq"], "holdout-b0-orq"),
    ],
)
def test_ca8_demo_calibrate_default_out_and_run_meta(
    tmp_path, monkeypatch, extra_args, expected_subdir
):
    """CA-8: fija carpetas por defecto sin variante y no registra `variant` en `run_meta.json`."""
    demo_calibrate = _load_demo_calibrate_module()

    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(
        demo_calibrate,
        "build_demo_provider",
        lambda _env: OfflineBenchDouble(),
    )
    monkeypatch.setattr(
        demo_calibrate,
        "build_demo_paid_provider",
        lambda _env: OfflineBenchDouble(),
    )
    monkeypatch.setattr(
        demo_calibrate,
        "load_eval_set",
        lambda _manifest, set_name, block=None: _small_demo_eval_set(set_name),
    )
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "deadbeef")
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)

    argv = [*extra_args, "--min-interval", "0"]
    demo_calibrate.main(argv)

    meta_path = tmp_path / "data" / "demo_calibration" / "runs" / expected_subdir / "run_meta.json"
    assert meta_path.is_file()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert "variant" not in meta


def test_ca8_demo_calibrate_rejects_removed_variant_flag():
    """CA-4 (T6.5d): `--variant` ya no existe y la CLI lo rechaza."""
    demo_calibrate = _load_demo_calibrate_module()

    with pytest.raises(SystemExit) as exc_info:
        demo_calibrate.main(["--set", "dev", "--variant", "sin_serie"])
    assert exc_info.value.code != 0


# --- CA-6, CA-7, CA-8 (T6.5b): huella de identidad, sessions.jsonl y --half ---

_IDENTITY_REL_PATHS = (
    "src/campaignpilot/agent/catalog.py",
    "src/campaignpilot/agent/loop.py",
    "src/campaignpilot/agent/prompts.py",
    "src/campaignpilot/agent/tools.py",
    "src/campaignpilot/agent/verifier.py",
    "src/campaignpilot/agent/evidence.py",
    "src/campaignpilot/agent/render.py",
    "src/campaignpilot/llm/providers.py",
    "src/campaignpilot/llm/pacing.py",
    "src/campaignpilot/llm/cache.py",
    "src/campaignpilot/evaluation/demo_profile.py",
)


def _populate_identity_tree(base: Path) -> None:
    for rel in _IDENTITY_REL_PATHS:
        target = base / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"# {rel}\n", encoding="utf-8")
    for unrelated in ("web/src/App.tsx", "docs/README.md"):
        target = base / unrelated
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("inicial\n", encoding="utf-8")


def test_ca6_agent_fingerprint_ignores_docs_web_and_detects_prompts_change(tmp_path):
    """CA-6: la huella `agent-<sha256>` ignora `web/` y `docs/`, pero cambia con `prompts.py`."""
    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)

    fp_initial = demo_calibrate.compute_agent_fingerprint(root=tmp_path)
    assert re.fullmatch(r"agent-[0-9a-f]{64}", fp_initial)

    (tmp_path / "web" / "src" / "App.tsx").write_text("cambio ui\n", encoding="utf-8")
    (tmp_path / "docs" / "README.md").write_text("cambio docs\n", encoding="utf-8")
    assert demo_calibrate.compute_agent_fingerprint(root=tmp_path) == fp_initial

    (tmp_path / "src" / "campaignpilot" / "agent" / "prompts.py").write_text(
        "cambio prompt\n", encoding="utf-8"
    )
    fp_changed = demo_calibrate.compute_agent_fingerprint(root=tmp_path)
    assert fp_changed != fp_initial
    assert re.fullmatch(r"agent-[0-9a-f]{64}", fp_changed)


def test_ca6_resume_succeeds_across_git_commits_with_same_agent_fingerprint(tmp_path, monkeypatch):
    """CA-6: reanudar con la misma huella no lanza `RunMismatchError` aunque cambie `git_head`."""
    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)
    specs = load_scenarios(SCENARIOS_V0)[:2]

    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(demo_calibrate, "build_demo_provider", lambda _env: OfflineBenchDouble())
    monkeypatch.setattr(
        demo_calibrate,
        "load_eval_set",
        lambda _manifest, set_name, block=None: EvalSet(
            name=set_name, specs=specs, sha256="sha-ca6", subset=None
        ),
    )
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)

    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "commit-dia-1")
    demo_calibrate.main(["--set", "dev", "--min-interval", "0"])

    # Simula un commit de docs/UI al día siguiente con la misma huella de agente.
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "commit-dia-2")
    demo_calibrate.main(["--set", "dev", "--min-interval", "0"])

    meta_path = tmp_path / "data" / "demo_calibration" / "runs" / "dev" / "run_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["git_sha"].startswith("agent-")
    assert meta["git_sha"] == demo_calibrate.compute_agent_fingerprint(root=tmp_path)


def test_ca7_sessions_jsonl_logs_cold_vs_warm_cache_and_models_seen(tmp_path, monkeypatch):
    """CA-7: `sessions.jsonl` registra cada ejecución y separa `http_calls` de `cache_hits`."""
    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)
    specs = load_scenarios(SCENARIOS_V0)[:2]

    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(demo_calibrate, "build_demo_provider", lambda _env: OfflineBenchDouble())
    monkeypatch.setattr(
        demo_calibrate,
        "load_eval_set",
        lambda _manifest, set_name, block=None: EvalSet(
            name=set_name, specs=specs, sha256="sha-ca7-sess", subset=None
        ),
    )
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "deadbeef")
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)

    # 1.ª invocación: caché fría -> http_calls > 0, cache_hits == 0.
    demo_calibrate.main(["--set", "dev", "--min-interval", "0"])
    # 2.ª invocación (borrando resultados para re-ejecutar el agente contra la misma caché):
    results_dir = tmp_path / "data" / "demo_calibration" / "runs" / "dev" / "results"
    shutil.rmtree(results_dir)
    demo_calibrate.main(["--set", "dev", "--min-interval", "0"])

    sessions_path = tmp_path / "data" / "demo_calibration" / "runs" / "dev" / "sessions.jsonl"
    assert sessions_path.is_file()
    lines = [
        json.loads(line)
        for line in sessions_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) == 2

    expected_keys = {
        "started_at_utc",
        "finished_at_utc",
        "git_head",
        "agent_fingerprint",
        "set",
        "block",
        "half",
        "stopped_reason",
        "completed",
        "http_calls",
        "cache_hits",
        "models_seen",
    }
    for entry in lines:
        assert expected_keys.issubset(entry.keys())
        assert "variant" not in entry
        assert entry["git_head"] == "deadbeef"
        assert entry["set"] == "dev"
        assert entry["block"] is None
        assert entry["half"] is None

    cold, warm = lines
    assert cold["http_calls"] > 0
    assert cold["cache_hits"] == 0
    assert warm["http_calls"] == 0
    assert warm["cache_hits"] == cold["http_calls"]


@pytest.mark.parametrize(
    "argv",
    [
        ["--set", "holdout", "--half", "0"],
        ["--set", "dev", "--half", "0"],
        ["--set", "dev", "--half", "1"],
        ["--set", "holdout", "--block", "0", "--half", "2"],
    ],
)
def test_ca8_demo_calibrate_rejects_invalid_half_combinations(tmp_path, monkeypatch, capsys, argv):
    """CA-8 (frontera negativa): `--half` sin `--block` o con `--set dev` falla."""
    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(demo_calibrate, "build_demo_provider", lambda _env: OfflineBenchDouble())
    monkeypatch.setattr(
        demo_calibrate,
        "load_eval_set",
        lambda _manifest, set_name, block=None: _small_demo_eval_set(set_name),
    )
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "deadbeef")
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)
    with pytest.raises(SystemExit) as exc_info:
        demo_calibrate.main(argv)
    assert exc_info.value.code != 0
    error_line = capsys.readouterr().err.strip().splitlines()[-1].lower()
    assert "half" in error_line or "block" in error_line or "bloque" in error_line


def test_ca8_half_splits_block_disjointly_into_same_out_dir_without_half_in_meta(
    tmp_path, monkeypatch
):
    """CA-8: `--half 0` y `--half 1` particionan el bloque en [0:5] y [5:10] en la misma carpeta."""
    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)
    full_block = load_eval_set(MANIFEST_DEMO, "calibration_demo_holdout", block=0)
    assert len(full_block.specs) == 10

    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(demo_calibrate, "build_demo_provider", lambda _env: OfflineBenchDouble())
    monkeypatch.setattr(
        demo_calibrate,
        "load_eval_set",
        lambda _manifest, _set_name, block=None: full_block,
    )
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "deadbeef")
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)

    demo_calibrate.main(
        [
            "--set",
            "holdout",
            "--block",
            "0",
            "--half",
            "0",
            "--min-interval",
            "0",
        ]
    )
    out_dir = tmp_path / "data" / "demo_calibration" / "runs" / "holdout-b0"
    half0_ids = {path.stem for path in (out_dir / "results" / "A").glob("*.json")}
    assert half0_ids == {spec.scenario_id for spec in full_block.specs[:5]}

    demo_calibrate.main(
        [
            "--set",
            "holdout",
            "--block",
            "0",
            "--half",
            "1",
            "--min-interval",
            "0",
        ]
    )
    all_ids = {path.stem for path in (out_dir / "results" / "A").glob("*.json")}
    half1_ids = all_ids - half0_ids
    assert half1_ids == {spec.scenario_id for spec in full_block.specs[5:10]}
    assert half0_ids.isdisjoint(half1_ids)
    assert all_ids == {spec.scenario_id for spec in full_block.specs}

    meta = json.loads((out_dir / "run_meta.json").read_text(encoding="utf-8"))
    assert "half" not in meta


def test_ca8_demo_calibrate_exits_zero_with_spanish_message_on_daily_quota(
    tmp_path, monkeypatch, capsys
):
    """CA-8: parada por `cuota_diaria` devuelve código 0 y mensaje en español."""
    from campaignpilot.llm.pacing import PacedProvider
    from campaignpilot.llm.providers import ProviderError

    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)
    specs = load_scenarios(SCENARIOS_V0)[:1]

    class _QuotaProvider:
        name = "groq"
        model = "openai/gpt-oss-120b"

        def __init__(self) -> None:
            self.models_seen: set[str] = set()

        def chat(self, _req):
            raise ProviderError("groq", "cuota_diaria", 429, retry_after_s=864.0)

    monkeypatch.setattr(
        demo_calibrate,
        "PacedProvider",
        lambda inner, **kw: PacedProvider(inner, sleep=lambda _s: None, **kw),
    )
    monkeypatch.setattr(
        demo_calibrate,
        "run_bench",
        lambda *a, **kw: run_bench(*a, sleep=lambda _s: None, **kw),
    )
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(demo_calibrate, "build_demo_provider", lambda _env: _QuotaProvider())
    monkeypatch.setattr(
        demo_calibrate,
        "load_eval_set",
        lambda _manifest, set_name, block=None: EvalSet(
            name=set_name, specs=specs, sha256="sha-ca8-quota", subset=None
        ),
    )
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "deadbeef")
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)

    demo_calibrate.main(["--set", "dev", "--min-interval", "0"])

    captured = capsys.readouterr()
    assert "Cupo diario de Groq agotado: reanuda cuando se recargue" in captured.out
    assert "864" in captured.out
    assert "el progreso está en la caché" in captured.out


def test_spec_contract_paid_demo_profile_is_the_only_paid_branch():
    """P2-4 (auditoría de la Fase 6): SPEC documenta el único perfil de pago de la demo."""
    spec_text = SPEC_PATH.read_text(encoding="utf-8")
    lines = [
        line
        for line in spec_text.splitlines()
        if line.strip().startswith("- **Perfil de pago puntual de la demo (cerrado):**")
    ]
    assert len(lines) == 1
    assert "`demo_openrouter_groq`" in lines[0]
    assert "4 $" in lines[0] and DEMO_PAID_CAP_USD == 4.0
    paid = make_demo_bench_profile("demo_openrouter_groq")
    assert paid.zero_cost is False and paid.route == "groq"
    assert "demo_openrouter_groq" not in DEMO_PROFILES
    for name in DEMO_PROFILES:
        assert make_demo_bench_profile(name).zero_cost is True


def test_ruta_gratuita_de_demo_calibrate_con_solo_claves_eval_falla_sin_tocar_proveedores_de_pago(
    monkeypatch, capsys
):
    """Seguridad P1-3: con `EVAL_*_API_KEY` y sin `GROQ_API_KEY`, `groq_free` sale sin
    construir ningún proveedor de evaluación (complementa la guardia AST con comportamiento)."""
    import importlib.util

    from campaignpilot.evaluation import bench_provider

    spec = importlib.util.spec_from_file_location("demo_calibrate_beh", DEMO_CALIBRATE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    built: list[str] = []

    def _spy(label):
        def _init(self, *args, **kwargs):
            built.append(label)
            raise AssertionError(f"la ruta gratuita no debe construir {label}")

        return _init

    monkeypatch.setattr(bench_provider.OpenRouterBenchProvider, "__init__", _spy("OpenRouter"))
    monkeypatch.setattr(bench_provider.AnthropicBenchProvider, "__init__", _spy("Anthropic"))
    monkeypatch.setattr(
        module, "build_demo_paid_provider", lambda *_a, **_k: built.append("paid_provider")
    )
    monkeypatch.setenv("EVAL_OPENROUTER_API_KEY", "sk-or-eval")
    monkeypatch.setenv("EVAL_ANTHROPIC_API_KEY", "sk-ant-eval")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(SystemExit) as exc_info:
        module.main(["--set", "dev", "--provider", "groq_free"])

    assert exc_info.value.code == 2
    assert "GROQ_API_KEY" in capsys.readouterr().err
    assert built == []
