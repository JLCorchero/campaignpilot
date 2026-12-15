"""Control de ritmo explícito para proveedores con cuota por minuto/día."""

import time
from collections.abc import Callable
from typing import Any

from campaignpilot.llm.providers import ChatRequest, ChatResponse


class PacedProvider:
    """Decorador que espacia llamadas y espera ante errores 429."""

    def __init__(
        self,
        inner: Any,
        min_interval_s: float = 8.0,
        cooldown_s: float = 65.0,
        max_waits: int = 3,
        *,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.min_interval_s = min_interval_s
        self.cooldown_s = cooldown_s
        self.max_waits = max_waits
        self._sleep = sleep
        self._clock = clock
        self._last = 0.0

    @property
    def cache_extra(self) -> Any:
        """Stub inicial: pendiente de propagar `cache_extra` del proveedor interno."""
        return None

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Stub inicial: pendiente de aplicar ritmo y reintentos ante 429."""
        return self.inner.chat(req)
