"""Perfil de calibración de la demo (`demo_groq`) a coste 0 €."""

from collections.abc import Callable, Mapping
from typing import Any, Literal

from openai import OpenAI
from pydantic import SecretStr

from campaignpilot.agent.loop import AgentConfig, Toolkit
from campaignpilot.agent.prompts import SYNTHESIS_PROMPT, SYSTEM_PROMPT_NO_SERIES
from campaignpilot.agent.tools import TOOL_REGISTRY
from campaignpilot.evaluation.runner import BenchProfile
from campaignpilot.llm.providers import LLM_HTTP_TIMEOUT_S, GroqProvider

DEMO_PROFILES: dict[str, dict[str, Any]] = {
    "demo_groq": {
        "provider": "groq",
        "model": "openai/gpt-oss-120b",
        "reasoning_effort": "low",
        "temperature": 0.0,
    }
}

DEMO_PAID_CAP_USD = 0.0  # Stub Entrega 1
DEMO_ALLOWED_SETS = frozenset({"calibration_demo_dev", "calibration_demo_holdout"})
DEMO_ALLOWED_SYSTEMS = frozenset({"A"})
DEMO_AGENT_CONFIG = AgentConfig(max_tokens=4096, time_budget_s=900.0)
_GROQ_BASE_URL = "https://api.groq.com/openai/v1"


def validate_demo_run(
    set_name: str,
    systems: tuple[str, ...] | list[str],
    *,
    block: int | None = None,
) -> None:
    """Valida que la ejecución de demo use sets, sistema A y bloque de holdout permitidos."""
    if set_name not in DEMO_ALLOWED_SETS:
        raise ValueError(f"Set no permitido en la calibración de demo: {set_name}")
    systems_tuple = tuple(systems)
    if (
        not systems_tuple
        or len(systems_tuple) != 1
        or set(systems_tuple) != set(DEMO_ALLOWED_SYSTEMS)
    ):
        raise ValueError(f"La calibración de demo solo admite el sistema A: {systems_tuple}")
    if set_name == "calibration_demo_dev":
        if block is not None:
            raise ValueError("El set calibration_demo_dev no admite bloque")
        return
    if (
        block is None
        or isinstance(block, bool)
        or not isinstance(block, int)
        or not (0 <= block <= 3)
    ):
        raise ValueError("El set calibration_demo_holdout exige un bloque entero entre 0 y 3")


def make_demo_bench_profile(name: str = "demo_groq") -> BenchProfile:
    """Stub inicial: construye el `BenchProfile` de calibración de la demo."""
    if name == "demo_openrouter_groq":
        return BenchProfile(
            name="stub",
            model="stub",
            provider_name="groq",
            route=None,
            price_in=0.0,
            price_out=0.0,
            zero_cost=True,
        )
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


class _StubPaidProvider:
    """Stub mínimo para Entrega 1 (rojo)."""

    name = "stub_paid"
    model = "stub"
    price_in_usd_per_mtok = 0.0
    price_out_usd_per_mtok = 0.0

    def __init__(self) -> None:
        self.models_seen: set[str] = set()

    def chat(self, _req: Any) -> Any:
        from campaignpilot.llm.providers import ChatResponse, Usage

        return ChatResponse(
            content="",
            tool_calls=[],
            usage=Usage(tokens_in=0, tokens_out=0),
            provider=self.name,
            model=self.model,
        )


def build_demo_paid_provider(
    environ: Mapping[str, str],
    *,
    client_factory: Callable[[SecretStr, str], Any] | None = None,
) -> Any:
    """Stub Entrega 1: construye el proveedor de pago para calibración."""
    del environ, client_factory
    return _StubPaidProvider()


def build_demo_provider(
    environ: Mapping[str, str],
    *,
    name: str = "demo_groq",
    client_factory: Callable[[SecretStr, str], Any] | None = None,
) -> GroqProvider:
    """Construye `GroqProvider` con `GROQ_API_KEY` del entorno."""
    if name not in DEMO_PROFILES:
        raise ValueError(f"Perfil de demo desconocido: {name}")
    raw_key = environ.get("GROQ_API_KEY")
    if raw_key is None or not raw_key.strip():
        raise ValueError("Falta la clave GROQ_API_KEY en el entorno")
    api_key = SecretStr(raw_key.strip())
    if client_factory is not None:
        client = client_factory(api_key, _GROQ_BASE_URL)
    else:
        client = OpenAI(
            base_url=_GROQ_BASE_URL,
            api_key=api_key.get_secret_value(),
            timeout=LLM_HTTP_TIMEOUT_S,
            max_retries=0,
        )
    spec = DEMO_PROFILES[name]
    return GroqProvider(
        client=client,
        model=spec["model"],
        temperature=spec["temperature"],
        reasoning_effort=spec["reasoning_effort"],
    )


def build_demo_toolkit(variant: Literal["con_serie", "sin_serie"]) -> Toolkit | None:
    """Construye el `Toolkit` de ablación para la demo (`con_serie` usa el de por defecto)."""
    if variant not in ("con_serie", "sin_serie"):
        raise ValueError(f"Variante de demo desconocida: {variant}")
    if variant == "con_serie":
        return None
    registry = {name: spec for name, spec in TOOL_REGISTRY.items() if name != "get_weekly_series"}
    return Toolkit(
        registry=registry,
        system_prompt=SYSTEM_PROMPT_NO_SERIES,
        synthesis_prompt=SYNTHESIS_PROMPT,
    )
