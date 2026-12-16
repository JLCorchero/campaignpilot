"""Pruebas de estabilidad y privacidad de la caché LLM (T4.1)."""

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from campaignpilot.config import Settings
from campaignpilot.llm.cache import CachedProvider, cache_key
from campaignpilot.llm.providers import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    FallbackProvider,
    GroqProvider,
    ScriptedProvider,
    ToolSchema,
    Usage,
)

_ROOT = Path(__file__).resolve().parents[2]
_EXPECTED_KEY = "9e33e5727032d91caa861c8e2fc488ea6488e488ba81cab21571c9777d5a8009"


@pytest.fixture
def request_sample() -> ChatRequest:
    """Solicitud con contenido Unicode y parámetros representativos."""
    return ChatRequest(
        messages=[ChatMessage(role="user", content="¿CPA?")],
        max_tokens=123,
    )


def test_cache_key_is_fixed_and_stable_in_another_process(request_sample):
    """El JSON canónico produce la misma clave literal en otro proceso."""
    assert cache_key("groq", "modelo-test", request_sample) == _EXPECTED_KEY
    script = """
from campaignpilot.llm.cache import cache_key
from campaignpilot.llm.providers import ChatMessage, ChatRequest
req = ChatRequest(messages=[ChatMessage(role='user', content='¿CPA?')], max_tokens=123)
print(cache_key('groq', 'modelo-test', req))
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    result = subprocess.run(
        [sys.executable, "-c", script],
        check=True,
        capture_output=True,
        cwd=_ROOT,
        env=env,
        text=True,
    )
    assert result.stdout.strip() == _EXPECTED_KEY


def test_cache_key_keeps_legacy_identity_when_extra_is_none(request_sample):
    """Añadir parámetros opcionales no invalida las entradas existentes de la demo."""
    assert cache_key("groq", "modelo-test", request_sample, extra=None) == _EXPECTED_KEY


@pytest.mark.parametrize(
    "extra",
    [
        {"provider": {"order": ["route-b"], "allow_fallbacks": False}},
        {"reasoning": {"effort": "high"}},
    ],
)
def test_cache_key_includes_bench_route_and_reasoning(request_sample, extra):
    """La ruta o el razonamiento distintos producen una entrada de caché distinta."""
    baseline = {
        "provider": {"order": ["route-a"], "allow_fallbacks": False},
        "reasoning": {"effort": "low"},
    }

    assert cache_key("bench", "modelo-test", request_sample, extra=extra) != cache_key(
        "bench", "modelo-test", request_sample, extra=baseline
    )


def test_cached_provider_uses_inner_cache_extra(tmp_path, request_sample):
    """El wrapper incorpora cache_extra al separar llamadas con la misma petición."""

    class InnerProvider:
        name = "bench"
        model = "modelo-test"

        def __init__(self, route):
            self.cache_extra = {"provider": {"order": [route], "allow_fallbacks": False}}
            self.calls = 0

        def chat(self, req):
            self.calls += 1
            return ChatResponse(
                content=self.cache_extra["provider"]["order"][0],
                provider=self.name,
                model=self.model,
            )

    first_inner = InnerProvider("route-a")
    second_inner = InnerProvider("route-b")
    CachedProvider(first_inner, tmp_path).chat(request_sample)
    second_response = CachedProvider(second_inner, tmp_path).chat(request_sample)

    assert first_inner.calls == second_inner.calls == 1
    assert second_response.content == "route-b"
    assert len(list(tmp_path.glob("*.json"))) == 2


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("provider", "openrouter"),
        ("model", "otro-modelo"),
        ("messages", [ChatMessage(role="user", content="¿ROAS?")]),
        ("tools", [ToolSchema(name="x", description="x", parameters={"type": "object"})]),
        ("response_schema", {"type": "object", "properties": {"ok": {"type": "boolean"}}}),
        ("max_tokens", 124),
    ],
)
def test_cache_key_changes_when_any_identity_field_changes(request_sample, field, replacement):
    """Proveedor, modelo y cada campo de solicitud participan en la clave."""
    provider, model, req = "groq", "modelo-test", request_sample
    if field == "provider":
        provider = replacement
    elif field == "model":
        model = replacement
    else:
        req = req.model_copy(update={field: replacement})

    assert cache_key(provider, model, req) != cache_key("groq", "modelo-test", request_sample)


def test_cached_provider_reuses_response_and_never_persists_client_api_key(
    tmp_path, request_sample
):
    """Un hit evita la segunda llamada y la caché no persiste la clave del cliente real."""
    secret = "sk-campaña-falsa-no-persistir"
    settings = Settings(groq_api_key=SecretStr(secret))

    class FakeCompletions:
        def __init__(self):
            self.calls = 0

        def create(self, **kwargs):
            self.calls += 1
            return SimpleNamespace(
                model="modelo-test",
                choices=[
                    SimpleNamespace(message=SimpleNamespace(content="CPA estable", tool_calls=None))
                ],
                usage=SimpleNamespace(prompt_tokens=11, completion_tokens=7),
            )

    class FakeClient:
        def __init__(self, api_key):
            self.api_key = api_key
            self.chat = SimpleNamespace(completions=FakeCompletions())

    client = FakeClient(settings.groq_api_key.get_secret_value())
    inner = GroqProvider(client, "modelo-test")
    cached = CachedProvider(inner, tmp_path)

    first = cached.chat(request_sample)
    second = cached.chat(request_sample)

    assert client.api_key == secret
    assert client.chat.completions.calls == 1
    assert first == second
    assert first.content == "CPA estable"
    assert first.provider == "groq"
    assert first.model == "modelo-test"
    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert len(files) == 1
    assert secret.encode() not in files[0].read_bytes()


def test_cached_provider_rejects_fallback_provider(tmp_path):
    """La caché rechaza la cadena sin identidad de modelo y explica el motivo en español."""
    inner = FallbackProvider([], [])

    with pytest.raises(ValueError) as error:
        CachedProvider(inner, tmp_path)

    assert "proveedor" in str(error.value).casefold()


def test_cached_provider_rejects_empty_model(tmp_path):
    """La caché exige identidad de modelo no vacía y comunica el error en español."""
    inner = ScriptedProvider([])
    inner.model = ""

    with pytest.raises(ValueError) as error:
        CachedProvider(inner, tmp_path)

    assert "modelo" in str(error.value).casefold()


def test_cached_provider_separates_same_request_for_different_models(tmp_path, request_sample):
    """Dos modelos con la misma petición generan dos entradas de caché independientes."""
    response = ChatResponse(
        content="CPA estable",
        usage=Usage(tokens_in=11, tokens_out=7),
        provider="groq",
        model="modelo-test",
    )
    first_inner = ScriptedProvider([response])
    first_inner.model = "modelo-a"
    second_inner = ScriptedProvider([response])
    second_inner.model = "modelo-b"
    first_cached = CachedProvider(first_inner, tmp_path)
    second_cached = CachedProvider(second_inner, tmp_path)

    first_cached.chat(request_sample)
    second_cached.chat(request_sample)

    assert len(first_inner.requests) == len(second_inner.requests) == 1
    assert len(list(tmp_path.glob("*.json"))) == 2


def test_t56a_ca4_cached_provider_defaults_scope_to_none_and_keeps_legacy_key(
    tmp_path, request_sample
):
    """T5.6a CA-4: `scope` por defecto es `None` y conserva la clave literal de la demo."""
    response = ChatResponse(content="ok", provider="groq", model="modelo-test")
    inner = ScriptedProvider([response])
    # La clave literal de la demo se calculó con proveedor «groq» y modelo «modelo-test».
    inner.name = "groq"
    inner.model = "modelo-test"
    cached = CachedProvider(inner, tmp_path)

    assert getattr(cached, "scope", "MISSING") is None
    cached.chat(request_sample)
    assert (tmp_path / f"{_EXPECTED_KEY}.json").is_file()


def test_t56a_ca4_cached_provider_separates_entries_when_scope_is_set(tmp_path, request_sample):
    """T5.6a CA-4: un `scope` distinto evita compartir caché para la misma petición."""
    responses = [
        ChatResponse(content="r1", provider="groq", model="modelo-test"),
        ChatResponse(content="r2", provider="groq", model="modelo-test"),
    ]
    inner = ScriptedProvider(responses)
    cached = CachedProvider(inner, tmp_path)

    cached.scope = "sc_001"
    first = cached.chat(request_sample)
    cached.scope = "sc_002"
    second = cached.chat(request_sample)

    assert len(inner.requests) == 2
    assert first.content == "r1"
    assert second.content == "r2"
    assert len(list(tmp_path.glob("*.json"))) == 2


def test_t56a_ca4_restoring_scope_to_none_uses_legacy_key(tmp_path, request_sample):
    """T5.6a CA-4: al restaurar `scope=None`, se vuelve a usar la clave legacy sin scope."""
    responses = [
        ChatResponse(content="scoped", provider="groq", model="modelo-test"),
        ChatResponse(content="legacy", provider="groq", model="modelo-test"),
    ]
    inner = ScriptedProvider(responses)
    inner.name = "groq"
    inner.model = "modelo-test"
    cached = CachedProvider(inner, tmp_path)

    cached.scope = "sc_001"
    cached.chat(request_sample)
    cached.scope = None
    second = cached.chat(request_sample)

    assert len(inner.requests) == 2
    assert second.content == "legacy"
    assert (tmp_path / f"{_EXPECTED_KEY}.json").is_file()
