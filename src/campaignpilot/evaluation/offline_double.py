"""Doble offline determinista para pruebas del runner de evaluación y smoke."""

from campaignpilot.llm.providers import ChatRequest, ChatResponse, ProviderError, Usage


class OfflineBenchDouble:
    """Stub inicial del doble offline (Entrega 1: rojo)."""

    name = "offline_double"
    model = "offline-model"
    price_in_usd_per_mtok = 1.0
    price_out_usd_per_mtok = 2.0

    def __init__(
        self,
        *,
        fail_first: int = 0,
        fail_with: ProviderError | None = None,
    ) -> None:
        self.fail_first = fail_first
        self.fail_with = fail_with
        self.calls = 0

    def chat(self, request: ChatRequest) -> ChatResponse:
        """Devuelve una respuesta mínima de stub para fallar por aserción en rojo."""
        del request
        return ChatResponse(
            content="",
            tool_calls=[],
            usage=Usage(tokens_in=0, tokens_out=0),
            provider=self.name,
            model=self.model,
        )
