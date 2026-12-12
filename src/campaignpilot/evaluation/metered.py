"""Stub inicial del proveedor medido para la Entrega 1 de T5.0b."""

import time
from typing import Any

from pydantic import BaseModel, ConfigDict


class CallRecord(BaseModel):
    """Diagnóstico serializable de una llamada al proveedor."""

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
        """Estimación de salida no visible; lógica completa pendiente de la Entrega 2."""
        return 0


class MeteredProvider:
    """Decorador mínimo; la delegación y el registro se implementarán en la etapa verde."""

    def __init__(self, inner: Any, ledger: Any, clock=time.monotonic) -> None:
        self.inner = inner
        self.ledger = ledger
        self.clock = clock
        self.name = getattr(inner, "name", "")
        self.model = getattr(inner, "model", "")
        self.cache_extra = getattr(inner, "cache_extra", None)
        self.calls: list[CallRecord] = []

    def chat(self, request: Any) -> Any:
        """Delega sin medir todavía para que los tests fallen por las aserciones del contrato."""
        return self.inner.chat(request)
