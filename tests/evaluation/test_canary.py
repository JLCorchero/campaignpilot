"""Pruebas offline del plan, perfiles y ejecución del canario T5.0b (rojo)."""

import json
import os
import runpy
import subprocess
from pathlib import Path

import pytest
from pydantic import SecretStr

from campaignpilot.agent.loop import AgentConfig
from campaignpilot.evaluation.bench_provider import (
    ANTHROPIC_BASE_URL,
    OPENROUTER_BASE_URL,
    AnthropicBenchProvider,
    OpenRouterBenchProvider,
)
from campaignpilot.evaluation.canary import (
    BENCH_AGENT_CONFIG,
    CANARY_CAPS_USD,
    CANARY_GLOBAL_CAP_USD,
    CANARY_PLAN,
    build_profile,
    run_canary,
)
from campaignpilot.evaluation.cost import BudgetExceededError, CostLedger
from campaignpilot.evaluation.metered import MeteredProvider
from campaignpilot.llm.providers import ChatResponse, ProviderError, Usage
from campaignpilot.scenarios import Split, load_scenarios

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS_PATH = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"


def test_canary_plan_has_exact_calibration_entries_and_no_test_scenarios():
    """El plan cubre siete pares pactados y ninguno pertenece al split de test."""
    expected = [
        ("haiku", "sc_001"),
        ("haiku", "sc_006"),
        ("haiku", "sc_007"),
        ("gpt_oss", "sc_001"),
        ("gpt_oss", "sc_006"),
        ("gpt_oss", "sc_007"),
        ("opus", "sc_001"),
    ]
    scenarios = {item.scenario_id: item for item in load_scenarios(SCENARIOS_PATH)}

    assert tuple(expected) == CANARY_PLAN
    assert len(CANARY_PLAN) == 7
    assert all(scenarios[scenario_id].split == Split.calibration for _, scenario_id in CANARY_PLAN)


@pytest.mark.parametrize(
    ("profile", "expected_type", "model", "prices", "key_name", "base_url"),
    [
        (
            "haiku",
            AnthropicBenchProvider,
            "claude-haiku-5-5",
            (0.10, 0.50),
            "EVAL_ANTHROPIC_API_KEY",
            ANTHROPIC_BASE_URL,
        ),
        (
            "opus",
            AnthropicBenchProvider,
            "claude-opus-5-5",
            (4.0, 20.0),
            "EVAL_ANTHROPIC_API_KEY",
            ANTHROPIC_BASE_URL,
        ),
        (
            "gpt_oss",
            OpenRouterBenchProvider,
            "openai/gpt-oss-120b",
            (0.33, 0.71),
            "EVAL_OPENROUTER_API_KEY",
            OPENROUTER_BASE_URL,
        ),
    ],
)
def test_build_profile_uses_profile_model_prices_secret_and_base_url(
    profile, expected_type, model, prices, key_name, base_url
):
    """La fábrica recibe SecretStr y URL explícita sin crear un cliente real."""
    raw_key = "sk-prueba-sin-red"
    seen = []

    def fake_client_factory(api_key, actual_base_url):
        seen.append((api_key, actual_base_url))
        return object()

    provider = build_profile(
        profile,
        {key_name: raw_key},
        client_factory=fake_client_factory,
    )

    assert isinstance(provider, expected_type)
    assert provider.model == model
    assert (provider.price_in_usd_per_mtok, provider.price_out_usd_per_mtok) == prices
    assert seen == [(SecretStr(raw_key), base_url)]
    assert raw_key not in repr(seen[0][0])
    if profile == "gpt_oss":
        assert provider.route == "groq"
        assert provider.reasoning == {"effort": "low"}
    else:
        assert provider.thinking is None


def test_build_profile_rejects_unknown_name_without_accessing_environment():
    with pytest.raises(ValueError):
        build_profile("desconocido", {}, client_factory=lambda *_: pytest.fail("no debe crear"))


def test_canary_cost_caps_match_effective_amended_adr_values():
    """Los topes efectivos respetan saldos actuales y el límite global aprobado."""
    assert CANARY_CAPS_USD == {"bench_anthropic": 9.0, "bench_openrouter": 5.0}
    assert CANARY_GLOBAL_CAP_USD == 14.0


def test_benchmark_agent_config_only_extends_time_budget():
    """El canario conserva el max_tokens de la demo y solo amplía el tiempo."""
    assert AgentConfig(time_budget_s=300.0) == BENCH_AGENT_CONFIG
    assert BENCH_AGENT_CONFIG.max_tokens == AgentConfig().max_tokens
    assert BENCH_AGENT_CONFIG.time_budget_s == 300.0


class _SequenceProvider:
    """Doble guionizado: primer turno y síntesis deterministas, sin servicios externos."""

    name = "fake-canary"
    model = "fake-model"
    price_in_usd_per_mtok = 1.0
    price_out_usd_per_mtok = 2.0

    def __init__(self, *, fail_first=False, stop_on_call=None):
        self.calls = []
        self.fail_first = fail_first
        self.stop_on_call = stop_on_call
        self.synthesis = ChatResponse(
            content=('{"status":"insufficient_data","root_causes":[],"claims":[],"actions":[]}'),
            provider=self.name,
            model=self.model,
            usage=Usage(tokens_in=11, tokens_out=7),
        )

    def chat(self, request):
        self.calls.append(request)
        if self.stop_on_call == len(self.calls):
            raise BudgetExceededError("tope de prueba")
        if self.fail_first and len(self.calls) == 1:
            raise ProviderError(self.name, "timeout", 504)
        if request.response_schema is not None:
            return self.synthesis
        return ChatResponse(
            content="sin llamadas de herramienta",
            provider=self.name,
            model=self.model,
            usage=Usage(tokens_in=5, tokens_out=2),
        )


# Coste por escenario con el guion: entrada 5 + 11 = 16 y salida 2 + 7 = 9 tokens.
_ROW_COST_USD = (16 * 1.0 + 9 * 2.0) / 1_000_000


def _run_plan(tmp_path, plan, provider, cap_usd=1.0):
    """El doble pasa por el `MeteredProvider` real con un `CostLedger` real (señal de coste)."""
    output = tmp_path / "canary.json"
    ledger = CostLedger(tmp_path / "cost.json", {provider.name: cap_usd}, global_cap_usd=cap_usd)
    metered = MeteredProvider(provider, ledger)
    report = run_canary(
        plan,
        {profile: metered for profile, _ in plan},
        SCENARIOS_PATH,
        output,
        BENCH_AGENT_CONFIG,
    )
    assert output.is_file(), "el informe del canario debe escribirse en out_path"
    return report, json.loads(output.read_text(encoding="utf-8"))


def test_run_canary_writes_rows_and_per_profile_totals_for_real_scenarios(tmp_path):
    """sc_001 y sc_006 se materializan, se ejecutan y producen filas y resumen."""
    provider = _SequenceProvider()
    plan = [("haiku", "sc_001"), ("haiku", "sc_006")]

    report, persisted = _run_plan(tmp_path, plan, provider)

    assert report == persisted
    assert [row["scenario_id"] for row in report["rows"]] == ["sc_001", "sc_006"]
    assert [row["stratum"] for row in report["rows"]] == ["simple", "healthy"]
    assert [row["expected_status"] for row in report["rows"]] == ["answered", "no_anomaly"]
    for row in report["rows"]:
        assert row["status"] == "insufficient_data"
        assert row["degraded_reason"] is None
        assert row["tools_used"] == []
        assert row["synthesis_count"] == 1
        assert row["verdicts"] == ["verificado"]
        assert row["tokens_in"] == 16
        assert row["tokens_out"] == 9
        assert row["hidden_tokens_estimate"] == 0
        assert row["cost_usd"] == pytest.approx(_ROW_COST_USD)
        assert row["max_latency_ms"] >= 0
    assert report["summary_by_profile"]["haiku"]["scenarios"] == 2
    assert report["summary_by_profile"]["haiku"]["degraded"] == 0
    assert report["summary_by_profile"]["haiku"]["cost_usd"] == pytest.approx(2 * _ROW_COST_USD)
    assert report["summary_by_profile"]["haiku"]["tokens_out_mean"] == 9.0
    assert report["total_cost_usd"] == pytest.approx(2 * _ROW_COST_USD)
    assert report["stopped_reason"] is None


def test_run_canary_stops_at_budget_and_persists_only_completed_rows(tmp_path):
    """Un exceso de presupuesto corta el plan, conserva la primera fila y etiqueta el motivo."""
    provider = _SequenceProvider()
    plan = [("haiku", "sc_001"), ("haiku", "sc_006")]
    # Corte al 80 % de 4e-5 = 3.2e-5: el primer escenario (3.4e-5) pasa y el segundo se corta.
    report, persisted = _run_plan(tmp_path, plan, provider, cap_usd=4e-5)

    assert report == persisted
    assert [row["scenario_id"] for row in report["rows"]] == ["sc_001"]
    assert report["stopped_reason"] == "presupuesto"
    assert len(provider.calls) == 2  # la tercera llamada nunca llega al proveedor
    assert report["total_cost_usd"] == pytest.approx(_ROW_COST_USD)


def test_run_canary_records_provider_error_and_continues_to_next_scenario(tmp_path):
    """Un error de proveedor degrada esa ejecución pero no impide probar el siguiente escenario."""
    provider = _SequenceProvider(fail_first=True)
    plan = [("haiku", "sc_001"), ("haiku", "sc_006")]
    report, _ = _run_plan(tmp_path, plan, provider)

    assert len(report["rows"]) == 2
    assert report["rows"][0]["scenario_id"] == "sc_001"
    assert report["rows"][0]["degraded_reason"] == "proveedor:timeout"
    assert report["rows"][1]["scenario_id"] == "sc_006"
    assert report["rows"][1]["degraded_reason"] is None


def test_canary_cli_imports_and_help_exits_without_reading_dotenv():
    """El módulo es importable y --help termina antes de pedir claves o iniciar el canario."""
    cli_module = runpy.run_path(str(ROOT / "scripts" / "bench_canary.py"))
    assert callable(cli_module["main"])
    clean_env = {key: value for key, value in os.environ.items() if not key.startswith("EVAL_")}
    result = subprocess.run(
        ["uv", "run", "--offline", "python", "scripts/bench_canary.py", "--help"],
        cwd=ROOT,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    assert "--profiles" in result.stdout
    assert "--out" in result.stdout


def test_t56a_ca5_bench_agent_config_has_8192_max_tokens_and_demo_stays_4096():
    """T5.6a CA-5: `BENCH_AGENT_CONFIG` usa 8192 tokens; `AgentConfig` por defecto sigue en 4096."""
    assert BENCH_AGENT_CONFIG.max_tokens == 8192
    assert BENCH_AGENT_CONFIG.time_budget_s == 300.0
    assert AgentConfig().max_tokens == 4096
