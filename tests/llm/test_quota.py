"""Pruebas de extracción de cabeceras de tasa y detección de cuota diaria (CA-1, CA-2)."""

from types import SimpleNamespace

import pytest

from campaignpilot.llm.providers import (
    DAILY_QUOTA_THRESHOLD_S,
    ChatMessage,
    ChatRequest,
    GroqProvider,
    OpenRouterProvider,
    ProviderError,
    is_retryable,
)


def _sample_request() -> ChatRequest:
    return ChatRequest(
        messages=[ChatMessage(role="user", content="¿Por qué subió el CPA?")],
        max_tokens=128,
    )


def _make_rate_limit_error(
    headers: dict[str, str] | None,
    *,
    raw_secret: str = "SECRET_RAW_SDK_TEXT_gsk_12345",
    include_response: bool = True,
) -> Exception:
    class RateLimitError(Exception):
        def __init__(self) -> None:
            super().__init__(raw_secret)
            self.status_code = 429
            self.response = SimpleNamespace(headers=headers) if include_response else None

    return RateLimitError()


class _FailingClient:
    def __init__(self, exc: Exception) -> None:
        self._exc = exc
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._raise),
        )

    def _raise(self, **_kwargs):
        raise self._exc


@pytest.mark.parametrize(
    ("headers", "include_response", "expected_retry_after"),
    [
        ({"retry-after": "7"}, True, 7.0),
        ({"retry-after": "0"}, True, 0.0),
        ({"retry-after": "12.5"}, True, 12.5),
        ({"retry-after": "abc"}, True, None),
        ({"retry-after": "-5"}, True, None),
        ({"retry-after": "-0.1"}, True, None),
        ({"retry-after": "inf"}, True, None),
        ({"retry-after": "-inf"}, True, None),
        ({"retry-after": "nan"}, True, None),
        ({"x-ratelimit-remaining-requests": "5", "x-ratelimit-reset-requests": "45s"}, True, None),
        ({}, True, None),
        (None, False, None),
    ],
)
def test_ca1_extracts_sanitized_retry_after_without_raw_sdk_text(
    headers, include_response, expected_retry_after
):
    """CA-1: extrae `retry-after` saneado (finito >= 0) y nunca filtra el texto crudo del SDK."""
    raw_secret = "SECRET_RAW_SDK_TEXT_gsk_12345"
    exc = _make_rate_limit_error(headers, raw_secret=raw_secret, include_response=include_response)
    provider = GroqProvider(_FailingClient(exc), "openai/gpt-oss-120b")

    with pytest.raises(ProviderError) as exc_info:
        provider.chat(_sample_request())

    err = exc_info.value
    assert err.http_status == 429
    assert err.retry_after_s == expected_retry_after
    assert raw_secret not in str(err)
    assert raw_secret not in repr(err)
    assert is_retryable(err) is True


@pytest.mark.parametrize(
    ("headers", "expected_error_type"),
    [
        # Frontera exacta en retry-after: 120.0 no es cuota diaria; 120.5 y 864 sí.
        ({"retry-after": "120.0"}, "RateLimitError"),
        ({"retry-after": "120.5"}, "cuota_diaria"),
        ({"retry-after": "864"}, "cuota_diaria"),
        # remaining == 0 con reset > 120.0 o ausente/inválido -> cuota_diaria.
        (
            {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "24h0m0s"},
            "cuota_diaria",
        ),
        (
            {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "14m24s"},
            "cuota_diaria",
        ),
        (
            {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "120.5s"},
            "cuota_diaria",
        ),
        (
            {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "invalid"},
            "cuota_diaria",
        ),
        ({"x-ratelimit-remaining-requests": "0"}, "cuota_diaria"),
        # remaining == 0 con reset <= 120.0 -> transitorio.
        (
            {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "30s"},
            "RateLimitError",
        ),
        (
            {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "120s"},
            "RateLimitError",
        ),
        (
            {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "1.5s"},
            "RateLimitError",
        ),
        # remaining > 0 con retry-after > 120.0 -> cuota_diaria.
        ({"x-ratelimit-remaining-requests": "5", "retry-after": "864"}, "cuota_diaria"),
        # remaining > 0 con reset largo pero sin retry-after > 120 -> transitorio.
        (
            {"x-ratelimit-remaining-requests": "5", "x-ratelimit-reset-requests": "24h0m0s"},
            "RateLimitError",
        ),
        # remaining no numérico se ignora; sin retry-after > 120 -> transitorio.
        (
            {"x-ratelimit-remaining-requests": "abc", "x-ratelimit-reset-requests": "24h0m0s"},
            "RateLimitError",
        ),
    ],
)
def test_ca2_daily_quota_threshold_classification(headers, expected_error_type):
    """CA-2: frontera de `DAILY_QUOTA_THRESHOLD_S` (120.0 s) y combinación de cabeceras."""
    assert DAILY_QUOTA_THRESHOLD_S == 120.0
    exc = _make_rate_limit_error(headers)
    provider = GroqProvider(_FailingClient(exc), "openai/gpt-oss-120b")

    with pytest.raises(ProviderError) as exc_info:
        provider.chat(_sample_request())

    assert exc_info.value.http_status == 429
    assert exc_info.value.error_type == expected_error_type


def test_ca1_openrouter_also_classifies_daily_quota_429():
    """CA-1: otros proveedores OpenAI-compatibles (`OpenRouterProvider`) también clasifican 429."""
    exc = _make_rate_limit_error({"retry-after": "864"})
    provider = OpenRouterProvider(_FailingClient(exc), "openai/gpt-oss-120b")

    with pytest.raises(ProviderError) as exc_info:
        provider.chat(_sample_request())

    assert exc_info.value.error_type == "cuota_diaria"
    assert exc_info.value.http_status == 429
    assert exc_info.value.retry_after_s == 864.0
