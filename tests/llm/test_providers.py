"""Pruebas de adaptadores, composición y errores de proveedores (T4.1)."""

import json
from math import isfinite
from types import SimpleNamespace

import pytest
from openai import OpenAI
from pydantic import SecretStr

from campaignpilot.config import Settings
from campaignpilot.llm.providers import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    FallbackProvider,
    GroqProvider,
    OpenRouterProvider,
    ProviderError,
    ToolCall,
    ToolSchema,
    Usage,
    build_provider_chain,
    is_retryable,
    make_groq,
    make_openrouter,
)


class FakeSDKError(Exception):
    """Excepción con forma mínima de un error del SDK."""

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


class FakeCompletions:
    """Captura argumentos de create y devuelve una respuesta tipo SDK."""

    def __init__(self, response=None, error=None):
        self.response = response or SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=None,
                        tool_calls=[
                            SimpleNamespace(
                                id="call-1",
                                function=SimpleNamespace(
                                    name="read_metric", arguments='{"metric":"cpa"}'
                                ),
                            )
                        ],
                    )
                )
            ],
            usage=SimpleNamespace(prompt_tokens=13, completion_tokens=5),
        )
        self.error = error
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error is not None:
            raise self.error
        return self.response


class FakeClient:
    """Cliente compatible con el punto de entrada usado por los adaptadores."""

    def __init__(self, response=None, error=None):
        self.completions = FakeCompletions(response=response, error=error)
        self.chat = SimpleNamespace(completions=self.completions)


_BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}


def make_request(*, tools=None, response_schema=None):
    return ChatRequest(
        messages=[ChatMessage(role="user", content="Analiza el CPA")],
        tools=tools,
        response_schema=response_schema,
        max_tokens=321,
    )


@pytest.mark.parametrize(
    ("provider_type", "name", "reasoning_expected"),
    [
        (GroqProvider, "groq", True),
        (OpenRouterProvider, "openrouter", False),
    ],
)
def test_provider_maps_tools_schema_usage_and_tool_calls(provider_type, name, reasoning_expected):
    """La solicitud y respuesta se traducen sin perder argumentos ni uso."""
    client = FakeClient()
    provider = provider_type(client, "modelo-test")
    req = make_request(
        tools=[
            ToolSchema(name="read_metric", description="Lee métrica", parameters={"type": "object"})
        ],
        response_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}},
    )

    result = provider.chat(req)
    sent = client.completions.kwargs

    assert sent is not None
    assert sent["model"] == "modelo-test"
    assert sent["messages"][0]["role"] == "user"
    assert sent["messages"][0]["content"] == "Analiza el CPA"
    assert sent["temperature"] == 0
    assert sent["max_tokens"] == 321
    assert sent["tools"][0]["function"]["name"] == "read_metric"
    assert sent["response_format"]["json_schema"]["strict"] is True
    assert (sent.get("reasoning_effort") == "low") is reasoning_expected
    assert result.provider == name
    assert result.tool_calls[0].arguments == {"metric": "cpa"}
    assert result.usage == Usage(tokens_in=13, tokens_out=5)


@pytest.mark.parametrize(
    ("factory", "key_name", "model_name", "default_model"),
    [
        (make_groq, "groq_api_key", "groq_model", "openai/gpt-oss-120b"),
        (
            make_openrouter,
            "openrouter_api_key",
            "openrouter_model",
            "nvidia/nemotron-3.5-super-vl:free",
        ),
    ],
)
def test_factories_disable_retries_set_finite_timeout_and_use_settings_defaults(
    factory, key_name, model_name, default_model
):
    """Las fábricas configuran el SDK real, sin reintentos y con timeout acotado."""
    key = "sk-falso-factory"
    settings = Settings(**{key_name: SecretStr(key)})

    provider = factory(settings)

    assert provider is not None
    assert provider.model == default_model
    assert isinstance(provider.client, OpenAI)
    assert provider.client.api_key == key
    assert provider.client.max_retries == 0
    assert str(provider.client.base_url).rstrip("/") == _BASE_URLS[provider.name]
    timeout = provider.client.timeout
    # El SDK guarda un float si se pasa un número, o un httpx.Timeout; ambos deben valer 30 s.
    if isinstance(timeout, int | float):
        assert timeout == 30.0
    else:
        assert timeout.read == timeout.write == timeout.pool == 30.0
        assert isfinite(timeout.connect) and 0 < timeout.connect <= 30.0

    custom = "modelo-configurado"
    provider = factory(settings.model_copy(update={model_name: custom}))
    assert provider.model == custom


@pytest.mark.parametrize("mode", ["demo", "benchmark"])
def test_no_provider_without_configured_key(mode):
    """Ningún proveedor se incorpora sin su clave, en ambos modos."""
    chain = build_provider_chain(Settings(), mode, clients={})
    assert chain.chain == []


def test_benchmark_uses_only_groq_and_demo_orders_available_providers():
    """Benchmark fija Groq; demo conserva orden Groq y luego OpenRouter."""
    groq = object()
    openrouter = object()
    settings = Settings(
        groq_api_key=SecretStr("groq-falso"),
        openrouter_api_key=SecretStr("openrouter-falso"),
    )

    demo = build_provider_chain(settings, "demo", clients={"groq": groq, "openrouter": openrouter})
    benchmark = build_provider_chain(
        settings, "benchmark", clients={"groq": groq, "openrouter": openrouter}
    )

    assert [provider.name for provider in demo.chain] == ["groq", "openrouter"]
    assert [provider.name for provider in benchmark.chain] == ["groq"]


@pytest.mark.parametrize("status", [429, 500, 503])
def test_retryable_demo_error_falls_through_and_is_traced(status):
    """Los errores de cuota y servidor pasan al respaldo con traza saneada."""
    trace = []

    class FailingProvider:
        name = "groq"
        model = "m1"

        def chat(self, req):
            raise ProviderError("groq", "RateLimitError", status)

    response = ChatResponse(content="respuesta", provider="openrouter", model="m2")

    class WorkingProvider:
        name = "openrouter"
        model = "m2"

        def chat(self, req):
            return response

    chain = FallbackProvider([FailingProvider(), WorkingProvider()], trace)

    result = chain.chat(make_request())

    assert result == response
    assert trace == [{"provider": "groq", "error_type": "RateLimitError", "http_status": status}]


def test_non_retryable_demo_error_does_not_fall_through():
    """Un error 400 se propaga y no se consulta el respaldo."""
    second_calls = []

    class FailingProvider:
        name = "groq"
        model = "m1"

        def chat(self, req):
            raise ProviderError("groq", "BadRequestError", 400)

    class WorkingProvider:
        name = "openrouter"
        model = "m2"

        def chat(self, req):
            second_calls.append(req)
            return ChatResponse(content="no debe usarse", provider=self.name, model=self.model)

    chain = FallbackProvider([FailingProvider(), WorkingProvider()], [])
    with pytest.raises(ProviderError) as error:
        chain.chat(make_request())

    assert error.value.http_status == 400
    assert second_calls == []


@pytest.mark.parametrize("status", [429, 500])
def test_benchmark_error_is_not_retried(status):
    """En benchmark el error del proveedor único se propaga sin fallback."""
    calls = []

    class FailingProvider:
        name = "groq"
        model = "m1"

        def chat(self, req):
            calls.append(req)
            raise ProviderError("groq", "ServerError", status)

    provider = FailingProvider()
    chain = FallbackProvider([provider], [])
    with pytest.raises(ProviderError) as error:
        chain.chat(make_request())

    assert error.value.http_status == status
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("status", "expected"), [(429, True), (500, True), (599, True), (400, False), (None, False)]
)
def test_retryability_is_exactly_rate_limit_or_server_error(status, expected):
    """La política incluye 429 y 5xx, pero no otros estados ni ausencia de código."""
    error = ProviderError("groq", "SDKError", status)
    assert is_retryable(error) is expected


def test_sdk_error_does_not_leak_raw_secret_message():
    """El adaptador no expone el texto original de una excepción del SDK."""
    secret = "sk-secreto"
    provider = GroqProvider(FakeClient(error=FakeSDKError(f"falló {secret}", 429)), "m")

    with pytest.raises(ProviderError) as error:
        provider.chat(make_request())

    assert secret not in str(error.value)
    assert error.value.error_type == "FakeSDKError"
    assert error.value.http_status == 429


@pytest.mark.parametrize("provider_type", [GroqProvider, OpenRouterProvider])
def test_provider_maps_tool_turn_messages_and_omits_response_format(provider_type):
    """Los turnos assistant/tool viajan en formato OpenAI y sin esquema no hay response_format."""
    text_response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="hecho", tool_calls=None))],
        usage=SimpleNamespace(prompt_tokens=3, completion_tokens=2),
    )
    client = FakeClient(response=text_response)
    req = ChatRequest(
        messages=[
            ChatMessage(role="system", content="Eres un analista"),
            ChatMessage(role="user", content="¿CPA?"),
            ChatMessage(
                role="assistant",
                tool_calls=[ToolCall(id="c1", name="read_metric", arguments={"metric": "cpa"})],
            ),
            ChatMessage(role="tool", content='{"value": 1}', tool_call_id="c1"),
        ],
        max_tokens=50,
    )

    result = provider_type(client, "m").chat(req)
    sent = client.completions.kwargs

    assert "response_format" not in sent
    assert "tools" not in sent or not sent["tools"]
    assistant = sent["messages"][2]
    assert assistant["role"] == "assistant"
    call = assistant["tool_calls"][0]
    assert call["id"] == "c1"
    assert call["type"] == "function"
    assert call["function"]["name"] == "read_metric"
    assert json.loads(call["function"]["arguments"]) == {"metric": "cpa"}
    assert sent["messages"][3] == {"role": "tool", "content": '{"value": 1}', "tool_call_id": "c1"}
    assert result.content == "hecho"
    assert result.tool_calls == []


@pytest.mark.parametrize(
    "raw_arguments",
    [
        '{"entity":"cmp_06", "period":',
        "[]",
        "null",
        "42",
        '"texto"',
        '"' + "x" * 250 + '"',
    ],
)
def test_malformed_or_non_object_tool_arguments_are_returned_as_invalid_json_data(raw_arguments):
    """JSON inválido o válido pero no-objeto vuelve al bucle como dato de error."""
    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=None,
                    tool_calls=[
                        SimpleNamespace(
                            id="call-invalid-json",
                            function=SimpleNamespace(name="get_metrics", arguments=raw_arguments),
                        )
                    ],
                )
            )
        ],
        usage=SimpleNamespace(prompt_tokens=3, completion_tokens=1),
    )
    provider = GroqProvider(FakeClient(response=response), "modelo-test")
    try:
        result = provider.chat(make_request())
    except ProviderError:
        result = None

    assert result is not None, "el JSON inválido debe volver como datos de error para el bucle"
    assert result.tool_calls[0].arguments == {"__invalid_json__": raw_arguments[:200]}


def test_benchmark_without_groq_key_has_no_provider_even_with_openrouter():
    """El benchmark nunca sustituye Groq por OpenRouter."""
    settings = Settings(openrouter_api_key=SecretStr("openrouter-falso"))
    chain = build_provider_chain(settings, "benchmark", clients={"openrouter": object()})
    assert chain.chain == []


def test_demo_raises_last_error_when_every_provider_fails():
    """Si todos fallan con errores reintentables, se propaga el último y la traza tiene ambos."""
    trace = []

    def failing(name, status):
        class _P:
            model = "m"

            def chat(self, req):
                raise ProviderError(name, "ServerError", status)

        p = _P()
        p.name = name
        return p

    chain = FallbackProvider([failing("groq", 429), failing("openrouter", 503)], trace)
    with pytest.raises(ProviderError) as error:
        chain.chat(make_request())

    assert error.value.provider == "openrouter"
    assert [t["provider"] for t in trace] == ["groq", "openrouter"]


# --- T4.9b: la temperatura sale de Settings, no de un literal ---


@pytest.mark.parametrize("factory", ["groq", "openrouter"])
def test_t49b_proveedor_envia_la_temperatura_con_la_que_se_construye(factory):
    """El proveedor envía su `temperature`; 0.25 solo prueba el paso (Settings exige 0)."""
    from campaignpilot.llm.providers import GroqProvider, OpenRouterProvider

    cls = GroqProvider if factory == "groq" else OpenRouterProvider
    client = _T49bClient()
    cls(client, "modelo-test", temperature=0.25).chat(
        ChatRequest(messages=[ChatMessage(role="user", content="hola")], max_tokens=16)
    )
    assert client.sent["temperature"] == 0.25


@pytest.mark.parametrize("factory", [make_groq, make_openrouter])
def test_t49b_fabricas_pasan_la_temperatura_de_settings(factory):
    settings = Settings(_env_file=None, groq_api_key="gsk_falsa", openrouter_api_key="sk-or-falsa")
    assert factory(settings).temperature == settings.llm_temperature == 0.0


class _T49bClient:
    """Cliente falso que guarda los argumentos enviados al SDK."""

    def __init__(self):
        from types import SimpleNamespace

        self.sent = {}

        def create(**kwargs):
            self.sent = kwargs
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="ok", tool_calls=None))],
                usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1),
            )

        self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))
