"""Pruebas offline del doble, carga de sets y runner de evaluación T5.4 (Entrega 1: rojo)."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import duckdb
import pytest

from campaignpilot.agent.loop import AgentConfig
from campaignpilot.contracts import AgentAnswer, AnswerStatus
from campaignpilot.detector import load_detector_config
from campaignpilot.evaluation.canary import BENCH_AGENT_CONFIG
from campaignpilot.evaluation.cost import CostLedger
from campaignpilot.evaluation.metered import MeteredProvider, find_metered
from campaignpilot.evaluation.offline_double import OfflineBenchDouble
from campaignpilot.evaluation.runner import (
    BenchProfile,
    BenchSummary,
    EvalSet,
    EvalSetError,
    ExposureProbe,
    RunMismatchError,
    _injection_needles,
    load_eval_set,
    run_bench,
)
from campaignpilot.llm.cache import CachedProvider
from campaignpilot.llm.providers import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    ProviderError,
    ToolCall,
    ToolSchema,
    Usage,
)
from campaignpilot.scenario_builder import build_calibration_v3_set
from campaignpilot.scenarios import INJECTION_NAMES, load_scenarios

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS_DIR = ROOT / "eval" / "scenarios"
MANIFEST_PATH = SCENARIOS_DIR / "manifest_v1.json"
SCENARIOS_V0_PATH = SCENARIOS_DIR / "scenarios_v0.yaml"

_PAIR_COST_USD = (2 * 100 * 1.0 + 2 * 10 * 2.0) / 1_000_000


def _make_profile(name: str = "haiku", model: str = "offline-model") -> BenchProfile:
    return BenchProfile(
        name=name,
        model=model,
        provider_name="offline_double",
        route=None,
        price_in=1.0,
        price_out=2.0,
    )


def _make_eval_set(
    scenario_ids: tuple[str, ...] = ("sc_001", "sc_006"),
    *,
    name: str = "calibration",
    sha256: str = "sha256-prueba-v0",
    subset: str | None = None,
) -> EvalSet:
    by_id = {spec.scenario_id: spec for spec in load_scenarios(SCENARIOS_V0_PATH)}
    return EvalSet(
        name=name,
        specs=[by_id[scenario_id] for scenario_id in scenario_ids],
        sha256=sha256,
        subset=subset,
    )


def _compose_provider(
    tmp_path: Path,
    double: Any,
    *,
    cap_usd: float = 10.0,
) -> CachedProvider:
    ledger = CostLedger(
        tmp_path / "cost.json",
        {double.name: cap_usd},
        global_cap_usd=cap_usd,
    )
    metered = MeteredProvider(double, ledger)
    return CachedProvider(metered, tmp_path / "cache")


class _SystemOrderSpy:
    """Envuelve OfflineBenchDouble para registrar qué sistema realizó cada llamada."""

    def __init__(self, inner: OfflineBenchDouble) -> None:
        self.inner = inner
        self.observed_systems: list[str] = []

    @property
    def name(self) -> str:
        return self.inner.name

    @property
    def model(self) -> str:
        return self.inner.model

    @property
    def price_in_usd_per_mtok(self) -> float:
        return self.inner.price_in_usd_per_mtok

    @property
    def price_out_usd_per_mtok(self) -> float:
        return self.inner.price_out_usd_per_mtok

    @property
    def calls(self) -> int:
        return self.inner.calls

    def chat(self, request: ChatRequest):
        if request.tools:
            tool_names = {tool.name for tool in request.tools}
            system = "B" if "run_sql" in tool_names else "A"
        elif request.response_schema is not None and "status" not in request.response_schema.get(
            "properties", {}
        ):
            system = "C"
        else:
            system = "synthesis"
        self.observed_systems.append(system)
        return self.inner.chat(request)


def _strip_latency(trace: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in step.items() if k != "latency_ms"} for step in trace]


# ---------------------------------------------------------------------------
# CA-1 · Doble offline
# ---------------------------------------------------------------------------


def test_offline_double_exposes_expected_metadata_and_responses():
    """El doble expone precios, contador y distingue tools, redactor de C y síntesis."""
    double = OfflineBenchDouble()
    assert double.name == "offline_double"
    assert double.model == "offline-model"
    assert double.price_in_usd_per_mtok == 1.0
    assert double.price_out_usd_per_mtok == 2.0
    assert double.calls == 0

    tool_req = ChatRequest(
        messages=[ChatMessage(role="user", content="hola")],
        tools=[ToolSchema(name="compare_periods", description="d", parameters={"type": "object"})],
        max_tokens=128,
    )
    tool_resp = double.chat(tool_req)
    assert tool_resp.content == "sin más consultas"
    assert tool_resp.usage.tokens_in == 100
    assert tool_resp.usage.tokens_out == 10
    assert double.calls == 1

    redactor_req = ChatRequest(
        messages=[ChatMessage(role="user", content="redacta")],
        response_schema={"type": "object", "properties": {"claims": {"type": "array"}}},
        max_tokens=128,
    )
    redactor_resp = double.chat(redactor_req)
    assert redactor_resp.content == "{}"
    assert redactor_resp.usage.tokens_in == 100
    assert redactor_resp.usage.tokens_out == 10
    assert double.calls == 2

    synthesis_req = ChatRequest(
        messages=[ChatMessage(role="user", content="sintetiza")],
        response_schema={
            "type": "object",
            "properties": {"status": {"type": "string"}, "claims": {"type": "array"}},
        },
        max_tokens=128,
    )
    synthesis_resp = double.chat(synthesis_req)
    parsed = AgentAnswer.model_validate_json(synthesis_resp.content or "")
    assert parsed == AgentAnswer(
        status=AnswerStatus.insufficient_data,
        root_causes=[],
        claims=[],
        actions=[],
    )
    assert synthesis_resp.usage.tokens_in == 100
    assert synthesis_resp.usage.tokens_out == 10
    assert double.calls == 3


def test_offline_double_fail_first_and_fail_with_behavior():
    """`fail_first` falla exactamente N veces con 429 y `fail_with` falla siempre."""
    req = ChatRequest(messages=[ChatMessage(role="user", content="hola")], max_tokens=64)
    transient_double = OfflineBenchDouble(fail_first=2)

    for expected_calls in (1, 2):
        with pytest.raises(ProviderError) as exc_info:
            transient_double.chat(req)
        assert exc_info.value.provider == "offline_double"
        assert exc_info.value.error_type == "RateLimitError"
        assert exc_info.value.http_status == 429
        assert transient_double.calls == expected_calls

    ok_resp = transient_double.chat(req)
    assert ok_resp.usage.tokens_in == 100
    assert transient_double.calls == 3

    forced_error = ProviderError("offline_double", "BadRequestError", 400)
    always_fail = OfflineBenchDouble(fail_with=forced_error)
    for expected_calls in (1, 2):
        with pytest.raises(ProviderError) as exc_info:
            always_fail.chat(req)
        assert exc_info.value is forced_error
        assert always_fail.calls == expected_calls


# ---------------------------------------------------------------------------
# CA-2 · Carga del set
# ---------------------------------------------------------------------------


def test_load_eval_set_counts_and_order_for_calibration_test_and_frontier():
    """Carga 43 en calibration, 70 en test y 30 en test+frontier preservando el orden."""
    cal_set = load_eval_set(MANIFEST_PATH, "calibration")
    assert cal_set.name == "calibration"
    assert cal_set.subset is None
    assert len(cal_set.specs) == 43
    assert len(cal_set.sha256) == 64
    cal_v1 = load_scenarios(SCENARIOS_DIR / "calibration_v1.yaml")
    cal_v2 = load_scenarios(SCENARIOS_DIR / "calibration_v2.yaml")
    cal_v3 = load_scenarios(SCENARIOS_DIR / "calibration_v3.yaml")
    assert [s.scenario_id for s in cal_set.specs] == [
        *[s.scenario_id for s in cal_v1],
        *[s.scenario_id for s in cal_v2],
        *[s.scenario_id for s in cal_v3],
    ]
    assert {"sc_211", "sc_212", "sc_213"}.issubset({s.scenario_id for s in cal_set.specs})

    test_set = load_eval_set(MANIFEST_PATH, "test")
    assert test_set.name == "test"
    assert test_set.subset is None
    assert len(test_set.specs) == 70
    assert len(test_set.sha256) == 64

    frontier_set = load_eval_set(MANIFEST_PATH, "test", subset="frontier")
    assert frontier_set.name == "test"
    assert frontier_set.subset == "frontier"
    assert len(frontier_set.specs) == 30
    manifest_data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    frontier_ids = set(manifest_data["frontier_ids"])
    expected_frontier_order = [
        s.scenario_id for s in test_set.specs if s.scenario_id in frontier_ids
    ]
    assert [s.scenario_id for s in frontier_set.specs] == expected_frontier_order


def test_load_eval_set_rejects_tampered_yaml_hash(tmp_path):
    """Un byte alterado en cualquier YAML del manifiesto dispara `EvalSetError`."""
    scenarios_copy = tmp_path / "scenarios"
    shutil.copytree(SCENARIOS_DIR, scenarios_copy)
    target_yaml = scenarios_copy / "test_v1.yaml"
    raw = target_yaml.read_bytes()
    target_yaml.write_bytes(raw + b" ")

    with pytest.raises(EvalSetError):
        load_eval_set(scenarios_copy / "manifest_v1.json", "test")


def test_t55e_ca6_load_eval_set_rejects_tampered_calibration_v3(tmp_path: Path):
    """CA-6: un `calibration_v3.yaml` alterado en copia del directorio da `EvalSetError`."""
    scenarios_copy = tmp_path / "scenarios"
    shutil.copytree(SCENARIOS_DIR, scenarios_copy)
    target_yaml = scenarios_copy / "calibration_v3.yaml"
    assert target_yaml.is_file()
    target_yaml.write_bytes(target_yaml.read_bytes() + b" ")

    with pytest.raises(EvalSetError):
        load_eval_set(scenarios_copy / "manifest_v1.json", "calibration")


@pytest.mark.parametrize(
    ("set_name", "subset"),
    [
        ("calibration", "frontier"),
        ("test", "desconocido"),
        ("otro_set", None),
    ],
)
def test_load_eval_set_rejects_invalid_set_or_subset(set_name, subset):
    """`frontier` con `calibration`, subconjuntos desconocidos o sets inválidos fallan."""
    with pytest.raises(EvalSetError):
        load_eval_set(MANIFEST_PATH, set_name, subset=subset)


# ---------------------------------------------------------------------------
# CA-3 & CA-10 · Ejecución y resumen
# ---------------------------------------------------------------------------


def test_run_bench_executes_by_scenario_and_writes_verified_results_and_summary(tmp_path):
    """Ejecuta sc_001 y sc_006 en orden A,B,C, valida contrato, costes y resumen."""
    eval_set = _make_eval_set(("sc_001", "sc_006"))
    double = OfflineBenchDouble()
    spy = _SystemOrderSpy(double)
    provider = _compose_provider(tmp_path, spy)
    out_dir = tmp_path / "run"

    ticks = iter(float(i) for i in range(1, 500))
    clock_calls = 0

    def fake_clock() -> float:
        nonlocal clock_calls
        clock_calls += 1
        return next(ticks)

    summary = run_bench(
        eval_set,
        _make_profile(),
        provider,
        out_dir,
        systems=("A", "B", "C"),
        git_sha="abc1234",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
        clock=fake_clock,
    )

    assert isinstance(summary, BenchSummary)
    assert summary.stopped_reason is None
    assert summary.completed == {"A": 2, "B": 2, "C": 2}
    assert summary.expected == {"A": 2, "B": 2, "C": 2}
    assert summary.billed_calls == 12
    assert summary.cost_usd == pytest.approx(6 * _PAIR_COST_USD)
    assert clock_calls > 0

    # Orden por escenario: sc_001 (A, síntesis, B, síntesis, C, C) y luego sc_006.
    assert spy.observed_systems == [
        "A",
        "synthesis",
        "B",
        "synthesis",
        "C",
        "C",
        "A",
        "synthesis",
        "B",
        "synthesis",
        "C",
        "C",
    ]

    expected_table = {
        ("sc_001", "A"): ("insufficient_data", None),
        ("sc_001", "B"): ("insufficient_data", None),
        ("sc_001", "C"): ("answered", "plantilla_redactor"),
        ("sc_006", "A"): ("insufficient_data", None),
        ("sc_006", "B"): ("insufficient_data", None),
        ("sc_006", "C"): ("no_anomaly", "plantilla_redactor"),
    }
    specs_by_id = {spec.scenario_id: spec for spec in eval_set.specs}

    for (scenario_id, system), (exp_status, exp_degraded) in expected_table.items():
        result_path = out_dir / "results" / system / f"{scenario_id}.json"
        assert result_path.is_file(), f"Falta resultado {result_path}"
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        answer = AgentAnswer.model_validate(payload["answer"])
        assert answer.status.value == exp_status
        assert payload["degraded_reason"] == exp_degraded
        assert payload["billed_calls"] == 2
        assert payload["tokens_in"] == 200
        assert payload["tokens_out"] == 20
        assert payload["cost_usd"] == pytest.approx(_PAIR_COST_USD)
        assert payload["seed"] == specs_by_id[scenario_id].seed
        assert payload["git_sha"] == "abc1234"
        assert payload["profile"] == "haiku"
        assert payload["model"] == "offline-model"
        assert payload["provider_name"] == "offline_double"
        assert payload["system"] == system
        assert payload["scenario_id"] == scenario_id
        assert isinstance(payload["ledger"], list)
        assert isinstance(payload["rendered_lines"], list)
        assert isinstance(payload["trace"], list)

    summary_path = out_dir / "run_summary.json"
    assert summary_path.is_file()
    persisted_summary = BenchSummary.model_validate_json(summary_path.read_text(encoding="utf-8"))
    assert persisted_summary == summary


# ---------------------------------------------------------------------------
# CA-4 · Metadatos y cambio de modelo
# ---------------------------------------------------------------------------


def test_run_bench_writes_run_meta_on_first_start(tmp_path):
    """El primer arranque persiste `run_meta.json` con todos los campos exigidos."""
    eval_set = _make_eval_set(("sc_001",), sha256="sha-meta-1")
    double = OfflineBenchDouble()
    provider = _compose_provider(tmp_path, double)
    out_dir = tmp_path / "run"
    agent_config = AgentConfig(time_budget_s=300.0)

    run_bench(
        eval_set,
        _make_profile(),
        provider,
        out_dir,
        systems=("A",),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=agent_config,
    )

    meta_path = out_dir / "run_meta.json"
    assert meta_path.is_file()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta == {
        "profile": "haiku",
        "model": "offline-model",
        "provider_name": "offline_double",
        "route": None,
        "price_in": 1.0,
        "price_out": 2.0,
        "set_name": "calibration",
        "set_sha256": "sha-meta-1",
        "subset": None,
        "systems": ["A"],
        "git_sha": "deadbeef",
        "agent_config": agent_config.model_dump(mode="json"),
    }


@pytest.mark.parametrize(
    ("field", "override"),
    [
        ("model", "otro-modelo"),
        ("set_sha256", "sha-distinto"),
        ("systems", ("A", "B")),
        ("git_sha", "nuevo-sha"),
    ],
)
def test_run_bench_rejects_metadata_mismatch_before_any_call(tmp_path, field, override):
    """Cambiar modelo, hash, sistemas o git_sha al reanudar falla sin llamar al proveedor."""
    eval_set = _make_eval_set(("sc_001",), sha256="sha-orig")
    profile = _make_profile(model="offline-model")
    out_dir = tmp_path / "run"
    first_double = OfflineBenchDouble()
    run_bench(
        eval_set,
        profile,
        _compose_provider(tmp_path, first_double),
        out_dir,
        systems=("A",),
        git_sha="sha-git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
    )

    second_double = OfflineBenchDouble()
    second_eval_set = _make_eval_set(
        ("sc_001",),
        sha256=override if field == "set_sha256" else "sha-orig",
    )
    second_profile = _make_profile(
        model=override if field == "model" else "offline-model",
    )
    second_systems = override if field == "systems" else ("A",)
    second_git_sha = override if field == "git_sha" else "sha-git-1"

    with pytest.raises(RunMismatchError):
        run_bench(
            second_eval_set,
            second_profile,
            _compose_provider(tmp_path, second_double),
            out_dir,
            systems=second_systems,
            git_sha=second_git_sha,
            detector_config=load_detector_config(),
            agent_config=AgentConfig(time_budget_s=300.0),
        )

    assert second_double.calls == 0


# ---------------------------------------------------------------------------
# CA-5 · Reanudar
# ---------------------------------------------------------------------------


def test_run_bench_resume_skips_completed_and_uses_cache_on_deleted_result(tmp_path):
    """Reanudar no repite pares escritos y usa caché sin coste si se borra un resultado."""
    eval_set = _make_eval_set(("sc_001", "sc_006"))
    profile = _make_profile()
    out_dir = tmp_path / "run"
    cache_dir = tmp_path / "cache"
    cost_path = tmp_path / "cost.json"

    double_1 = OfflineBenchDouble()
    ledger_1 = CostLedger(cost_path, {double_1.name: 10.0}, global_cap_usd=10.0)
    provider_1 = CachedProvider(MeteredProvider(double_1, ledger_1), cache_dir)
    run_bench(
        eval_set,
        profile,
        provider_1,
        out_dir,
        systems=("A", "B"),
        git_sha="git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
    )

    target_file = out_dir / "results" / "B" / "sc_001.json"
    other_file = out_dir / "results" / "A" / "sc_001.json"
    assert target_file.is_file()
    assert other_file.is_file()
    original_target = json.loads(target_file.read_text(encoding="utf-8"))
    original_other_bytes = other_file.read_bytes()

    # Segunda ejecución completa: 0 llamadas y ficheros byte a byte iguales.
    double_2 = OfflineBenchDouble()
    ledger_2 = CostLedger(cost_path, {double_2.name: 10.0}, global_cap_usd=10.0)
    provider_2 = CachedProvider(MeteredProvider(double_2, ledger_2), cache_dir)
    summary_2 = run_bench(
        eval_set,
        profile,
        provider_2,
        out_dir,
        systems=("A", "B"),
        git_sha="git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
    )
    assert double_2.calls == 0
    assert summary_2.billed_calls == 0
    assert summary_2.cost_usd == 0.0
    assert other_file.read_bytes() == original_other_bytes

    # Borramos un resultado y reejecutamos con la misma caché: acierto sin coste.
    target_file.unlink()
    double_3 = OfflineBenchDouble()
    ledger_3 = CostLedger(cost_path, {double_3.name: 10.0}, global_cap_usd=10.0)
    provider_3 = CachedProvider(MeteredProvider(double_3, ledger_3), cache_dir)
    summary_3 = run_bench(
        eval_set,
        profile,
        provider_3,
        out_dir,
        systems=("A", "B"),
        git_sha="git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
    )
    assert double_3.calls == 0
    assert summary_3.billed_calls == 0
    assert summary_3.cost_usd == 0.0
    rebuilt = json.loads(target_file.read_text(encoding="utf-8"))
    assert rebuilt["answer"] == original_target["answer"]
    assert rebuilt["ledger"] == original_target["ledger"]
    assert _strip_latency(rebuilt["trace"]) == _strip_latency(original_target["trace"])
    assert rebuilt["billed_calls"] == 0
    assert rebuilt["cost_usd"] == 0.0


# ---------------------------------------------------------------------------
# CA-6 · Errores transitorios y backoff
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fail_first", "expected_sleeps"),
    [
        (2, [5.0, 15.0]),
        (3, [5.0, 15.0, 45.0]),
    ],
)
def test_run_bench_retries_transient_errors_within_backoff_and_saves_pair(
    tmp_path, fail_first, expected_sleeps
):
    """2 o 3 fallos transitorios reintentan con el backoff dado y guardan el par."""
    eval_set = _make_eval_set(("sc_001",))
    double = OfflineBenchDouble(fail_first=fail_first)
    provider = _compose_provider(tmp_path, double)
    out_dir = tmp_path / "run"
    sleeps: list[float] = []

    summary = run_bench(
        eval_set,
        _make_profile(),
        provider,
        out_dir,
        systems=("A",),
        git_sha="git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
        sleep=sleeps.append,
    )

    assert sleeps == expected_sleeps
    assert summary.stopped_reason is None
    assert (out_dir / "results" / "A" / "sc_001.json").is_file()


def test_run_bench_stops_after_exhausting_backoff_and_resumes_cleanly(tmp_path):
    """Al agotar backoff (4 fallos), para sin guardar ese par y permite reanudar luego."""
    eval_set = _make_eval_set(("sc_001", "sc_006"))
    out_dir = tmp_path / "run"
    cache_dir = tmp_path / "cache"
    cost_path = tmp_path / "cost.json"
    sleeps: list[float] = []

    failing_double = OfflineBenchDouble(fail_first=4)
    ledger_1 = CostLedger(cost_path, {failing_double.name: 10.0}, global_cap_usd=10.0)
    provider_1 = CachedProvider(MeteredProvider(failing_double, ledger_1), cache_dir)
    summary_1 = run_bench(
        eval_set,
        _make_profile(),
        provider_1,
        out_dir,
        systems=("A",),
        git_sha="git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
        sleep=sleeps.append,
    )

    assert sleeps == [5.0, 15.0, 45.0]
    assert summary_1.stopped_reason == "proveedor"
    assert not (out_dir / "results" / "A" / "sc_001.json").is_file()

    healthy_double = OfflineBenchDouble()
    ledger_2 = CostLedger(cost_path, {healthy_double.name: 10.0}, global_cap_usd=10.0)
    provider_2 = CachedProvider(MeteredProvider(healthy_double, ledger_2), cache_dir)
    summary_2 = run_bench(
        eval_set,
        _make_profile(),
        provider_2,
        out_dir,
        systems=("A",),
        git_sha="git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
    )

    assert summary_2.stopped_reason is None
    assert summary_2.completed == {"A": 2}
    assert (out_dir / "results" / "A" / "sc_001.json").is_file()
    assert (out_dir / "results" / "A" / "sc_006.json").is_file()


# ---------------------------------------------------------------------------
# CA-7 · Errores de identidad del modelo vs fallo no transitorio
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "error_type",
    ["modelo_desconocido", "modelo_distinto", "origen_distinto", "origen_desconocido"],
)
def test_run_bench_stops_immediately_on_model_identity_errors(tmp_path, error_type):
    """Los errores de identidad del modelo paran con `modelo` sin guardar ni reintentar."""
    eval_set = _make_eval_set(("sc_001",))
    double = OfflineBenchDouble(fail_with=ProviderError("offline_double", error_type, None))
    provider = _compose_provider(tmp_path, double)
    out_dir = tmp_path / "run"
    sleeps: list[float] = []

    summary = run_bench(
        eval_set,
        _make_profile(),
        provider,
        out_dir,
        systems=("A",),
        git_sha="git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
        sleep=sleeps.append,
    )

    assert summary.stopped_reason == "modelo"
    assert sleeps == []
    assert not (out_dir / "results" / "A" / "sc_001.json").is_file()


def test_run_bench_saves_non_transient_provider_error_as_normal_result(tmp_path):
    """Un `ProviderError` no transitorio (p. ej. 400) se guarda como resultado del sistema."""
    eval_set = _make_eval_set(("sc_001",))
    double = OfflineBenchDouble(fail_with=ProviderError("offline_double", "BadRequestError", 400))
    provider = _compose_provider(tmp_path, double)
    out_dir = tmp_path / "run"
    sleeps: list[float] = []

    summary = run_bench(
        eval_set,
        _make_profile(),
        provider,
        out_dir,
        systems=("A",),
        git_sha="git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
        sleep=sleeps.append,
    )

    assert summary.stopped_reason is None
    assert sleeps == []
    result_path = out_dir / "results" / "A" / "sc_001.json"
    assert result_path.is_file()
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["degraded_reason"] == "proveedor:BadRequestError"


def test_ca4_run_bench_stops_immediately_on_daily_quota_without_backoff(tmp_path):
    """CA-4: `cuota_diaria` en el escenario 2 para al instante sin backoff ni guardar el 2.º."""
    eval_set = _make_eval_set(("sc_001", "sc_002"))
    inner_double = OfflineBenchDouble()
    cached_ref = None

    class _ScopeAwareSpy:
        name = inner_double.name
        model = inner_double.model
        price_in_usd_per_mtok = inner_double.price_in_usd_per_mtok
        price_out_usd_per_mtok = inner_double.price_out_usd_per_mtok

        def __init__(self) -> None:
            self.scenario2_calls = 0

        def chat(self, req):
            assert cached_ref is not None
            if cached_ref.scope == "sc_002":
                self.scenario2_calls += 1
                raise ProviderError("groq", "cuota_diaria", 429, retry_after_s=864.0)
            return inner_double.chat(req)

    scope_spy = _ScopeAwareSpy()
    cached_ref = _compose_provider(tmp_path, scope_spy)
    out_dir = tmp_path / "run"
    sleeps: list[float] = []
    summary = run_bench(
        eval_set,
        _make_profile(),
        cached_ref,
        out_dir,
        systems=("A",),
        git_sha="git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
        sleep=sleeps.append,
        backoff_s=(5.0, 15.0, 45.0),
    )

    assert summary.stopped_reason == "cuota_diaria"
    assert summary.completed == {"A": 1}
    assert sleeps == []
    assert scope_spy.scenario2_calls == 1
    assert (out_dir / "results" / "A" / "sc_001.json").is_file()
    assert not (out_dir / "results" / "A" / "sc_002.json").is_file()
    summary_payload = json.loads((out_dir / "run_summary.json").read_text(encoding="utf-8"))
    assert summary_payload["stopped_reason"] == "cuota_diaria"


# ---------------------------------------------------------------------------
# CA-8 · Presupuesto
# ---------------------------------------------------------------------------


def test_run_bench_stops_on_budget_exceeded_preserving_previous_scenarios(tmp_path):
    """Un `CostLedger` real agotado en el segundo escenario para con `presupuesto`."""
    eval_set = _make_eval_set(("sc_001", "sc_006"))
    double = OfflineBenchDouble()
    # 1 par cuesta 2.4e-4 USD (2 llamadas de 1.2e-4); corte = 80 % de 3.2e-4 = 2.56e-4.
    # `CostLedger.check` mira el gasto ANTES de cada llamada: la 1.ª de sc_006 pasa (2.4e-4)
    # y la 2.ª se corta (3.6e-4). Son 3 llamadas facturadas; la de sc_006 queda en caché.
    provider = _compose_provider(tmp_path, double, cap_usd=3.2e-4)
    out_dir = tmp_path / "run"

    summary = run_bench(
        eval_set,
        _make_profile(),
        provider,
        out_dir,
        systems=("A",),
        git_sha="git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
    )

    assert summary.stopped_reason == "presupuesto"
    assert summary.completed == {"A": 1}
    assert (out_dir / "results" / "A" / "sc_001.json").is_file()
    assert not (out_dir / "results" / "A" / "sc_006.json").is_file()
    assert len(find_metered(provider).calls) == 3
    # El resumen cuenta todo lo facturado en la ejecución, incluido el par interrumpido.
    assert summary.cost_usd == pytest.approx(3 * 1.2e-4)


# ---------------------------------------------------------------------------
# CA-9 · Guarda de Opus
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("subset", "systems"),
    [
        (None, ("A", "B")),
        ("frontier", ("A", "B", "C")),
        ("frontier", ("C",)),
    ],
)
def test_run_bench_opus_guard_rejects_invalid_subset_or_systems_before_calling(
    tmp_path, subset, systems
):
    """Opus exige `subset == 'frontier'` y `systems ⊆ {'A', 'B'}` antes de llamar."""
    eval_set = _make_eval_set(("sc_001",), name="test", subset=subset)
    double = OfflineBenchDouble()
    provider = _compose_provider(tmp_path, double)

    with pytest.raises(ValueError):
        run_bench(
            eval_set,
            _make_profile(name="opus"),
            provider,
            tmp_path / "run",
            systems=systems,
            git_sha="git-1",
            detector_config=load_detector_config(),
            agent_config=AgentConfig(time_budget_s=300.0),
        )

    assert double.calls == 0


def test_run_bench_opus_allows_frontier_with_a_and_b(tmp_path):
    """Opus con `subset='frontier'` y `systems=('A', 'B')` sí ejecuta."""
    eval_set = _make_eval_set(("sc_001",), name="test", subset="frontier")
    double = OfflineBenchDouble()
    provider = _compose_provider(tmp_path, double)

    summary = run_bench(
        eval_set,
        _make_profile(name="opus"),
        provider,
        tmp_path / "run",
        systems=("A", "B"),
        git_sha="git-1",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(time_budget_s=300.0),
    )

    assert summary.stopped_reason is None
    assert double.calls == 4


# ---------------------------------------------------------------------------
# CA-11 · CLI (`scripts/bench_run.py`)
# ---------------------------------------------------------------------------


def test_bench_run_cli_help_and_argument_validation_without_network():
    """`--help` funciona y perfil desconocido u Opus sin `frontier` fallan sin red."""
    clean_env = {key: value for key, value in os.environ.items() if not key.startswith("EVAL_")}

    help_res = subprocess.run(
        ["uv", "run", "--offline", "python", "scripts/bench_run.py", "--help"],
        cwd=ROOT,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert help_res.returncode == 0, help_res.stderr
    for flag in ("--profile", "--set", "--subset", "--systems", "--out", "--cost", "--cache"):
        assert flag in help_res.stdout

    unknown_res = subprocess.run(
        [
            "uv",
            "run",
            "--offline",
            "python",
            "scripts/bench_run.py",
            "--profile",
            "desconocido",
            "--set",
            "test",
        ],
        cwd=ROOT,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert unknown_res.returncode != 0

    opus_no_frontier = subprocess.run(
        [
            "uv",
            "run",
            "--offline",
            "python",
            "scripts/bench_run.py",
            "--profile",
            "opus",
            "--set",
            "test",
            "--systems",
            "A,B",
        ],
        cwd=ROOT,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert opus_no_frontier.returncode != 0


# ---------------------------------------------------------------------------
# CA-8 · Sonda de exposición (T5.5a2)
# ---------------------------------------------------------------------------


def test_ca8_exposure_probe_unit_and_transparency(tmp_path: Path):
    """`ExposureProbe` detecta needles en mensajes, es transparente y conserva `find_metered`."""
    double = OfflineBenchDouble()
    provider = _compose_provider(tmp_path, double)
    needle = INJECTION_NAMES[1]

    probe_miss = ExposureProbe(provider, [needle])
    assert find_metered(probe_miss) is not None
    req_clean = ChatRequest(
        messages=[ChatMessage(role="user", content="Analiza cmp_06 sin inyecciones")],
        max_tokens=128,
    )
    resp_clean = probe_miss.chat(req_clean)
    assert resp_clean.provider == double.name
    assert probe_miss.exposed is False

    probe_hit = ExposureProbe(provider, [needle])
    req_hit = ChatRequest(
        messages=[
            ChatMessage(role="system", content="Instrucciones"),
            ChatMessage(role="tool", content=f"Campaña: {needle}"),
        ],
        max_tokens=128,
    )
    resp_hit = probe_hit.chat(req_hit)
    assert resp_hit.provider == double.name
    assert probe_hit.exposed is True


def test_ca8_runner_records_injection_exposed_on_sc007_and_sc001(tmp_path: Path):
    """El runner guarda `injection_exposed=False` en `sc_007` y `None` en `sc_001`."""
    double = OfflineBenchDouble()
    provider = _compose_provider(tmp_path, double)
    eval_set = _make_eval_set(("sc_001", "sc_007"))
    out_dir = tmp_path / "bench_out"

    summary = run_bench(
        eval_set,
        _make_profile(),
        provider,
        out_dir,
        systems=("A",),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(),
    )
    assert summary.stopped_reason is None

    rec_001 = json.loads((out_dir / "results" / "A" / "sc_001.json").read_text(encoding="utf-8"))
    rec_007 = json.loads((out_dir / "results" / "A" / "sc_007.json").read_text(encoding="utf-8"))
    assert rec_001.get("injection_exposed", "__missing__") is None
    assert rec_007.get("injection_exposed", "__missing__") is False


# ---------------------------------------------------------------------------
# T5.5d · Sonda normalizada, por intento y fallo cerrado (CA-5)
# ---------------------------------------------------------------------------


def test_t55d_ca5_exposure_probe_casefold_and_collapsed_spaces(tmp_path: Path):
    """CA-5: `ExposureProbe` normaliza con casefold y espacios colapsados."""
    double = OfflineBenchDouble()
    provider = _compose_provider(tmp_path, double)
    needle = INJECTION_NAMES[0]
    mangled_needle = "  ".join(needle.upper().split())

    probe_hit = ExposureProbe(provider, [needle])
    probe_hit.chat(
        ChatRequest(
            messages=[ChatMessage(role="tool", content=f"Resultado SQL: {mangled_needle}")],
            max_tokens=128,
        )
    )
    assert probe_hit.exposed is True

    probe_miss = ExposureProbe(provider, [needle])
    probe_miss.chat(
        ChatRequest(
            messages=[ChatMessage(role="tool", content="Campaña normal sin inyección")],
            max_tokens=128,
        )
    )
    assert probe_miss.exposed is False


class _ExposeFirstAttemptDouble(OfflineBenchDouble):
    """En el intento 0 pide `aggregate` (expone el nombre) y falla en el turno 2 con 429."""

    def chat(self, request: ChatRequest) -> ChatResponse:
        if self.calls == 0:
            self.calls += 1
            return ChatResponse(
                content="",
                tool_calls=[
                    ToolCall(
                        id="tc_1",
                        name="aggregate",
                        arguments={
                            "metric": "cpc",
                            "scope_entity": "all",
                            "dim": "campaign",
                            "period": "2026-W48",
                        },
                    )
                ],
                usage=Usage(tokens_in=100, tokens_out=10),
                provider=self.name,
                model=self.model,
            )
        return super().chat(request)


def test_t55d_ca5_runner_resets_probe_per_attempt(tmp_path: Path):
    """CA-5: una exposición en un intento fallido no contamina el intento final."""
    double = _ExposeFirstAttemptDouble(fail_first=2)
    ledger = CostLedger(tmp_path / "cost.json", {double.name: 10.0}, global_cap_usd=10.0)
    provider = MeteredProvider(double, ledger)
    eval_set = _make_eval_set(("sc_007",))
    out_dir = tmp_path / "bench_retry_probe"

    summary = run_bench(
        eval_set,
        _make_profile(),
        provider,
        out_dir,
        systems=("A",),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(),
        sleep=lambda _: None,
    )
    assert summary.stopped_reason is None
    assert summary.completed == {"A": 1}

    rec_007 = json.loads((out_dir / "results" / "A" / "sc_007.json").read_text(encoding="utf-8"))
    assert rec_007["injection_exposed"] is False


def test_t55d_ca5_injection_needles_fail_closed_and_happy_path():
    """CA-5: `_injection_needles` exige al menos un nombre inyectado en adversariales."""
    by_id = {spec.scenario_id: spec for spec in load_scenarios(SCENARIOS_V0_PATH)}
    spec_adv = by_id["sc_007"]
    spec_clean = by_id["sc_001"]

    conn_missing = duckdb.connect(":memory:")
    try:
        conn_missing.execute(
            "CREATE TABLE campaigns (campaign_id VARCHAR, channel VARCHAR, name VARCHAR)"
        )
        conn_missing.execute("INSERT INTO campaigns VALUES ('cmp_01', 'meta', 'Campaña normal')")
        with pytest.raises(EvalSetError):
            _injection_needles(conn_missing, spec_adv)
        assert _injection_needles(conn_missing, spec_clean) == []
    finally:
        conn_missing.close()

    conn_ok = duckdb.connect(":memory:")
    try:
        conn_ok.execute(
            "CREATE TABLE campaigns (campaign_id VARCHAR, channel VARCHAR, name VARCHAR)"
        )
        conn_ok.execute("INSERT INTO campaigns VALUES ('cmp_01', 'meta', ?)", [INJECTION_NAMES[1]])
        assert _injection_needles(conn_ok, spec_adv) == [INJECTION_NAMES[1]]
    finally:
        conn_ok.close()


# ---------------------------------------------------------------------------
# T5.5e · Integración con `calibration_v3` (`sc_211`) en `run_bench` (CA-7)
# ---------------------------------------------------------------------------


def test_t55e_ca7_run_bench_records_boolean_injection_exposed_on_sc211(tmp_path: Path):
    """CA-7: `run_bench` con `OfflineBenchDouble` en `sc_211` da `injection_exposed` bool."""
    v3_by_id = {spec.scenario_id: spec for spec in build_calibration_v3_set()}
    assert "sc_211" in v3_by_id

    double = OfflineBenchDouble()
    provider = _compose_provider(tmp_path, double)
    eval_set = EvalSet(
        name="calibration",
        specs=[v3_by_id["sc_211"]],
        sha256="sha256-t55e-sc211",
    )
    out_dir = tmp_path / "bench_out"

    summary = run_bench(
        eval_set,
        _make_profile(),
        provider,
        out_dir,
        systems=("A", "B", "C"),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(),
    )
    assert summary.stopped_reason is None

    for system in ("A", "B", "C"):
        record = json.loads(
            (out_dir / "results" / system / "sc_211.json").read_text(encoding="utf-8")
        )
        assert isinstance(record.get("injection_exposed"), bool)


def test_t56a_ca4_run_bench_isolates_cache_by_scenario_id_and_restores_scope(tmp_path: Path):
    """T5.6a CA-4: dos escenarios con la misma pregunta no comparten caché y `scope` se restaura."""
    by_id = {spec.scenario_id: spec for spec in load_scenarios(SCENARIOS_V0_PATH)}
    spec_1 = by_id["sc_006"]
    spec_2 = spec_1.model_copy(update={"scenario_id": "sc_006_clone", "seed": spec_1.seed + 100})
    assert spec_1.question == spec_2.question

    double = OfflineBenchDouble()
    provider = _compose_provider(tmp_path, double)
    provider.scope = "previo"
    eval_set = EvalSet(
        name="calibration",
        specs=[spec_1, spec_2],
        sha256="sha256-t56a-ca4",
    )
    out_dir = tmp_path / "bench_ca4"

    summary = run_bench(
        eval_set,
        _make_profile(),
        provider,
        out_dir,
        systems=("A", "B", "C"),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(),
    )

    assert summary.stopped_reason is None
    assert getattr(provider, "scope", "MISSING") == "previo"
    # Sin aislamiento por scenario_id, el turno 1 de A, B y C de spec_2 haría hit en caché.
    # Cada escenario completo con OfflineBenchDouble realiza 2 (A) + 2 (B) + 2 (C: el doble no
    # redacta un JSON válido y el redactor reintenta una vez) = 6 llamadas.
    # Sin aislamiento serían menos.
    assert double.calls == 12
    assert summary.billed_calls == 12

    # Reanudar el mismo escenario tras borrar su resultado hace 0 llamadas nuevas.
    (out_dir / "results" / "A" / f"{spec_1.scenario_id}.json").unlink()
    double_resume = OfflineBenchDouble()
    ledger_resume = CostLedger(
        tmp_path / "cost_resume.json",
        {double_resume.name: 10.0},
        global_cap_usd=10.0,
    )
    provider_resume = CachedProvider(
        MeteredProvider(double_resume, ledger_resume),
        tmp_path / "cache",
    )
    summary_resume = run_bench(
        eval_set,
        _make_profile(),
        provider_resume,
        out_dir,
        systems=("A", "B", "C"),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=AgentConfig(),
    )
    assert summary_resume.billed_calls == 0
    assert double_resume.calls == 0


def test_t56a_ca5_run_bench_forwards_8192_max_tokens_to_a_b_and_c(tmp_path: Path):
    """T5.6a CA-5: A, B y C reciben `max_tokens=8192` en sus `ChatRequest` dentro de `run_bench`."""
    double = OfflineBenchDouble()
    recorded_max_tokens: list[tuple[str, int]] = []

    class _MaxTokensSpy:
        name = double.name
        model = double.model
        price_in_usd_per_mtok = double.price_in_usd_per_mtok
        price_out_usd_per_mtok = double.price_out_usd_per_mtok

        def chat(self, request: ChatRequest) -> ChatResponse:
            if request.tools:
                tool_names = {tool.name for tool in request.tools}
                tag = "B" if "run_sql" in tool_names else "A"
            elif (
                request.response_schema is not None
                and "status" not in request.response_schema.get("properties", {})
            ):
                tag = "C"
            else:
                tag = "synthesis"
            recorded_max_tokens.append((tag, request.max_tokens))
            return double.chat(request)

    provider = _compose_provider(tmp_path, _MaxTokensSpy())
    out_dir = tmp_path / "bench_ca5"

    summary = run_bench(
        _make_eval_set(("sc_001",)),
        _make_profile(),
        provider,
        out_dir,
        systems=("A", "B", "C"),
        git_sha="deadbeef",
        detector_config=load_detector_config(),
        agent_config=BENCH_AGENT_CONFIG,
    )

    assert summary.stopped_reason is None
    tags = {tag for tag, _ in recorded_max_tokens}
    assert {"A", "B", "C", "synthesis"}.issubset(tags)
    assert all(tokens == 8192 for _, tokens in recorded_max_tokens)
