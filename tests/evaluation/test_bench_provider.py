"""Pruebas del proveedor de evaluación de pago (T5.0a2)."""

from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from campaignpilot.evaluation.bench_provider import BenchProvider, load_eval_api_key
from campaignpilot.llm.providers import (
    ChatMessage,
    ChatRequest,
    ProviderError,
    ToolCall,
    Usage,
)


class FakeCompletions:
    """Cliente local que registra los parámetros y devuelve una respuesta controlada."""

    def __init__(self, provider="route-a") -> None:
        self.provider = provider
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            provider=self.provider,
            choices=[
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
            usage=SimpleNamespace(prompt_tokens=17, completion_tokens=5),
        )


class FakeClient:
    """Forma mínima del cliente compatible con OpenAI."""

    def __init__(self, provider="route-a") -> None:
        self.completions = FakeCompletions(provider)
        self.chat = SimpleNamespace(completions=self.completions)


@pytest.fixture
def request_sample() -> ChatRequest:
    """Solicitud suficientemente rica para comprobar la normalización."""
    return ChatRequest(
        messages=[ChatMessage(role="user", content="¿Por qué subió el CPA?")],
        max_tokens=256,
    )


def test_bench_provider_sends_fixed_route_temperature_and_reasoning(request_sample):
    """La llamada fija temperatura y ruta sin fallback y conserva reasoning."""
    client = FakeClient()
    reasoning = {"effort": "low"}
    provider = BenchProvider(client, "openai/gpt-oss-120b", "route-a", reasoning, 0.33, 0.71)

    response = provider.chat(request_sample)

    kwargs = client.completions.calls[0]
    assert kwargs.get("temperature") == 0
    assert kwargs.get("extra_body") == {
        "provider": {"order": ["route-a"], "allow_fallbacks": False},
        "reasoning": reasoning,
    }
    assert response.content == "CPA estable"
    assert response.provider == "bench"
    assert response.model == "openai/gpt-oss-120b"
    assert response.usage == Usage(tokens_in=17, tokens_out=5)
    assert response.tool_calls == [
        ToolCall(id="call-1", name="compare_periods", arguments={"metric": "cpa"})
    ]


def test_bench_provider_omits_reasoning_when_not_configured(request_sample):
    """Sin configuración de razonamiento, no se envía el campo al SDK."""
    client = FakeClient()
    provider = BenchProvider(client, "modelo", "route-a", None, 0.1, 0.2)

    provider.chat(request_sample)

    kwargs = client.completions.calls[0]
    assert kwargs.get("extra_body") == {
        "provider": {"order": ["route-a"], "allow_fallbacks": False}
    }


@pytest.mark.parametrize(
    ("origin", "should_raise"),
    [("route-a", False), ("route-b", True), (None, True), ("ROUTE-A", False)],
)
def test_bench_provider_checks_response_origin(request_sample, origin, should_raise):
    """Solo acepta el origen fijado; la comparación de nombres no distingue mayúsculas."""
    provider = BenchProvider(FakeClient(origin), "modelo", "route-a", None, 0.1, 0.2)

    if should_raise:
        with pytest.raises(ProviderError) as error:
            provider.chat(request_sample)
        expected = "origen_desconocido" if origin is None else "origen_distinto"
        assert error.value.error_type == expected
    else:
        assert provider.chat(request_sample).content == "CPA estable"


@pytest.mark.parametrize("environ", [{}, {"EVAL_LLM_API_KEY": ""}, {"eval_llm_api_key": "  "}])
def test_load_eval_api_key_rejects_missing_or_empty_value(environ):
    """Una clave ausente o vacía se rechaza con un mensaje no sensible en español."""
    with pytest.raises(ValueError) as error:
        load_eval_api_key(environ)
    assert "clave" in str(error.value).casefold()


@pytest.mark.parametrize("name", ["EVAL_LLM_API_KEY", "eval_llm_api_key", "Eval_Llm_Api_Key"])
def test_load_eval_api_key_returns_secret_without_disclosing_it(name):
    """La clave se devuelve como secreto y no aparece en su representación."""
    secret = "sk-evaluacion-no-imprimir"

    loaded = load_eval_api_key({name: secret})

    assert isinstance(loaded, SecretStr)
    assert loaded.get_secret_value() == secret
    assert secret not in repr(loaded)


@pytest.mark.parametrize(
    ("route", "reasoning"),
    [("route-a", None), ("route-b", None), ("route-a", {"effort": "low"})],
)
def test_bench_provider_cache_extra_separates_route_and_reasoning(route, reasoning):
    """La identidad de caché incluye la ruta y el razonamiento (ADR-006 §1)."""
    provider = BenchProvider(FakeClient(), "modelo", route, reasoning, 0.1, 0.2)
    baseline = BenchProvider(FakeClient(), "modelo", "route-a", None, 0.1, 0.2)

    assert provider.cache_extra["provider"] == {"order": [route], "allow_fallbacks": False}
    assert provider.cache_extra.get("reasoning") == reasoning
    if (route, reasoning) != ("route-a", None):
        assert provider.cache_extra != baseline.cache_extra


def test_bench_provider_errors_never_leak_the_secret(request_sample):
    """Un error del SDK se normaliza sin exponer la clave usada en el cliente."""
    secret = "sk-evaluacion-no-imprimir"

    class FailingClient(FakeClient):
        def __init__(self) -> None:
            super().__init__()

            def boom(**kwargs):
                raise RuntimeError(f"fallo con clave {secret}")

            self.chat = SimpleNamespace(completions=SimpleNamespace(create=boom))

    provider = BenchProvider(FailingClient(), "modelo", "route-a", None, 0.1, 0.2)
    with pytest.raises(ProviderError) as error:
        provider.chat(request_sample)
    assert secret not in str(error.value)
    assert secret not in repr(error.value)
