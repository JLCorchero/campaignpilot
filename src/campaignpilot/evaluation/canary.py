"""Perfiles, topes y ejecución offline/online del canario T5.0b."""

import json
import os
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from campaignpilot.agent.loop import AgentConfig, run_agent
from campaignpilot.evaluation.bench_provider import (
    ANTHROPIC_BASE_URL,
    OPENROUTER_BASE_URL,
    AnthropicBenchProvider,
    OpenRouterBenchProvider,
    load_eval_api_key,
    make_eval_client,
)
from campaignpilot.evaluation.cost import BudgetExceededError
from campaignpilot.evaluation.metered import CallRecord, MeteredProvider
from campaignpilot.scenarios import load_scenarios, materialize
from campaignpilot.store import load_world

CANARY_PLAN = (
    ("haiku", "sc_001"),
    ("haiku", "sc_006"),
    ("haiku", "sc_007"),
    ("gpt_oss", "sc_001"),
    ("gpt_oss", "sc_006"),
    ("gpt_oss", "sc_007"),
    ("opus", "sc_001"),
)
CANARY_CAPS_USD = {"bench_anthropic": 9.0, "bench_openrouter": 5.0}
CANARY_GLOBAL_CAP_USD = 14.0
BENCH_AGENT_CONFIG = AgentConfig(time_budget_s=300.0)

_PROFILE_SETTINGS = {
    "haiku": {
        "provider": "anthropic",
        "key": "EVAL_ANTHROPIC_API_KEY",
        "base_url": "ANTHROPIC_BASE_URL",
        "model": "claude-haiku-5-5",
        "price_in": 0.10,
        "price_out": 0.50,
    },
    "opus": {
        "provider": "anthropic",
        "key": "EVAL_ANTHROPIC_API_KEY",
        "base_url": "ANTHROPIC_BASE_URL",
        "model": "claude-opus-5-5",
        "price_in": 4.0,
        "price_out": 20.0,
    },
    "gpt_oss": {
        "provider": "openrouter",
        "key": "EVAL_OPENROUTER_API_KEY",
        "base_url": "OPENROUTER_BASE_URL",
        "model": "openai/gpt-oss-120b",
        "price_in": 0.33,
        "price_out": 0.71,
    },
}


def build_profile(
    name: str,
    environ: Mapping[str, str],
    client_factory: Callable[[SecretStr, str], Any] | None = None,
) -> Any:
    """Construye el proveedor fijado para el perfil usando solo el entorno recibido."""
    profile = _PROFILE_SETTINGS.get(name)
    if profile is None:
        raise ValueError(f"Perfil de canario desconocido: {name}")

    api_key = load_eval_api_key(environ, profile["key"])
    default_url = ANTHROPIC_BASE_URL if profile["provider"] == "anthropic" else OPENROUTER_BASE_URL
    base_url = environ.get(profile["base_url"], default_url)
    factory = client_factory or make_eval_client
    client = factory(api_key, base_url)

    if profile["provider"] == "anthropic":
        return AnthropicBenchProvider(
            client=client,
            model=profile["model"],
            thinking=None,
            price_in_usd_per_mtok=profile["price_in"],
            price_out_usd_per_mtok=profile["price_out"],
        )
    return OpenRouterBenchProvider(
        client=client,
        model=profile["model"],
        route="groq",
        reasoning={"effort": "low"},
        price_in_usd_per_mtok=profile["price_in"],
        price_out_usd_per_mtok=profile["price_out"],
    )


def _find_metered_provider(provider: Any) -> MeteredProvider:
    """Recorre decoradores `.inner` hasta encontrar el contador de coste."""
    current = provider
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, MeteredProvider):
            return current
        current = getattr(current, "inner", None)
    raise ValueError("El proveedor del canario debe incluir un MeteredProvider")


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Persiste el informe reemplazando el destino de forma atómica."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_path = temporary.name
            json.dump(payload, temporary, ensure_ascii=False, indent=2, sort_keys=True)
            temporary.write("\n")
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and os.path.exists(temporary_path):
            os.unlink(temporary_path)


def _totals(records: list[CallRecord]) -> dict[str, int | float]:
    """Suma el consumo facturado desde los registros de llamadas indicados."""
    return {
        "tokens_in": sum(record.tokens_in for record in records),
        "tokens_out": sum(record.tokens_out for record in records),
        "hidden_tokens_estimate": sum(record.hidden_tokens_estimate for record in records),
        "cost_usd": sum(record.cost_usd for record in records),
    }


def run_canary(
    plan: tuple[tuple[str, str], ...] | list[tuple[str, str]],
    providers_by_profile: dict[str, Any],
    scenarios_path: Path,
    out_path: Path,
    agent_config: AgentConfig,
) -> dict[str, Any]:
    """Ejecuta escenarios en orden, registra deltas facturados y guarda un JSON atómico.

    Los proveedores deben componerse como ``CachedProvider(MeteredProvider(...))``.
    Un error de proveedor lo degrada `run_agent` y permite continuar; el corte de
    presupuesto conserva las filas completas anteriores y detiene el resto del plan.
    """
    specs = {spec.scenario_id: spec for spec in load_scenarios(Path(scenarios_path))}
    meters: dict[str, MeteredProvider] = {}
    for profile, _ in plan:
        if profile not in providers_by_profile:
            raise ValueError(f"No hay proveedor configurado para el perfil {profile!r}")
        if profile not in meters:
            meters[profile] = _find_metered_provider(providers_by_profile[profile])

    rows: list[dict[str, Any]] = []
    profile_costs = {profile: 0.0 for profile, _ in plan}
    stopped_reason: str | None = None

    for profile, scenario_id in plan:
        spec = specs.get(scenario_id)
        if spec is None:
            raise ValueError(f"Escenario de canario desconocido: {scenario_id}")
        meter = meters[profile]
        first_call = len(meter.calls)
        world, _ = materialize(spec)
        conn = load_world(world)
        try:
            campaign_channels = dict(
                conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall()
            )
            try:
                run = run_agent(
                    spec.question,
                    conn,
                    campaign_channels,
                    providers_by_profile[profile],
                    agent_config,
                )
            except BudgetExceededError:
                spent = _totals(meter.calls[first_call:])
                profile_costs[profile] += float(spent["cost_usd"])
                stopped_reason = "presupuesto"
                break
        finally:
            conn.close()

        records = meter.calls[first_call:]
        totals = _totals(records)
        profile_costs[profile] += float(totals["cost_usd"])
        trace = run.trace
        rows.append(
            {
                "profile": profile,
                "scenario_id": spec.scenario_id,
                "stratum": spec.stratum.value,
                "expected_status": spec.expected_status.value,
                "status": run.answer.status.value,
                "degraded_reason": run.degraded_reason,
                "tools_used": [step.tool for step in trace if step.kind == "tool"],
                "synthesis_count": sum(step.kind == "synthesis" for step in trace),
                "verdicts": [step.verdict for step in trace if step.verdict is not None],
                **totals,
                "max_latency_ms": max((record.latency_ms for record in records), default=0.0),
            }
        )

    summary_by_profile: dict[str, dict[str, int | float]] = {}
    for profile, _ in plan:
        if profile in summary_by_profile:
            continue
        profile_rows = [row for row in rows if row["profile"] == profile]
        summary_by_profile[profile] = {
            "scenarios": len(profile_rows),
            "degraded": sum(row["degraded_reason"] is not None for row in profile_rows),
            "cost_usd": profile_costs[profile],
            "tokens_out_mean": (
                sum(row["tokens_out"] for row in profile_rows) / len(profile_rows)
                if profile_rows
                else 0.0
            ),
        }

    report = {
        "rows": rows,
        "summary_by_profile": summary_by_profile,
        "total_cost_usd": sum(profile_costs.values()),
        "stopped_reason": stopped_reason,
    }
    _write_json_atomic(Path(out_path), report)
    return report
