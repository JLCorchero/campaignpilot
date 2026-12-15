"""Adaptadores y composición de proveedores LLM."""

import json
import re
from collections.abc import Callable
from typing import Any, Literal, Protocol

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field

from campaignpilot.config import Settings

LLM_HTTP_TIMEOUT_S = 30.0
DAILY_QUOTA_THRESHOLD_S = 120.0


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


class _ChatProvider(Protocol):
    """Campos comunes que necesita el adaptador de chat del SDK."""

    name: str
    model: str
    temperature: float | None
    client: Any


class ProviderError(Exception):
    """Error saneado de proveedor, sin conservar el mensaje crudo del SDK."""

    def __init__(
        self,
        provider: str,
        error_type: str,
        http_status: int | None = None,
        *,
        retry_after_s: float | None = None,
    ) -> None:
        self.provider = provider
        self.error_type = error_type
        self.http_status = http_status
        self.retry_after_s = retry_after_s
        super().__init__(f"Error de {provider}: {error_type} (HTTP {http_status})")


class ProviderOutputValidationError(ProviderError):
    """Error HTTP 400 de validación de salida del modelo en servidor."""

    def __init__(
        self,
        provider: str,
        error_type: str = "BadRequestError",
        *,
        kind: Literal["tool_call", "json_schema"] = "tool_call",
        tool_name: str | None = None,
        safe_detail: str = "",
    ) -> None:
        super().__init__(provider, error_type, 400)
        self.kind: Literal["tool_call", "json_schema"] = kind
        self.tool_name = tool_name
        self.safe_detail = safe_detail[:200]


def is_retryable(error: ProviderError) -> bool:
    """Indica si el error permite intentar el siguiente proveedor."""
    return error.http_status == 429 or (
        error.http_status is not None and 500 <= error.http_status <= 599
    )


class GroqProvider:
    """Adaptador Groq sobre el cliente compatible con OpenAI."""

    name = "groq"

    def __init__(
        self,
        client: OpenAI,
        model: str,
        temperature: float = 0.0,
        reasoning_effort: str = "low",
    ) -> None:
        self.client = client
        self.model = model
        self.temperature = temperature
        self.reasoning_effort = reasoning_effort
        self.models_seen: set[str] = set()

    @property
    def cache_extra(self) -> dict[str, Any]:
        """Parámetros efectivos de Groq que forman parte de la clave de caché."""
        return {
            "temperature": self.temperature,
            "reasoning_effort": self.reasoning_effort,
        }

    def _inspect_completion(self, completion: Any) -> None:
        """Valida que la respuesta devuelta pertenezca al modelo solicitado."""
        response_model = getattr(completion, "model", None)
        if not isinstance(response_model, str) or not response_model.strip():
            raise ProviderError(self.name, "modelo_desconocido")
        if response_model != self.model:
            raise ProviderError(self.name, "modelo_distinto")

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Envía una solicitud normalizada a Groq y sanea errores del SDK."""
        return _chat(
            self,
            req,
            reasoning_effort=True,
            inspect_completion=self._inspect_completion,
        )


class OpenRouterProvider:
    """Adaptador OpenRouter sobre el cliente compatible con OpenAI."""

    name = "openrouter"

    def __init__(self, client: OpenAI, model: str, temperature: float = 0.0) -> None:
        self.client = client
        self.model = model
        self.temperature = temperature

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Envía una solicitud normalizada a OpenRouter y sanea errores del SDK."""
        return _chat(self, req, reasoning_effort=False)


def _chat(
    provider: _ChatProvider,
    req: ChatRequest,
    *,
    reasoning_effort: bool,
    extra_body: dict[str, Any] | None = None,
    inspect_completion: Callable[[Any], None] | None = None,
) -> ChatResponse:
    """Convierte una solicitud común al formato del SDK compatible con OpenAI."""
    kwargs: dict[str, Any] = {
        "model": provider.model,
        "messages": [_message_to_sdk(message) for message in req.messages],
        "max_tokens": req.max_tokens,
    }
    if provider.temperature is not None:
        kwargs["temperature"] = provider.temperature
    if reasoning_effort:
        kwargs["reasoning_effort"] = getattr(provider, "reasoning_effort", "low")
    if extra_body is not None:
        kwargs["extra_body"] = extra_body
    if req.tools:
        kwargs["tools"] = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in req.tools
        ]
    if req.response_schema is not None:
        kwargs["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": "agent_answer",
                "strict": True,
                "schema": req.response_schema,
            },
        }

    try:
        completion = provider.client.chat.completions.create(**kwargs)
        if inspect_completion is not None:
            inspect_completion(completion)
        message = completion.choices[0].message
        tool_calls = []
        for call in message.tool_calls or []:
            raw_arguments = call.function.arguments
            try:
                arguments = json.loads(raw_arguments)
            except (json.JSONDecodeError, TypeError):
                arguments = {"__invalid_json__": str(raw_arguments)[:200]}
            if not isinstance(arguments, dict):
                arguments = {"__invalid_json__": str(raw_arguments)[:200]}
            tool_calls.append(
                ToolCall(
                    id=call.id,
                    name=call.function.name,
                    arguments=arguments,
                )
            )
        usage = completion.usage
        return ChatResponse(
            content=message.content,
            tool_calls=tool_calls,
            usage=Usage(
                tokens_in=getattr(usage, "prompt_tokens", 0) or 0,
                tokens_out=getattr(usage, "completion_tokens", 0) or 0,
            ),
            provider=provider.name,
            model=provider.model,
        )
    except ProviderError:
        raise
    except Exception as exc:
        output_validation = _classify_output_validation_error(provider.name, exc, req)
        if output_validation is not None:
            raise output_validation from None
        raise ProviderError(
            provider.name,
            type(exc).__name__,
            getattr(exc, "status_code", None),
        ) from None


def _message_to_sdk(message: ChatMessage) -> dict[str, Any]:
    """Serializa mensajes y turnos de herramientas al formato OpenAI."""
    result: dict[str, Any] = {"role": message.role}
    if message.content is not None:
        result["content"] = message.content
    if message.tool_calls:
        result["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.name,
                    "arguments": json.dumps(
                        call.arguments,
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False,
                    ),
                },
            }
            for call in message.tool_calls
        ]
    if message.tool_call_id is not None:
        result["tool_call_id"] = message.tool_call_id
    return result


def make_groq(settings: Settings) -> GroqProvider | None:
    """Construye el cliente Groq si hay una clave configurada."""
    if settings.groq_api_key is None:
        return None
    client = OpenAI(
        base_url="https://api.groq.com/openai/v1",
        api_key=settings.groq_api_key.get_secret_value(),
        timeout=LLM_HTTP_TIMEOUT_S,
        max_retries=0,
    )
    return GroqProvider(
        client=client, model=settings.groq_model, temperature=settings.llm_temperature
    )


def make_openrouter(settings: Settings) -> OpenRouterProvider | None:
    """Construye el cliente OpenRouter si hay una clave configurada."""
    if settings.openrouter_api_key is None:
        return None
    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=settings.openrouter_api_key.get_secret_value(),
        timeout=LLM_HTTP_TIMEOUT_S,
        max_retries=0,
    )
    return OpenRouterProvider(
        client=client, model=settings.openrouter_model, temperature=settings.llm_temperature
    )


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
        """Prueba proveedores en orden y registra los errores reintentables."""
        if not self.chain:
            raise ProviderError("none", "NoProviderConfigured", None)

        last_error: ProviderError | None = None
        for provider in self.chain:
            try:
                return provider.chat(req)
            except ProviderError as error:
                if not is_retryable(error):
                    raise
                self.trace.append(
                    {
                        "provider": error.provider,
                        "error_type": error.error_type,
                        "http_status": error.http_status,
                    }
                )
                last_error = error

        assert last_error is not None
        raise last_error


def build_provider_chain(
    settings: Settings,
    mode: Literal["demo", "benchmark"],
    clients: dict[str, OpenAI] | None = None,
) -> FallbackProvider:
    """Construye la cadena permitida para el modo solicitado."""
    chain: list[Provider] = []
    client_map = clients

    def provider(name: Literal["groq", "openrouter"]) -> Provider | None:
        key = getattr(settings, f"{name}_api_key")
        if key is None:
            return None
        if client_map is None:
            if name == "groq":
                return make_groq(settings)
            return make_openrouter(settings)
        client = client_map.get(name)
        if client is None:
            return None
        model = getattr(settings, f"{name}_model")
        if name == "groq":
            return GroqProvider(client, model, settings.llm_temperature)
        return OpenRouterProvider(client, model, settings.llm_temperature)

    groq = provider("groq")
    if groq is not None:
        chain.append(groq)
    if mode == "demo":
        openrouter = provider("openrouter")
        if openrouter is not None:
            chain.append(openrouter)
    return FallbackProvider(chain=chain, trace=[])


_TOOL_VALIDATION_MARKERS = (
    "tool_use_failed",
    "tool call validation failed",
    "failed to call a function",
    "failed to parse tool call arguments as json",
)
_JSON_VALIDATION_MARKERS = (
    "json_validate_failed",
    "failed to validate json",
    "tool choice is none, but model called a tool",
)
_TOOL_NAME_RE = re.compile(r"parameters for tool\s+([A-Za-z0-9_.-]+)", re.IGNORECASE)
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_SK_KEY_RE = re.compile(r"(?:sk-|gsk_)[A-Za-z0-9_-]*")
_BEARER_TOKEN_RE = re.compile(r"\bbearer\s+\S+", re.IGNORECASE)
_BEARER_WORD_RE = re.compile(r"\bbearer\b", re.IGNORECASE)
_GROQ_WORD_RE = re.compile(r"groq", re.IGNORECASE)


def _collect_error_texts(exc: Exception) -> list[str]:
    """Recoge textos del error y de `exc.body` (incluido `metadata.raw` en JSON)."""
    texts: list[str] = []

    def visit(value: Any) -> None:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return
            texts.append(stripped)
            if stripped.startswith("{") or stripped.startswith("["):
                try:
                    parsed = json.loads(stripped)
                except (json.JSONDecodeError, TypeError):
                    return
                if isinstance(parsed, (dict, list)):
                    visit(parsed)
        elif isinstance(value, dict):
            for item in value.values():
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(str(exc))
    visit(getattr(exc, "body", None))
    return texts


def _sanitize_validation_detail(texts: list[str]) -> str:
    """Extrae la parte estructural del error, elimina datos sensibles y recorta a 200."""
    chosen = ""
    for anchor in ("parameters for tool ", "errors: ["):
        for text in texts:
            idx = text.lower().find(anchor)
            if idx != -1:
                chosen = text[idx:]
                break
        if chosen:
            break
    if not chosen and texts:
        chosen = texts[0]

    sanitized = _URL_RE.sub("[url]", chosen)
    sanitized = _SK_KEY_RE.sub("[clave]", sanitized)
    sanitized = _BEARER_TOKEN_RE.sub("[credencial]", sanitized)
    sanitized = _BEARER_WORD_RE.sub("[credencial]", sanitized)
    sanitized = _GROQ_WORD_RE.sub("[proveedor]", sanitized)
    sanitized = re.sub(r"\s+", " ", sanitized).strip()
    return sanitized[:200]


def _classify_output_validation_error(
    provider_name: str,
    exc: Exception,
    req: ChatRequest,
) -> ProviderOutputValidationError | None:
    """Clasifica en lista blanca un HTTP 400 de validación de salida del modelo."""
    if getattr(exc, "status_code", None) != 400:
        return None

    texts = _collect_error_texts(exc)
    if not texts:
        return None
    lowered = [text.lower() for text in texts]

    if req.tools:
        if not any(marker in text for marker in _TOOL_VALIDATION_MARKERS for text in lowered):
            return None
        tool_name: str | None = None
        for text in texts:
            match = _TOOL_NAME_RE.search(text)
            if match:
                tool_name = match.group(1)
                break
        return ProviderOutputValidationError(
            provider_name,
            type(exc).__name__,
            kind="tool_call",
            tool_name=tool_name,
            safe_detail=_sanitize_validation_detail(texts),
        )

    if req.response_schema is not None:
        if not any(marker in text for marker in _JSON_VALIDATION_MARKERS for text in lowered):
            return None
        return ProviderOutputValidationError(
            provider_name,
            type(exc).__name__,
            kind="json_schema",
            tool_name=None,
            safe_detail=_sanitize_validation_detail(texts),
        )

    return None
