"""Stubs iniciales del plan y ejecución del canario T5.0b."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from campaignpilot.agent.loop import AgentConfig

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


def build_profile(name: str, environ: dict[str, str], client_factory=None) -> Any:
    """Stub de construcción de perfiles; la creación de proveedores queda para Entrega 2."""
    if name not in {"haiku", "opus", "gpt_oss"}:
        raise ValueError(f"Perfil de canario no implementado: {name}")
    return SimpleNamespace(model="stub", price_in_usd_per_mtok=0.0, price_out_usd_per_mtok=0.0)


def run_canary(
    plan: tuple[tuple[str, str], ...] | list[tuple[str, str]],
    providers_by_profile: dict[str, Any],
    scenarios_path: Path,
    out_path: Path,
    agent_config: AgentConfig,
) -> dict[str, Any]:
    """Stub de ejecución; materialización e informe se implementarán en la etapa verde."""
    return {
        "rows": [],
        "summary_by_profile": {},
        "total_cost_usd": 0.0,
        "stopped_reason": None,
    }
