"""Pruebas de `GroqProvider` (`cache_extra`, `completion.model`) y `PacedProvider` (T6.2, CA-4)."""

from types import SimpleNamespace

import pytest

from campaignpilot.llm.cache import CachedProvider
from campaignpilot.llm.pacing import PacedProvider
from campaignpilot.llm.providers import (
    ChatMessage,
    ChatRequest,
    GroqProvider,
    ProviderError,
    is_retryable,
)


class _FakeCompletions:
    def __init__(self, *, returned_model: str | None = "openai/gpt-oss-120b") -> None:
        self.returned_model = returned_model
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        payload: dict = {
            "choices": [
                SimpleNamespace(
                    message=SimpleNamespace(content="CPA estable", tool_calls=None),
                )
            ],
            "usage": SimpleNamespace(prompt_tokens=10, completion_tokens=5),
        }
        if self.returned_model is not None:
            payload["model"] = self.returned_model
        return SimpleNamespace(**payload)


class _FakeClient:
    def __init__(self, *, returned_model: str | None = "openai/gpt-oss-120b") -> None:
        self.completions = _FakeCompletions(returned_model=returned_model)
        self.chat = SimpleNamespace(completions=self.completions)


def _sample_request() -> ChatRequest:
    return ChatRequest(
        messages=[ChatMessage(role="user", content="¿Por qué subió el CPA?")],
        max_tokens=128,
    )


def test_groq_provider_cache_extra_changes_cache_key_with_temperature_and_reasoning(tmp_path):
    """CA-4: `GroqProvider.cache_extra` incluye `temperature` y `reasoning_effort`."""
    client = _FakeClient()
    req = _sample_request()

    p_low = GroqProvider(client, "openai/gpt-oss-120b", temperature=0.0, reasoning_effort="low")
    p_med = GroqProvider(client, "openai/gpt-oss-120b", temperature=0.0, reasoning_effort="medium")
    p_temp = GroqProvider(client, "openai/gpt-oss-120b", temperature=0.2, reasoning_effort="low")

    assert p_low.cache_extra == {"temperature": 0.0, "reasoning_effort": "low"}
    assert p_med.cache_extra == {"temperature": 0.0, "reasoning_effort": "medium"}
    assert p_temp.cache_extra == {"temperature": 0.2, "reasoning_effort": "low"}

    CachedProvider(p_low, tmp_path).chat(req)
    CachedProvider(p_med, tmp_path).chat(req)
    CachedProvider(p_temp, tmp_path).chat(req)

    assert len(client.completions.calls) == 3
    assert len(list(tmp_path.glob("*.json"))) == 3


def test_paced_provider_propagates_cache_extra_into_cached_provider(tmp_path):
    """CA-4: `CachedProvider(PacedProvider(GroqProvider))` usa `cache_extra` del interno."""
    client = _FakeClient()
    req = _sample_request()

    p_low = PacedProvider(
        GroqProvider(client, "openai/gpt-oss-120b", temperature=0.0, reasoning_effort="low"),
        min_interval_s=0.0,
    )
    p_med = PacedProvider(
        GroqProvider(client, "openai/gpt-oss-120b", temperature=0.0, reasoning_effort="medium"),
        min_interval_s=0.0,
    )

    CachedProvider(p_low, tmp_path).chat(req)
    CachedProvider(p_med, tmp_path).chat(req)

    assert len(client.completions.calls) == 2
    assert len(list(tmp_path.glob("*.json"))) == 2


@pytest.mark.parametrize("returned_model", ["llama-3.3-70b-versatile", "", None])
def test_groq_provider_rejects_mismatched_or_missing_model_without_caching(
    tmp_path, returned_model
):
    """CA-4 (frontera negativa): `completion.model` distinto o ausente falla sin cachear."""
    raw_secret = f"DATO_CRUDO_SECRETO_{returned_model}"
    client = _FakeClient(returned_model=returned_model)
    client.completions.create_orig = client.completions.create

    def _create_with_raw(**kwargs):
        resp = client.completions.create_orig(**kwargs)
        resp.choices[0].message.content = raw_secret
        return resp

    client.completions.create = _create_with_raw
    provider = GroqProvider(client, "openai/gpt-oss-120b")
    cached = CachedProvider(provider, tmp_path)

    with pytest.raises(ProviderError) as exc_info:
        cached.chat(_sample_request())

    assert is_retryable(exc_info.value) is False
    assert raw_secret not in str(exc_info.value)
    assert list(tmp_path.glob("*.json")) == []
