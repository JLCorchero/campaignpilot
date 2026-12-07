"""Pruebas de estabilidad y privacidad de la caché LLM (T4.1)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import SecretStr

from campaignpilot.config import Settings
from campaignpilot.llm.cache import CachedProvider, cache_key
from campaignpilot.llm.providers import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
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


def test_cached_provider_reuses_response_and_never_persists_api_key(tmp_path, request_sample):
    """Un hit evita la segunda llamada y el fichero no conserva secretos de Settings."""
    secret = "sk-campaña-falsa-no-persistir"
    settings = Settings(groq_api_key=SecretStr(secret))
    response = ChatResponse(
        content="CPA estable",
        usage=Usage(tokens_in=11, tokens_out=7),
        provider="groq",
        model="modelo-test",
    )
    inner = ScriptedProvider([response, response])
    cached = CachedProvider(inner, tmp_path)

    first = cached.chat(request_sample)
    second = cached.chat(request_sample)

    assert first == second == response
    assert len(inner.requests) == 1
    files = list(tmp_path.iterdir())
    assert len(files) == 1
    assert secret.encode() not in files[0].read_bytes()
    assert settings.groq_api_key.get_secret_value() == secret
