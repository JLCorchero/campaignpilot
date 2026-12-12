"""Pruebas de los proveedores directos de evaluación (T5.0a3)."""

from types import SimpleNamespace

import pytest
from openai import OpenAI
from pydantic import SecretStr

from campaignpilot.evaluation import bench_provider as bench_provider_module
from campaignpilot.evaluation.bench_provider import (
    ANTHROPIC_BASE_URL,
    OPENROUTER_BASE_URL,
    AnthropicBenchProvider,
    OpenRouterBenchProvider,
    load_eval_api_key,
    make_eval_client,
)
from campaignpilot.llm.providers import ChatMessage, ChatRequest, ProviderError, ToolCall, Usage


class FakeCompletions:
    """Cliente local que registra parámetros y devuelve una respuesta controlada."""

    def __init__(self, *, provider="route-a", model="modelo-respuesta") -> None:
        self.provider = provider
        self.model = model
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        completion = {
            "choices": [
                {
                    "message": {
                        "content": "CPA estable",
                        "tool_calls": [
                            {
                                "id": "call-1",
                                "function": {
                                    "name": "compare_periods",
                                    "arguments": '{"metric":"cpa"}',
                                },
                            }
                        ],
                    }
                }
            ],
            "usage": {"prompt_tokens": 17, "completion_tokens": 5},
        }
        if self.provider is not ...:
            completion["provider"] = self.provider
        if self.model is not ...:
            completion["model"] = self.model
        return SimpleNamespace(
            **{
                **completion,
                "choices": [
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content="CPA estable",
                            tool_calls=[
                                SimpleNamespace(
                                    id="call-1",
                                    function=SimpleNamespace(
                                        name="compare_periods", arguments='{"metric":"cpa"}'
                                    ),
                                )
                            ],
                        )
                    )
                ],
                "usage": SimpleNamespace(prompt_tokens=17, completion_tokens=5),
            }
        )


class FakeClient:
    """Forma mínima del cliente compatible con OpenAI."""

    def __init__(self, *, provider="route-a", model="modelo-respuesta") -> None:
        self.completions = FakeCompletions(provider=provider, model=model)
        self.chat = SimpleNamespace(completions=self.completions)


@pytest.fixture
def request_sample() -> ChatRequest:
    """Solicitud suficientemente rica para comprobar la normalización."""
    return ChatRequest(
        messages=[ChatMessage(role="user", content="¿Por qué subió el CPA?")],
        max_tokens=256,
    )


def test_openrouter_provider_sends_fixed_route_temperature_and_reasoning(request_sample):
    """OpenRouter fija temperatura, ruta sin fallback y razonamiento."""
    client = FakeClient()
    reasoning = {"effort": "low"}
    provider = OpenRouterBenchProvider(
        client, "openai/gpt-oss-120b", "route-a", reasoning, 0.33, 0.71
    )

    response = provider.chat(request_sample)

    kwargs = client.completions.calls[0]
    assert kwargs.get("temperature") == 0.0
    assert kwargs.get("extra_body") == {
        "provider": {"order": ["route-a"], "allow_fallbacks": False},
        "reasoning": reasoning,
    }
    assert response.content == "CPA estable"
    assert response.provider == "bench_openrouter"
    assert response.model == "openai/gpt-oss-120b"
    assert response.usage == Usage(tokens_in=17, tokens_out=5)
    assert response.tool_calls == [
        ToolCall(id="call-1", name="compare_periods", arguments={"metric": "cpa"})
    ]


def test_openrouter_provider_omits_reasoning_when_not_configured(request_sample):
    """Sin configuración de razonamiento, no se envía el campo al SDK."""
    client = FakeClient()
    provider = OpenRouterBenchProvider(client, "modelo", "route-a", None, 0.1, 0.2)

    provider.chat(request_sample)

    assert client.completions.calls[0].get("extra_body") == {
        "provider": {"order": ["route-a"], "allow_fallbacks": False}
    }


@pytest.mark.parametrize(
    ("origin", "should_raise"),
    [("route-a", False), ("route-b", True), (None, True), ("ROUTE-A", False)],
)
def test_openrouter_provider_checks_response_origin(request_sample, origin, should_raise):
    """Solo acepta el origen fijado; la comparación de nombres no distingue mayúsculas."""
    provider = OpenRouterBenchProvider(
        FakeClient(provider=origin), "modelo", "route-a", None, 0.1, 0.2
    )

    if should_raise:
        with pytest.raises(ProviderError) as error:
            provider.chat(request_sample)
        expected = "origen_desconocido" if origin is None else "origen_distinto"
        assert error.value.error_type == expected
    else:
        assert provider.chat(request_sample).content == "CPA estable"


def test_anthropic_provider_sends_only_optional_thinking(request_sample):
    """Anthropic no fija ruta ni reasoning; thinking se añade solo si se configuró."""
    thinking = {"type": "enabled", "budget_tokens": 1024}
    client = FakeClient()
    provider = AnthropicBenchProvider(client, "claude-haiku-5-5", thinking, 0.1, 0.5)

    response = provider.chat(request_sample)

    assert client.completions.calls[0].get("extra_body") == {"thinking": thinking}
    assert "provider" not in client.completions.calls[0].get("extra_body", {})
    assert "reasoning" not in client.completions.calls[0].get("extra_body", {})
    assert response.provider == "bench_anthropic"
    assert response.model == "claude-haiku-5-5"


def test_anthropic_provider_omits_extra_body_without_thinking(request_sample):
    """Sin thinking configurado no se envía extra_body."""
    client = FakeClient()
    provider = AnthropicBenchProvider(client, "claude-opus-5-5", None, 4.0, 20.0)

    provider.chat(request_sample)

    assert "extra_body" not in client.completions.calls[0]


def test_anthropic_provider_cache_identity_includes_temperature_and_thinking():
    """La caché distingue temperatura nula y cada configuración de thinking."""
    client = FakeClient()
    thinking_a = {"type": "enabled", "budget_tokens": 1024}
    thinking_b = {"type": "enabled", "budget_tokens": 2048}
    first = AnthropicBenchProvider(client, "modelo", thinking_a, 0.1, 0.5)
    changed = AnthropicBenchProvider(client, "modelo", thinking_b, 0.1, 0.5)
    without_thinking = AnthropicBenchProvider(client, "modelo", None, 0.1, 0.5)

    assert first.cache_extra.get("temperature", "missing") is None
    assert first.cache_extra["thinking"] == thinking_a
    assert first.cache_extra != changed.cache_extra
    assert "thinking" not in without_thinking.cache_extra


@pytest.mark.parametrize("model", [None, "", "  ", ...])
def test_anthropic_provider_rejects_missing_or_empty_completion_model(request_sample, model):
    """La respuesta directa de Anthropic debe identificar un modelo no vacío."""
    provider = AnthropicBenchProvider(FakeClient(model=model), "claude-haiku-5-5", None, 0.1, 0.5)

    with pytest.raises(ProviderError) as error:
        provider.chat(request_sample)

    assert error.value.error_type == "modelo_desconocido"


def test_anthropic_provider_does_not_require_completion_provider(request_sample):
    """La API directa puede no devolver el atributo provider."""
    provider = AnthropicBenchProvider(FakeClient(provider=...), "claude-haiku-5-5", None, 0.1, 0.5)

    assert provider.chat(request_sample).content == "CPA estable"


def test_anthropic_cache_extra_tracks_temperature_even_without_thinking():
    provider = AnthropicBenchProvider(FakeClient(), "modelo", None, 0.1, 0.5)

    assert provider.cache_extra == {"temperature": None}


def test_openrouter_cache_extra_includes_temperature_and_route():
    provider = OpenRouterBenchProvider(FakeClient(), "modelo", "route-a", None, 0.33, 0.71)

    assert provider.cache_extra == {
        "temperature": 0.0,
        "provider": {"order": ["route-a"], "allow_fallbacks": False},
    }


def test_legacy_bench_provider_name_is_not_exported():
    assert not hasattr(bench_provider_module, "BenchProvider")


@pytest.mark.parametrize(
    ("base_url", "expected"),
    [
        (ANTHROPIC_BASE_URL, "https://api.anthropic.com/v1/"),
        (OPENROUTER_BASE_URL, "https://openrouter.ai/api/v1"),
    ],
)
def test_make_eval_client_uses_base_url_timeout_and_disables_retries(base_url, expected):
    """La fábrica configura un SDK real sin iniciar ninguna llamada de red."""
    client = make_eval_client(SecretStr("sk-clave-falsa"), base_url, timeout_s=93.0)

    assert isinstance(client, OpenAI)
    # El SDK normaliza la URL con barra final; se compara sin ella.
    assert str(client.base_url).rstrip("/") == expected.rstrip("/")
    assert client.timeout == 93.0
    assert client.max_retries == 0
    client.close()


@pytest.mark.parametrize("timeout_s", [0.0, -0.01])
def test_make_eval_client_rejects_nonpositive_timeout(timeout_s):
    with pytest.raises(ValueError):
        make_eval_client(SecretStr("sk-clave-falsa"), OPENROUTER_BASE_URL, timeout_s)


def test_make_eval_client_defaults_to_120_seconds():
    client = make_eval_client(SecretStr("sk-clave-falsa"), OPENROUTER_BASE_URL)

    assert isinstance(client, OpenAI)
    assert client.timeout == 120.0
    client.close()


def test_eval_provider_urls_are_fixed():
    assert ANTHROPIC_BASE_URL == "https://api.anthropic.com/v1/"
    assert OPENROUTER_BASE_URL == "https://openrouter.ai/api/v1"


@pytest.mark.parametrize(
    ("env_var", "environ"),
    [
        ("EVAL_ANTHROPIC_API_KEY", {"EVAL_ANTHROPIC_API_KEY": "sk-anthropic"}),
        ("EVAL_OPENROUTER_API_KEY", {"EVAL_OPENROUTER_API_KEY": "sk-openrouter"}),
    ],
)
def test_load_eval_api_key_accepts_only_the_named_key(env_var, environ):
    loaded = load_eval_api_key(environ, env_var)

    assert isinstance(loaded, SecretStr)
    assert loaded.get_secret_value() == environ[env_var]
    assert environ[env_var] not in repr(loaded)


@pytest.mark.parametrize(
    "env_var",
    ["EVAL_LLM_API_KEY", "eval_anthropic_api_key", "Eval_OpenRouter_Api_Key", "OTHER_KEY"],
)
def test_load_eval_api_key_rejects_unapproved_or_mis_cased_name(env_var):
    secret = "sk-no-imprimir"
    with pytest.raises(ValueError) as error:
        load_eval_api_key({env_var: "sk-no-usar"}, env_var)
    assert secret not in str(error.value)
    assert secret not in repr(error.value)


def test_load_eval_api_key_rejects_a_different_allowed_variable():
    with pytest.raises(ValueError):
        load_eval_api_key({"EVAL_OPENROUTER_API_KEY": "sk-openrouter"}, "EVAL_ANTHROPIC_API_KEY")


@pytest.mark.parametrize(
    ("env_var", "environ"),
    [
        ("EVAL_ANTHROPIC_API_KEY", {}),
        ("EVAL_ANTHROPIC_API_KEY", {"EVAL_ANTHROPIC_API_KEY": "  "}),
        ("EVAL_OPENROUTER_API_KEY", {"EVAL_OPENROUTER_API_KEY": ""}),
    ],
)
def test_load_eval_api_key_rejects_absent_or_empty_without_leaking_value(env_var, environ):
    secret = "sk-no-imprimir"
    with pytest.raises(ValueError) as error:
        load_eval_api_key(environ, env_var)
    assert env_var in str(error.value) or "clave" in str(error.value).casefold()
    assert secret not in str(error.value)
