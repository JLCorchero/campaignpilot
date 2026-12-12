"""Límites del modo en vivo y resolución de la IP cliente (T4.3). Stub de la Entrega 1."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

from fastapi import Request


class LiveLimiter:
    """Contador diario y por IP persistido en JSON. Stub: aún no limita nada."""

    def __init__(
        self,
        path: Path,
        daily_limit: int = 20,
        per_ip_limit: int = 3,
        today: Callable[[], date] = date.today,
    ) -> None:
        self.path = path
        self.daily_limit = daily_limit
        self.per_ip_limit = per_ip_limit
        self.today = today

    def try_acquire(self, ip: str) -> bool:
        """Stub: concede siempre la llamada."""
        return True


def client_ip(request: Request, trusted_proxies: frozenset[str]) -> str:
    """Stub: devuelve siempre el host directo del cliente."""
    return request.client.host if request.client else "desconocida"
