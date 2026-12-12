"""Proveedores de evaluación con ruta fija y claves aisladas de la demo."""

from collections.abc import Mapping
from typing import Any

from openai import OpenAI
from pydantic import SecretStr

from campaignpilot.llm.providers import ChatRequest, ChatResponse, ProviderError, _chat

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
        return {
            "temperature": 0.0,
            "provider": {"order": [self.route], "allow_fallbacks": False},
            **({"reasoning": self.reasoning} if self.reasoning is not None else {}),
        }

    def _inspect_completion(self, completion: Any) -> None:
        response_provider = getattr(completion, "provider", None)
        if not isinstance(response_provider, str) or not response_provider.strip():
            raise _provider_error("origen_desconocido")
        if response_provider.casefold() != self.route.casefold():
            raise _provider_error("origen_distinto")

    def chat(self, req: ChatRequest) -> ChatResponse:
        return _chat(
            self,
            req,
            reasoning_effort=False,
            extra_body={
                "provider": {"order": [self.route], "allow_fallbacks": False},
                **({"reasoning": self.reasoning} if self.reasoning is not None else {}),
            },
            inspect_completion=self._inspect_completion,
        )


def _provider_error(error_type: str) -> ProviderError:
    """Construye un error de proveedor sin incluir la respuesta cruda."""
    return ProviderError("bench_openrouter", error_type)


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
        return {
            "temperature": None,
            **({"thinking": self.thinking} if self.thinking is not None else {}),
        }

    def _inspect_completion(self, completion: Any) -> None:
        response_model = getattr(completion, "model", None)
        if not isinstance(response_model, str) or not response_model.strip():
            raise ProviderError(self.name, "modelo_desconocido")

    def chat(self, req: ChatRequest) -> ChatResponse:
        return _chat(
            self,
            req,
            reasoning_effort=False,
            extra_body={"thinking": self.thinking} if self.thinking is not None else None,
            inspect_completion=self._inspect_completion,
        )


def make_eval_client(api_key: SecretStr, base_url: str, timeout_s: float = 120.0) -> OpenAI:
    """Crea un cliente de evaluación sin reintentos implícitos."""
    if timeout_s <= 0:
        raise ValueError("El timeout de evaluación debe ser mayor que cero")
    return OpenAI(
        api_key=api_key.get_secret_value(),
        base_url=base_url,
        timeout=timeout_s,
        max_retries=0,
    )


def load_eval_api_key(environ: Mapping[str, str], env_var: str) -> SecretStr:
    """Lee una de las claves de evaluación aprobadas sin revelar su valor."""
    allowed = {"EVAL_ANTHROPIC_API_KEY", "EVAL_OPENROUTER_API_KEY"}
    if env_var not in allowed:
        raise ValueError(f"Variable de clave de evaluación no permitida: {env_var}")
    value = environ.get(env_var)
    if value is None or not value.strip():
        raise ValueError(f"Falta la clave de evaluación {env_var}")
    return SecretStr(value.strip())
