"""Adaptadores y composición de proveedores LLM."""

from typing import Any, Literal, Protocol

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field

from campaignpilot.config import Settings


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ToolCall(_Model):
    """Llamada a una herramienta emitida por el modelo."""

    id: str
    name: str
    arguments: dict[str, Any]


class Usage(_Model):
    """Consumo de tokens informado por el proveedor."""

    tokens_in: int = 0
    tokens_out: int = 0


class ChatMessage(_Model):
    """Mensaje compatible con un turno de chat y sus herramientas."""

    role: str
    content: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None


class ToolSchema(_Model):
    """Definición JSON de una herramienta disponible para el modelo."""

    name: str
    description: str
    parameters: dict[str, Any]


class ChatRequest(_Model):
    """Solicitud común independiente del SDK del proveedor."""

    messages: list[ChatMessage]
    tools: list[ToolSchema] | None = None
    response_schema: dict[str, Any] | None = None
    max_tokens: int


class ChatResponse(_Model):
    """Respuesta normalizada de un proveedor."""

    content: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)
    provider: str
    model: str


class Provider(Protocol):
    """Contrato común de proveedor."""

    name: str
    model: str

    def chat(self, req: ChatRequest) -> ChatResponse: ...


class ProviderError(Exception):
    """Error saneado de proveedor, sin conservar el mensaje crudo del SDK."""

    def __init__(self, provider: str, error_type: str, http_status: int | None = None) -> None:
        self.provider = provider
        self.error_type = error_type
        self.http_status = http_status
        super().__init__(f"Error de {provider}: {error_type} (HTTP {http_status})")


def is_retryable(error: ProviderError) -> bool:
    """Indica si el error permite intentar el siguiente proveedor."""
    return False


class GroqProvider:
    """Adaptador Groq sobre el cliente compatible con OpenAI."""

    name = "groq"

    def __init__(self, client: OpenAI, model: str) -> None:
        self.client = client
        self.model = model

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Envía una solicitud normalizada a Groq (stub de Entrega 1)."""
        return ChatResponse(provider=self.name, model=self.model)


class OpenRouterProvider:
    """Adaptador OpenRouter sobre el cliente compatible con OpenAI."""

    name = "openrouter"

    def __init__(self, client: OpenAI, model: str) -> None:
        self.client = client
        self.model = model

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Envía una solicitud normalizada a OpenRouter (stub de Entrega 1)."""
        return ChatResponse(provider=self.name, model=self.model)


def make_groq(settings: Settings) -> GroqProvider | None:
    """Construye el cliente Groq si hay una clave configurada."""
    if settings.groq_api_key is None:
        return None
    client = OpenAI(api_key=settings.groq_api_key.get_secret_value(), max_retries=0)
    return GroqProvider(client=client, model=settings.groq_model)


def make_openrouter(settings: Settings) -> OpenRouterProvider | None:
    """Construye el cliente OpenRouter si hay una clave configurada."""
    if settings.openrouter_api_key is None:
        return None
    client = OpenAI(api_key=settings.openrouter_api_key.get_secret_value(), max_retries=0)
    return OpenRouterProvider(client=client, model=settings.openrouter_model)


class ScriptedProvider:
    """Proveedor de respuestas fijas para pruebas y ejecución offline."""

    def __init__(self, script: list[ChatResponse]) -> None:
        self.name = "scripted"
        self.model = "scripted-model"
        self.script = list(script)
        self.requests: list[ChatRequest] = []

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Devuelve la respuesta siguiente del guion."""
        self.requests.append(req)
        if not self.script:
            raise RuntimeError("Se agotó el guion de respuestas")
        return self.script.pop(0)


class FallbackProvider:
    """Cadena ordenada de proveedores con registro de cambios."""

    def __init__(self, chain: list[Provider], trace: list[dict[str, Any]]) -> None:
        self.chain = chain
        self.trace = trace
        self.name = "fallback"
        self.model = ""

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Prueba la cadena (stub de Entrega 1)."""
        return ChatResponse(provider=self.name, model=self.model)


def build_provider_chain(
    settings: Settings,
    mode: Literal["demo", "benchmark"],
    clients: dict[str, OpenAI] | None = None,
) -> FallbackProvider:
    """Construye la cadena permitida para el modo solicitado."""
    del settings, mode, clients
    return FallbackProvider(chain=[], trace=[])
