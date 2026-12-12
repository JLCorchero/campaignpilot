"""Stubs de los proveedores directos de evaluación para T5.0a3 (Entrega 1)."""

from collections.abc import Mapping
from typing import Any

from openai import OpenAI
from pydantic import SecretStr

from campaignpilot.llm.providers import ChatRequest, ChatResponse, _chat

ANTHROPIC_BASE_URL = "https://api.anthropic.com/v1/"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


class OpenRouterBenchProvider:
    """Stub del proveedor de evaluación de OpenRouter."""

    name = "bench_openrouter"

    def __init__(
        self,
        client: Any,
        model: str,
        route: str,
        reasoning: dict[str, Any] | None,
        price_in_usd_per_mtok: float,
        price_out_usd_per_mtok: float,
    ) -> None:
        self.client = client
        self.model = model
        self.route = route
        self.reasoning = reasoning
        self.price_in_usd_per_mtok = price_in_usd_per_mtok
        self.price_out_usd_per_mtok = price_out_usd_per_mtok
        self.temperature = 0.0

    @property
    def cache_extra(self) -> dict[str, Any]:
        return {}

    def chat(self, req: ChatRequest) -> ChatResponse:
        return _chat(
            self,
            req,
            reasoning_effort=False,
            extra_body={
                "provider": {"order": [self.route], "allow_fallbacks": False},
                **({"reasoning": self.reasoning} if self.reasoning is not None else {}),
            },
        )


class AnthropicBenchProvider:
    """Stub del proveedor de evaluación directo de Anthropic."""

    name = "bench_anthropic"

    def __init__(
        self,
        client: Any,
        model: str,
        thinking: dict[str, Any] | None,
        price_in_usd_per_mtok: float,
        price_out_usd_per_mtok: float,
    ) -> None:
        self.client = client
        self.model = model
        self.thinking = thinking
        self.price_in_usd_per_mtok = price_in_usd_per_mtok
        self.price_out_usd_per_mtok = price_out_usd_per_mtok
        self.temperature = None

    @property
    def cache_extra(self) -> dict[str, Any]:
        return {}

    def chat(self, req: ChatRequest) -> ChatResponse:
        return _chat(
            self,
            req,
            reasoning_effort=False,
            extra_body={"thinking": self.thinking} if self.thinking is not None else None,
        )


def make_eval_client(api_key: SecretStr, base_url: str, timeout_s: float = 120.0) -> OpenAI:
    """Stub de la fábrica de cliente; todavía no crea el SDK."""
    return None  # type: ignore[return-value]


def load_eval_api_key(environ: Mapping[str, str], env_var: str) -> SecretStr:
    """Stub de lectura de la clave permitida para un proveedor concreto."""
    return SecretStr("")
