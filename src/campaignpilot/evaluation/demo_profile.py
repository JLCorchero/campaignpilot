"""Perfil de calibración de la demo (`demo_groq`) a coste 0 €."""

from collections.abc import Callable, Mapping
from typing import Any

from pydantic import SecretStr

from campaignpilot.agent.loop import AgentConfig
from campaignpilot.evaluation.runner import BenchProfile
from campaignpilot.llm.providers import GroqProvider

DEMO_PROFILES: dict[str, dict[str, Any]] = {
    "demo_groq": {
        "provider": "groq",
        "model": "openai/gpt-oss-120b",
        "reasoning_effort": "low",
        "temperature": 0.0,
    }
}

DEMO_ALLOWED_SETS = frozenset({"calibration_demo_dev", "calibration_demo_holdout"})
DEMO_ALLOWED_SYSTEMS = frozenset({"A"})
DEMO_AGENT_CONFIG = AgentConfig()


def validate_demo_run(
    set_name: str,
    systems: tuple[str, ...] | list[str],
    *,
    block: int | None = None,
) -> None:
    """Stub inicial: pendiente de validar sets, sistemas y bloques de holdout."""
    return None


def make_demo_bench_profile(name: str = "demo_groq") -> BenchProfile:
    """Stub inicial: construye el `BenchProfile` de coste cero para la demo."""
    spec = DEMO_PROFILES[name]
    return BenchProfile(
        name=name,
        model=spec["model"],
        provider_name=spec["provider"],
        route=None,
        price_in=0.0,
        price_out=0.0,
        zero_cost=True,
    )


def build_demo_provider(
    environ: Mapping[str, str],
    *,
    name: str = "demo_groq",
    client_factory: Callable[[SecretStr, str], Any] | None = None,
) -> GroqProvider:
    """Stub inicial: pendiente de construir `GroqProvider` con `GROQ_API_KEY`."""
    raise ValueError("Pendiente de implementar build_demo_provider")
