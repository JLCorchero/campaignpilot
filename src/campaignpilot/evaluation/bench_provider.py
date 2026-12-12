"""Stub del proveedor de pago para la Entrega 1 de T5.0a2."""

from collections.abc import Mapping

from pydantic import SecretStr

from campaignpilot.llm.providers import ChatRequest, ChatResponse


class BenchProvider:
    """Firma inicial del proveedor OpenRouter de ruta fijada."""

    name = "bench"

    def __init__(
        self,
        client,
        model: str,
        route: str,
        reasoning: dict | None,
        price_in_usd_per_mtok: float,
        price_out_usd_per_mtok: float,
    ) -> None:
        self.client = client
        self.model = model
        self.route = route
        self.reasoning = reasoning
        self.price_in_usd_per_mtok = price_in_usd_per_mtok
        self.price_out_usd_per_mtok = price_out_usd_per_mtok

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Devuelve una respuesta vacía como stub importable."""
        self.client.chat.completions.create()
        return ChatResponse(provider=self.name, model=self.model)


def load_eval_api_key(environ: Mapping[str, str]) -> SecretStr:
    """Firma inicial del cargador aislado de la clave de evaluación."""
    return SecretStr("")
