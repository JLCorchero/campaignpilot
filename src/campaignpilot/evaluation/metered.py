"""Medición de consumo y coste por llamada a los proveedores del benchmark."""

import json
import time
from typing import Any

from pydantic import BaseModel, ConfigDict

from campaignpilot.evaluation.cost import CostLedger
from campaignpilot.llm.providers import ChatRequest, ChatResponse, ProviderError


class CallRecord(BaseModel):
    """Diagnóstico serializable de una llamada facturada al proveedor."""

    model_config = ConfigDict(extra="forbid")

    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    visible_chars: int
    latency_ms: float
    cost_usd: float

    @property
    def hidden_tokens_estimate(self) -> int:
        """Estima tokens de salida no visibles, descontando el texto y las herramientas."""
        visible_tokens = (self.visible_chars + 3) // 4
        return max(0, self.tokens_out - visible_tokens)


class MeteredProvider:
    """Decorador que verifica el presupuesto y registra cada respuesta correcta.

    Se compone dentro de la caché: ``CachedProvider(MeteredProvider(provider, ledger), path)``.
    Así, los aciertos de caché no consultan el contador ni generan coste.
    """

    def __init__(self, inner: Any, ledger: CostLedger, clock=time.monotonic) -> None:
        self.inner = inner
        self.ledger = ledger
        self.clock = clock
        self.name = getattr(inner, "name", "")
        self.model = getattr(inner, "model", "")
        self.cache_extra = getattr(inner, "cache_extra", None)
        self.calls: list[CallRecord] = []

    def chat(self, request: ChatRequest) -> ChatResponse:
        """Consulta el proveedor y registra tokens, latencia y coste si tuvo éxito."""
        self.ledger.check(self.inner.name)
        started = self.clock()
        try:
            response = self.inner.chat(request)
        except ProviderError:
            raise
        elapsed_ms = max(0.0, (self.clock() - started) * 1000)
        usage = response.usage
        price_in = self.inner.price_in_usd_per_mtok
        price_out = self.inner.price_out_usd_per_mtok
        self.ledger.record(
            self.inner.name,
            usage.tokens_in,
            usage.tokens_out,
            price_in,
            price_out,
        )
        cost_usd = (usage.tokens_in * price_in + usage.tokens_out * price_out) / 1_000_000
        tool_calls_json = json.dumps(
            [call.model_dump(mode="json") for call in response.tool_calls],
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        self.calls.append(
            CallRecord(
                provider=self.inner.name,
                model=self.inner.model,
                tokens_in=usage.tokens_in,
                tokens_out=usage.tokens_out,
                visible_chars=len(response.content or "") + len(tool_calls_json),
                latency_ms=elapsed_ms,
                cost_usd=cost_usd,
            )
        )
        return response


def find_metered(provider: Any) -> MeteredProvider:
    """Recorre decoradores `.inner` hasta encontrar el contador de coste."""
    current = provider
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, MeteredProvider):
            return current
        current = getattr(current, "inner", None)
    raise ValueError("El proveedor debe incluir un MeteredProvider")
