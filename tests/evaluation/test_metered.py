"""Pruebas del proveedor medido del canario T5.0b (Entrega 1: rojo)."""

from pathlib import Path
from typing import ClassVar

import pytest
from pydantic import ValidationError

from campaignpilot.evaluation.cost import BudgetExceededError, CostLedger
from campaignpilot.evaluation.metered import CallRecord, MeteredProvider
from campaignpilot.llm.cache import CachedProvider, cache_key
from campaignpilot.llm.providers import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    ProviderError,
    ToolCall,
    Usage,
)


class FakeProvider:
    """Proveedor local con coste conocido y contador de llamadas."""

    name = "bench_anthropic"
    model = "claude-haiku-5-5"
    price_in_usd_per_mtok = 0.10
    price_out_usd_per_mtok = 0.50
    cache_extra: ClassVar[dict] = {"temperature": None}

    def __init__(self, response=None, error=None):
        self.response = response or ChatResponse(
            content="CPA",
            provider=self.name,
            model=self.model,
            usage=Usage(tokens_in=100, tokens_out=8),
        )
        self.error = error
        self.calls = 0

    def chat(self, request):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.response


@pytest.fixture
def request_sample() -> ChatRequest:
    return ChatRequest(
        messages=[ChatMessage(role="user", content="¿Por qué subió el CPA?")], max_tokens=64
    )


def _ledger(tmp_path: Path, *, cap: float = 10.0) -> CostLedger:
    return CostLedger(
        tmp_path / "cost.json",
        {"bench_anthropic": cap},
        global_cap_usd=cap,
    )


def test_metered_provider_preserves_cache_identity_of_inner_provider(request_sample, tmp_path):
    """Envolverlo no cambia nombre, modelo, extras ni la clave de caché."""
    inner = FakeProvider()
    metered = MeteredProvider(inner, _ledger(tmp_path))

    assert metered.name == inner.name
    assert metered.model == inner.model
    assert metered.cache_extra == inner.cache_extra
    assert cache_key(inner.name, inner.model, request_sample, inner.cache_extra) == cache_key(
        metered.name, metered.model, request_sample, metered.cache_extra
    )


def test_metered_provider_checks_budget_before_calling_inner(request_sample, tmp_path):
    """Al alcanzar exactamente el corte, propaga el tope sin consumir otra llamada."""
    ledger = _ledger(tmp_path, cap=1.0)
    ledger.record("bench_anthropic", 800_000, 0, 1.0, 0.0)
    inner = FakeProvider()
    provider = MeteredProvider(inner, ledger)

    with pytest.raises(BudgetExceededError):
        provider.chat(request_sample)

    assert inner.calls == 0


def test_metered_provider_records_usage_and_cost_after_success(request_sample, tmp_path):
    """Registra tokens y coste con los precios del proveedor tras una respuesta válida."""
    inner = FakeProvider()
    ledger = _ledger(tmp_path)
    provider = MeteredProvider(inner, ledger)

    response = provider.chat(request_sample)

    expected_cost = (100 * 0.10 + 8 * 0.50) / 1_000_000
    assert response == inner.response
    assert ledger.spent_by_provider[inner.name] == pytest.approx(expected_cost)
    assert len(provider.calls) == 1
    assert provider.calls[0].tokens_in == 100
    assert provider.calls[0].tokens_out == 8
    assert provider.calls[0].cost_usd == pytest.approx(expected_cost)


def test_metered_provider_does_not_record_provider_errors(request_sample, tmp_path):
    """El error original se propaga y no añade consumo al contador ni al diagnóstico."""
    error = ProviderError("bench_anthropic", "timeout", 504)
    inner = FakeProvider(error=error)
    ledger = _ledger(tmp_path)
    provider = MeteredProvider(inner, ledger)

    with pytest.raises(ProviderError) as caught:
        provider.chat(request_sample)

    assert caught.value is error
    assert ledger.spent_usd == 0
    assert provider.calls == []


def test_cached_provider_is_outside_metered_provider_and_cache_hit_has_no_cost(
    request_sample, tmp_path
):
    """La composición prescrita cachea antes de medir y el acierto no factura."""
    inner = FakeProvider()
    ledger = _ledger(tmp_path)
    metered = MeteredProvider(inner, ledger)
    cached = CachedProvider(metered, tmp_path / "cache")

    first = cached.chat(request_sample)
    spend_after_miss = ledger.spent_usd
    records_after_miss = len(metered.calls)
    second = cached.chat(request_sample)

    assert first == second
    assert inner.calls == 1
    assert records_after_miss == 1
    assert len(metered.calls) == records_after_miss
    assert ledger.spent_usd == spend_after_miss


def test_call_record_estimates_hidden_tokens_from_visible_content_and_tool_json():
    """La estimación usa contenido más JSON canónico de tool calls y techo por cuatro."""
    visible_tool_json = '[{"arguments":{"metric":"cpa"},"id":"call-1","name":"get_metrics"}]'
    visible_chars = len("CPA estable") + len(visible_tool_json)
    record = CallRecord(
        provider="bench_anthropic",
        model="claude-haiku-5-5",
        tokens_in=17,
        tokens_out=20,
        visible_chars=visible_chars,
        latency_ms=12.5,
        cost_usd=0.000001,
    )

    assert record.hidden_tokens_estimate == max(0, 20 - (visible_chars + 3) // 4)


def test_metered_provider_counts_content_and_serialized_tool_calls(request_sample, tmp_path):
    """La longitud visible incorpora el contenido y el JSON de cada llamada a herramienta."""
    tool_call = ToolCall(id="call-1", name="get_metrics", arguments={"metric": "cpa"})
    response = ChatResponse(
        content="CPA estable",
        tool_calls=[tool_call],
        provider="bench_anthropic",
        model="claude-haiku-5-5",
        usage=Usage(tokens_in=17, tokens_out=20),
    )
    inner = FakeProvider(response=response)
    provider = MeteredProvider(inner, _ledger(tmp_path))
    expected_tool_json = '[{"arguments":{"metric":"cpa"},"id":"call-1","name":"get_metrics"}]'

    provider.chat(request_sample)

    assert len(provider.calls) == 1
    assert provider.calls[0].visible_chars == len("CPA estable") + len(expected_tool_json)


def test_call_record_zero_visible_chars_counts_all_output_as_hidden():
    """El borde de salida sin caracteres visibles evita una estimación negativa."""
    record = CallRecord(
        provider="bench_openrouter",
        model="openai/gpt-oss-120b",
        tokens_in=0,
        tokens_out=3,
        visible_chars=0,
        latency_ms=0.0,
        cost_usd=0.0,
    )

    assert record.hidden_tokens_estimate == 3


def test_call_record_forbids_unknown_serialized_fields():
    """El diagnóstico no acepta campos fuera del contrato serializable."""
    with pytest.raises(ValidationError):
        CallRecord(
            provider="bench_anthropic",
            model="claude-haiku-5-5",
            tokens_in=0,
            tokens_out=0,
            visible_chars=0,
            latency_ms=0.0,
            cost_usd=0.0,
            extra_field="no permitido",
        )


def test_metered_provider_uses_injected_clock_for_call_latency(request_sample, tmp_path):
    """El reloj inyectado permite medir latencia sin dormir ni consultar la red."""
    moments = iter([4.0, 4.025])
    provider = MeteredProvider(FakeProvider(), _ledger(tmp_path), clock=lambda: next(moments))

    provider.chat(request_sample)

    assert len(provider.calls) == 1
    assert provider.calls[0].latency_ms == pytest.approx(25.0)
