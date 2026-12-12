"""API HTTP de la demo (T4.3). Stub de la Entrega 1: aún sin rutas."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict

from campaignpilot.llm.providers import Provider


class ApiConfig(BaseModel):
    """Configuración inmutable de la API; sin secretos."""

    model_config = ConfigDict(frozen=True)

    allowed_origin: str = "http://localhost:5173"
    trusted_proxies: frozenset[str] = frozenset()
    scenarios_path: Path
    precomputed_dir: Path
    counter_path: Path
    daily_limit: int = 20
    per_ip_limit: int = 3


def create_app(
    config: ApiConfig,
    provider_factory: Callable[[], Provider] | None,
    today: Callable[[], date] = date.today,
) -> FastAPI:
    """Stub: devuelve una aplicación sin rutas."""
    return FastAPI()
