"""Pruebas del envío condicional de temperatura en el adaptador común."""

from types import SimpleNamespace

import pytest

from campaignpilot.llm.providers import ChatMessage, ChatRequest, _chat


class _RecordingClient:
    def __init__(self) -> None:
        self.kwargs: dict | None = None

        def create(**kwargs):
            self.kwargs = kwargs
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="ok", tool_calls=None))],
                usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1),
            )

        self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))


class _Provider:
    name = "bench_test"
    model = "modelo-test"

    def __init__(self, temperature: float | None) -> None:
        self.temperature = temperature
        self.client = _RecordingClient()


@pytest.mark.parametrize("temperature", [None, 0.0])
def test_chat_omits_temperature_and_top_p_only_for_none(temperature):
    provider = _Provider(temperature)
    request = ChatRequest(messages=[ChatMessage(role="user", content="hola")], max_tokens=8)

    _chat(provider, request, reasoning_effort=False)

    assert provider.client.kwargs is not None
    if temperature is None:
        assert "temperature" not in provider.client.kwargs
        assert "top_p" not in provider.client.kwargs
    else:
        assert provider.client.kwargs["temperature"] == 0.0
        assert "top_p" not in provider.client.kwargs
