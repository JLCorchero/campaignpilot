"""Pruebas de calibración de pago por OpenRouter hacia Groq (`openrouter_groq`, T6.5c)."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from campaignpilot.detector import load_detector_config
from campaignpilot.evaluation.bench_provider import OpenRouterBenchProvider
from campaignpilot.evaluation.cost import CostLedger
from campaignpilot.evaluation.demo_profile import (
    DEMO_AGENT_CONFIG,
    DEMO_PAID_CAP_USD,
    build_demo_paid_provider,
    make_demo_bench_profile,
)
from campaignpilot.evaluation.metered import MeteredProvider, find_metered
from campaignpilot.evaluation.offline_double import OfflineBenchDouble
from campaignpilot.evaluation.runner import EvalSet, run_bench
from campaignpilot.llm.cache import CachedProvider
from campaignpilot.llm.pacing import PacedProvider
from campaignpilot.scenarios import load_scenarios

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_DEMO = ROOT / "eval" / "scenarios" / "manifest_demo_v1.json"
SCENARIOS_V0 = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"
DEMO_CALIBRATE_PATH = ROOT / "scripts" / "demo_calibrate.py"


def _load_demo_calibrate_module():
    """Carga `scripts/demo_calibrate.py` por ruta para probar su CLI sin alterar `sys.path`."""
    spec = importlib.util.spec_from_file_location("demo_calibrate", DEMO_CALIBRATE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _small_demo_eval_set(set_name: str = "calibration_demo_dev", n: int = 2) -> EvalSet:
    specs = load_scenarios(SCENARIOS_V0)[:n]
    return EvalSet(name=set_name, specs=specs, sha256="sha-demo-paid", subset=None)


def _populate_identity_tree(base: Path) -> None:
    rel_paths = (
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
    for rel in rel_paths:
        target = base / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"# {rel}\n", encoding="utf-8")


class _FakeOpenRouterClient:
    """Cliente OpenAI falso para probar `OpenRouterBenchProvider` sin red."""

    def __init__(
        self,
        *,
        origin: str | None = "groq",
        model: str = "openai/gpt-oss-120b",
        tokens_in: int = 1000,
        tokens_out: int = 1000,
    ) -> None:
        self.double = OfflineBenchDouble()
        self.origin = origin
        self.model = model
        self.tokens_in = tokens_in
        self.tokens_out = tokens_out
        self.requests: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> Any:
        self.requests.append(kwargs)
        from campaignpilot.llm.providers import ChatMessage, ChatRequest

        messages = [
            ChatMessage(role=msg["role"], content=msg.get("content") or "")
            for msg in kwargs["messages"]
        ]
        response = self.double.chat(
            ChatRequest(messages=messages, max_tokens=kwargs.get("max_tokens", 1024))
        )
        tool_calls = [
            SimpleNamespace(
                id=tc.id,
                type="function",
                function=SimpleNamespace(
                    name=tc.name,
                    arguments=json.dumps(tc.arguments, ensure_ascii=False),
                ),
            )
            for tc in response.tool_calls
        ]
        message = SimpleNamespace(content=response.content, tool_calls=tool_calls)
        return SimpleNamespace(
            provider=self.origin,
            model=self.model,
            choices=[SimpleNamespace(message=message)],
            usage=SimpleNamespace(
                prompt_tokens=self.tokens_in,
                completion_tokens=self.tokens_out,
            ),
        )


class _CentCostDouble(OfflineBenchDouble):
    """Doble offline que factura en centavos exactos (1 token_in = 0.01 USD)."""

    name = "bench_openrouter"
    model = "openai/gpt-oss-120b"
    price_in_usd_per_mtok = 10_000.0
    price_out_usd_per_mtok = 0.0

    def __init__(self, cents_per_call: int) -> None:
        super().__init__()
        self._cents = cents_per_call
        self.models_seen: set[str] = set()
        self.origins_seen: set[str] = set()

    def chat(self, request):
        response = super().chat(request)
        response = response.model_copy(
            update={
                "usage": response.usage.model_copy(
                    update={"tokens_in": self._cents, "tokens_out": 0}
                )
            }
        )
        self.models_seen.add(self.model)
        self.origins_seen.add("groq")
        return response


# --- CA-1: Regresión de --provider groq_free ---


def test_ca1_groq_free_regression_identical_behavior_and_meta(tmp_path, monkeypatch):
    """CA-1: `--provider groq_free` conserva carpeta, caché y `run_meta.json` idénticos."""
    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)
    eval_set = _small_demo_eval_set()

    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(demo_calibrate, "build_demo_provider", lambda _env: OfflineBenchDouble())
    monkeypatch.setattr(
        demo_calibrate,
        "load_eval_set",
        lambda _manifest, _set_name, block=None: eval_set,
    )
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "deadbeef")
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)

    demo_calibrate.main(["--provider", "groq_free", "--set", "dev", "--min-interval", "0"])

    out_dir = tmp_path / "data" / "demo_calibration" / "runs" / "dev-con_serie"
    meta_path = out_dir / "run_meta.json"
    assert meta_path.is_file()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["profile"] == "demo_groq"
    assert meta["provider_name"] == "groq"
    assert meta["route"] is None
    assert meta["price_in"] == 0.0
    assert meta["price_out"] == 0.0
    assert (tmp_path / "data" / "cache" / "demo_calibration").is_dir()


# --- CA-2: Proveedor openrouter_groq, perfil, clave y tope ---


def test_ca2_paid_cap_and_profile_configuration():
    """CA-2: `DEMO_PAID_CAP_USD == 4.0` y perfil `demo_openrouter_groq` distinto de `demo_groq`."""
    assert DEMO_PAID_CAP_USD == 4.0
    free_profile = make_demo_bench_profile("demo_groq")
    paid_profile = make_demo_bench_profile("demo_openrouter_groq")

    assert paid_profile.name == "demo_openrouter_groq"
    assert paid_profile.model == "openai/gpt-oss-120b"
    assert paid_profile.provider_name != free_profile.provider_name
    assert paid_profile.route == "groq"
    assert paid_profile.price_in == pytest.approx(0.33)
    assert paid_profile.price_out == pytest.approx(0.71)
    assert paid_profile.zero_cost is False


def test_ca2_build_demo_paid_provider_uses_openrouter_groq_and_rejects_missing_key():
    """CA-2: `OpenRouterBenchProvider` con `route='groq'`, reasoning low y key eval."""
    fake_client = _FakeOpenRouterClient()
    seen_secrets: list[str] = []

    def factory(secret, _base_url):
        seen_secrets.append(secret.get_secret_value())
        return fake_client

    provider = build_demo_paid_provider(
        {"EVAL_OPENROUTER_API_KEY": "sk-or-secret-value"},
        client_factory=factory,
    )
    assert isinstance(provider, OpenRouterBenchProvider)
    assert provider.model == "openai/gpt-oss-120b"
    assert provider.route == "groq"
    assert provider.reasoning == {"effort": "low"}
    assert provider.price_in_usd_per_mtok == pytest.approx(0.33)
    assert provider.price_out_usd_per_mtok == pytest.approx(0.71)
    assert seen_secrets == ["sk-or-secret-value"]

    # Frontera negativa: sin EVAL_OPENROUTER_API_KEY falla en español sin filtrar secreto.
    for env in (
        {},
        {"GROQ_API_KEY": "gsk-secret", "EVAL_ANTHROPIC_API_KEY": "sk-ant-secret"},
    ):
        with pytest.raises(ValueError) as exc_info:
            build_demo_paid_provider(env, client_factory=factory)
        msg = str(exc_info.value)
        assert "EVAL_OPENROUTER_API_KEY" in msg
        assert "gsk-secret" not in msg
        assert "sk-ant-secret" not in msg


# --- CA-3: Frontera del tope (4.0 USD), persistencia y caché sin coste ---


def test_ca3_budget_boundary_persists_ledger_and_cache_hits_free(tmp_path, monkeypatch):
    """CA-3: frontera 3.99/4.00 $, corte sin incompleto, persistencia y caché a coste 0."""
    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)
    eval_set = _small_demo_eval_set(n=3)

    cost_path = tmp_path / "data" / "demo_calibration" / "cost_openrouter.json"
    # Pre-cargamos 3.99 USD acumulados en el ledger compartido.
    seed_ledger = CostLedger(
        cost_path,
        {"bench_openrouter": 4.0},
        4.0,
        stop_ratio=1.0,
    )
    seed_ledger.record("bench_openrouter", 399, 0, 10_000.0, 0.0)
    assert seed_ledger.spent_usd == pytest.approx(3.99)

    double = _CentCostDouble(cents_per_call=1)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(demo_calibrate, "build_demo_paid_provider", lambda _env: double)
    monkeypatch.setattr(
        demo_calibrate,
        "load_eval_set",
        lambda _manifest, _set_name, block=None: eval_set,
    )
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "deadbeef")
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)

    demo_calibrate.main(["--provider", "openrouter_groq", "--set", "dev", "--min-interval", "0"])

    out_dir = tmp_path / "data" / "demo_calibration" / "runs" / "dev-con_serie-orq"
    summary = json.loads((out_dir / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["stopped_reason"] == "presupuesto"
    # El primer escenario no debe quedar escrito si se cortó a mitad, o solo los completos.
    completed_files = list((out_dir / "results" / "A").glob("*.json"))
    assert len(completed_files) == summary["completed"]["A"]
    assert len(completed_files) < 3

    persisted = json.loads(cost_path.read_text(encoding="utf-8"))
    assert persisted["spent_usd"] >= 4.0

    # Segunda invocación: el ledger persiste (>= 4.0), así que corta de inmediato sin sumar coste.
    demo_calibrate.main(["--provider", "openrouter_groq", "--set", "dev", "--min-interval", "0"])
    sessions = [
        json.loads(line)
        for line in (out_dir / "sessions.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(sessions) == 2
    assert sessions[1]["cost_usd_session"] == 0.0
    assert sessions[1]["cost_usd_total"] >= sessions[0]["cost_usd_total"]


def test_ca3_cache_hit_does_not_charge_cost(tmp_path):
    """CA-3: un acierto de caché no consulta `MeteredProvider` ni suma al `CostLedger`."""
    eval_set = _small_demo_eval_set(n=1)
    cost_path = tmp_path / "cost.json"
    cache_dir = tmp_path / "cache"
    ledger = CostLedger(cost_path, {"bench_openrouter": 4.0}, 4.0, stop_ratio=1.0)

    first_double = _CentCostDouble(cents_per_call=2)
    first_stack = CachedProvider(
        PacedProvider(MeteredProvider(first_double, ledger), min_interval_s=0.0),
        cache_dir,
    )
    profile = make_demo_bench_profile("demo_openrouter_groq")
    s1 = run_bench(
        eval_set,
        profile,
        first_stack,
        tmp_path / "run1",
        systems=("A",),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=DEMO_AGENT_CONFIG,
    )
    assert s1.cost_usd > 0.0
    spent_after_first = ledger.spent_usd

    second_double = _CentCostDouble(cents_per_call=2)
    second_stack = CachedProvider(
        PacedProvider(MeteredProvider(second_double, ledger), min_interval_s=0.0),
        cache_dir,
    )
    s2 = run_bench(
        eval_set,
        profile,
        second_stack,
        tmp_path / "run2",
        systems=("A",),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=DEMO_AGENT_CONFIG,
    )
    assert s2.cost_usd == 0.0
    assert s2.billed_calls == 0
    assert find_metered(second_stack).calls == []
    assert ledger.spent_usd == pytest.approx(spent_after_first)


# --- CA-4: Origen distinto de groq -> stopped_reason == "modelo" ---


@pytest.mark.parametrize("bad_origin", ["together", "deepinfra", None])
def test_ca4_non_groq_origin_stops_with_modelo(tmp_path, monkeypatch, bad_origin):
    """CA-4: origen distinto de `groq` detiene con `stopped_reason == 'modelo'`."""
    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)
    eval_set = _small_demo_eval_set(n=1)

    fake_client = _FakeOpenRouterClient(origin=bad_origin)
    provider = OpenRouterBenchProvider(
        client=fake_client,
        model="openai/gpt-oss-120b",
        route="groq",
        reasoning={"effort": "low"},
        price_in_usd_per_mtok=0.33,
        price_out_usd_per_mtok=0.71,
    )

    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(demo_calibrate, "build_demo_paid_provider", lambda _env: provider)
    monkeypatch.setattr(
        demo_calibrate,
        "load_eval_set",
        lambda _manifest, _set_name, block=None: eval_set,
    )
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "deadbeef")
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)

    demo_calibrate.main(["--provider", "openrouter_groq", "--set", "dev", "--min-interval", "0"])

    out_dir = tmp_path / "data" / "demo_calibration" / "runs" / "dev-con_serie-orq"
    summary = json.loads((out_dir / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["stopped_reason"] == "modelo"


# --- CA-5: --canary N ---


def test_ca5_canary_runs_first_n_in_dedicated_dir_and_prints_summary(tmp_path, monkeypatch, capsys):
    """CA-5: `--canary 3` ejecuta `sc_401`-`sc_403` en carpeta propia e imprime resumen."""
    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)
    # Copiamos el manifiesto real de demo para verificar orden exacto de sc_401..sc_403.
    manifest_dir = tmp_path / "eval" / "scenarios"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    demo_files = (
        "manifest_demo_v1.json",
        "calibration_demo_dev.yaml",
        "calibration_demo_holdout.yaml",
    )
    for fname in demo_files:
        src = ROOT / "eval" / "scenarios" / fname
        (manifest_dir / fname).write_bytes(src.read_bytes())

    double = _CentCostDouble(cents_per_call=1)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(demo_calibrate, "build_demo_paid_provider", lambda _env: double)
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "deadbeef")
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)

    demo_calibrate.main(
        [
            "--provider",
            "openrouter_groq",
            "--set",
            "dev",
            "--variant",
            "sin_serie",
            "--canary",
            "3",
            "--min-interval",
            "0",
        ]
    )

    out_dir = tmp_path / "data" / "demo_calibration" / "runs" / "dev-sin_serie-orq-canary"
    assert out_dir.is_dir()
    result_ids = sorted(p.stem for p in (out_dir / "results" / "A").glob("*.json"))
    assert result_ids == ["sc_401", "sc_402", "sc_403"]

    captured = capsys.readouterr().out
    assert "sc_401" in captured
    assert "sc_402" in captured
    assert "sc_403" in captured
    assert "groq" in captured.lower()


@pytest.mark.parametrize(
    "argv",
    [
        ["--provider", "openrouter_groq", "--set", "holdout", "--block", "0", "--canary", "3"],
        ["--provider", "openrouter_groq", "--set", "dev", "--canary", "0"],
        ["--provider", "openrouter_groq", "--set", "dev", "--canary", "-1"],
    ],
)
def test_ca5_canary_rejects_holdout_and_non_positive_n(tmp_path, monkeypatch, capsys, argv):
    """CA-5 (frontera negativa): `--canary` es incompatible con `--set holdout` y `N <= 0`."""
    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(demo_calibrate, "build_demo_paid_provider", lambda _env: _CentCostDouble(1))
    monkeypatch.setattr(
        demo_calibrate,
        "load_eval_set",
        lambda _manifest, set_name, block=None: _small_demo_eval_set(set_name, n=1),
    )
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "deadbeef")
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)

    with pytest.raises(SystemExit) as exc_info:
        demo_calibrate.main(argv)
    assert exc_info.value.code != 0
    err = capsys.readouterr().err.lower()
    assert "canary" in err


# --- CA-6: sessions.jsonl y cachés separadas ---


def test_ca6_sessions_jsonl_fields_and_separate_caches(tmp_path, monkeypatch):
    """CA-6: `sessions.jsonl` con `provider` y costes; cachés separadas."""
    demo_calibrate = _load_demo_calibrate_module()
    _populate_identity_tree(tmp_path)
    eval_set = _small_demo_eval_set(n=1)

    double = _CentCostDouble(cents_per_call=1)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(demo_calibrate, "ROOT", tmp_path)
    monkeypatch.setattr(demo_calibrate, "build_demo_provider", lambda _env: OfflineBenchDouble())
    monkeypatch.setattr(demo_calibrate, "build_demo_paid_provider", lambda _env: double)
    monkeypatch.setattr(
        demo_calibrate,
        "load_eval_set",
        lambda _manifest, _set_name, block=None: eval_set,
    )
    monkeypatch.setattr(demo_calibrate, "_git_head_sha", lambda: "deadbeef")
    monkeypatch.setattr(demo_calibrate, "load_detector_config", load_detector_config)

    demo_calibrate.main(["--provider", "groq_free", "--set", "dev", "--min-interval", "0"])
    demo_calibrate.main(["--provider", "openrouter_groq", "--set", "dev", "--min-interval", "0"])

    free_cache = tmp_path / "data" / "cache" / "demo_calibration"
    paid_cache = tmp_path / "data" / "cache" / "demo_calibration_orq"
    assert free_cache.is_dir()
    assert paid_cache.is_dir()
    assert free_cache != paid_cache

    paid_sessions_path = (
        tmp_path / "data" / "demo_calibration" / "runs" / "dev-con_serie-orq" / "sessions.jsonl"
    )
    assert paid_sessions_path.is_file()
    entry = json.loads(paid_sessions_path.read_text(encoding="utf-8").splitlines()[-1])
    assert entry.get("provider") == "openrouter_groq"
    assert entry.get("cost_usd_session", 0.0) > 0.0
    assert entry.get("cost_usd_total", 0.0) >= entry.get("cost_usd_session", 0.0)
