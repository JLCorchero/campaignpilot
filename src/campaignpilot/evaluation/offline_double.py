"""Doble offline determinista para pruebas del runner de evaluación y smoke."""

from campaignpilot.contracts import AgentAnswer, AnswerStatus
from campaignpilot.llm.providers import ChatRequest, ChatResponse, ProviderError, Usage


class OfflineBenchDouble:
    """Proveedor determinista offline que distingue tools, redactor de C y síntesis."""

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
        """Simula una llamada al proveedor y responde según el tipo de petición."""
        self.calls += 1
        if self.fail_with is not None:
            raise self.fail_with
        if self.calls <= self.fail_first:
            raise ProviderError(self.name, "RateLimitError", 429)

        if request.tools:
            content = "sin más consultas"
        elif request.response_schema is not None and "status" not in request.response_schema.get(
            "properties", {}
        ):
            content = "{}"
        else:
            content = AgentAnswer(
                status=AnswerStatus.insufficient_data,
                root_causes=[],
                claims=[],
                actions=[],
            ).model_dump_json()

        return ChatResponse(
            content=content,
            tool_calls=[],
            usage=Usage(tokens_in=100, tokens_out=10),
            provider=self.name,
            model=self.model,
        )
