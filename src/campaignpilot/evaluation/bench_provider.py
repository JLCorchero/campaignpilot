"""Proveedor OpenRouter de evaluación con ruta fijada."""

from collections.abc import Mapping
from typing import Any

from pydantic import SecretStr

from campaignpilot.llm.providers import ChatRequest, ChatResponse, ProviderError, _chat


class BenchProvider:
    """Proveedor OpenRouter de pago que nunca permite fallback de ruta."""

    name = "bench"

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
        """Identidad adicional de caché propia de la ruta de evaluación."""
        extra: dict[str, Any] = {"provider": {"order": [self.route], "allow_fallbacks": False}}
        if self.reasoning is not None:
            extra["reasoning"] = self.reasoning
        return extra

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Envía la solicitud por la ruta fijada y valida el origen devuelto."""
        extra_body = {"provider": self.cache_extra["provider"]}
        if self.reasoning is not None:
            extra_body["reasoning"] = self.reasoning

        def inspect_completion(completion: Any) -> None:
            origin = getattr(completion, "provider", None)
            if not isinstance(origin, str) or not origin.strip():
                raise ProviderError(self.name, "origen_desconocido")
            if origin.casefold() != self.route.casefold():
                raise ProviderError(self.name, "origen_distinto")

        return _chat(
            self,
            req,
            reasoning_effort=False,
            extra_body=extra_body,
            inspect_completion=inspect_completion,
        )


def load_eval_api_key(environ: Mapping[str, str]) -> SecretStr:
    """Lee la clave de evaluación sin exponerla en errores ni representaciones."""
    value = next(
        (value for name, value in environ.items() if name.casefold() == "eval_llm_api_key"),
        None,
    )
    if value is None or not value.strip():
        raise ValueError("Falta la clave de evaluación")
    return SecretStr(value)
