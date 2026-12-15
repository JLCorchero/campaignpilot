"""Control de ritmo explícito para proveedores con cuota por minuto/día."""

import time
from collections.abc import Callable
from typing import Any

from campaignpilot.llm.providers import ChatRequest, ChatResponse, ProviderError


class PacedProvider:
    """Decorador que espacia llamadas y espera ante errores 429."""

    def __init__(
        self,
        inner: Any,
        min_interval_s: float = 8.0,
        cooldown_s: float = 65.0,
        max_waits: int = 3,
        *,
        max_retry_after_s: float = 120.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.min_interval_s = min_interval_s
        self.cooldown_s = cooldown_s
        self.max_waits = max_waits
        self.max_retry_after_s = max_retry_after_s
        self._sleep = sleep
        self._clock = clock
        self._last: float | None = None
        self.http_calls: int = 0

    @property
    def cache_extra(self) -> Any:
        """Propaga `cache_extra` del proveedor interno si existe."""
        return getattr(self.inner, "cache_extra", None)

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Espacia las llamadas y reintenta ante HTTP 429 hasta `max_waits` veces."""
        for attempt in range(self.max_waits + 1):
            if self._last is not None:
                wait = self.min_interval_s - (self._clock() - self._last)
                if wait > 0:
                    self._sleep(wait)
            self._last = self._clock()
            try:
                return self.inner.chat(req)
            except ProviderError as error:
                if error.http_status != 429 or attempt == self.max_waits:
                    raise
                print(f"    429 de {error.provider}: espero {self.cooldown_s:.0f} s")
                self._sleep(self.cooldown_s)
        raise AssertionError("inalcanzable")
