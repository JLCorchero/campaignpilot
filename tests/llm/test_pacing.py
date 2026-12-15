"""Pruebas unitarias de `PacedProvider` (T6.2, CA-4 y CA-5)."""

import pytest

from campaignpilot.llm.pacing import PacedProvider
from campaignpilot.llm.providers import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    ProviderError,
)


def _sample_request() -> ChatRequest:
    return ChatRequest(
        messages=[ChatMessage(role="user", content="¿Por qué subió el CPA?")],
        max_tokens=128,
    )


def _sample_response(content: str = "ok") -> ChatResponse:
    return ChatResponse(content=content, provider="groq", model="openai/gpt-oss-120b")


class _StubProvider:
    name = "groq"
    model = "openai/gpt-oss-120b"

    def __init__(self, outcomes, *, cache_extra=None):
        self._outcomes = list(outcomes)
        self._cache_extra = cache_extra
        self.calls = 0

    @property
    def cache_extra(self):
        return self._cache_extra

    def chat(self, req: ChatRequest) -> ChatResponse:
        self.calls += 1
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class _FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def test_paced_provider_forwards_metadata_and_cache_extra():
    """CA-4: `PacedProvider` propaga `name`, `model` y `cache_extra` del proveedor interno."""
    extra = {"temperature": 0.0, "reasoning_effort": "low"}
    inner = _StubProvider([_sample_response()], cache_extra=extra)
    paced = PacedProvider(inner)

    assert paced.name == "groq"
    assert paced.model == "openai/gpt-oss-120b"
    assert paced.cache_extra == extra


def test_paced_provider_waits_exact_min_interval_between_calls():
    """CA-5: espera exactamente `min_interval_s` menos el tiempo transcurrido entre llamadas."""
    clock = _FakeClock(start=100.0)
    inner = _StubProvider([_sample_response("1"), _sample_response("2"), _sample_response("3")])
    paced = PacedProvider(inner, min_interval_s=8.0, sleep=clock.sleep, clock=clock)

    paced.chat(_sample_request())
    clock.now += 3.0
    paced.chat(_sample_request())
    # Frontera negativa: si ya pasaron >= min_interval_s, no duerme.
    clock.now += 8.0
    paced.chat(_sample_request())

    assert clock.sleeps == [pytest.approx(5.0)]


def test_paced_provider_retries_429_up_to_max_waits_and_fails_on_next():
    """CA-5: ante 429 reintenta hasta `max_waits` con `cooldown_s` y al siguiente lanza error."""
    clock = _FakeClock(start=100.0)
    err_429 = ProviderError("groq", "RateLimitError", 429)
    inner = _StubProvider(
        [err_429, err_429, _sample_response("recuperado")],
    )
    paced = PacedProvider(
        inner, min_interval_s=0.0, cooldown_s=65.0, max_waits=2, sleep=clock.sleep, clock=clock
    )

    response = paced.chat(_sample_request())
    assert response.content == "recuperado"
    assert inner.calls == 3
    assert clock.sleeps == [pytest.approx(65.0), pytest.approx(65.0)]

    # Frontera negativa: max_waits + 1 errores 429 seguidos -> lanza en el intento max_waits + 1.
    clock_fail = _FakeClock(start=200.0)
    inner_fail = _StubProvider([err_429, err_429, err_429])
    paced_fail = PacedProvider(
        inner_fail,
        min_interval_s=0.0,
        cooldown_s=65.0,
        max_waits=2,
        sleep=clock_fail.sleep,
        clock=clock_fail,
    )

    with pytest.raises(ProviderError) as exc_info:
        paced_fail.chat(_sample_request())
    assert exc_info.value.http_status == 429
    assert inner_fail.calls == 3
    assert clock_fail.sleeps == [pytest.approx(65.0), pytest.approx(65.0)]


@pytest.mark.parametrize("status", [400, 500, None])
def test_paced_provider_propagates_non_429_without_retry(status):
    """CA-5 (frontera negativa): cualquier error distinto de 429 se propaga sin reintento."""
    clock = _FakeClock(start=100.0)
    inner = _StubProvider([ProviderError("groq", "ServerError", status), _sample_response()])
    paced = PacedProvider(
        inner, min_interval_s=0.0, cooldown_s=65.0, max_waits=3, sleep=clock.sleep, clock=clock
    )

    with pytest.raises(ProviderError) as exc_info:
        paced.chat(_sample_request())

    assert exc_info.value.http_status == status
    assert inner.calls == 1
    assert clock.sleeps == []
