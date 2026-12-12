"""Punto de entrada de producción de la API (stub de Entrega 1)."""

from collections.abc import Callable

from fastapi import FastAPI

from campaignpilot.api.app import ApiConfig
from campaignpilot.config import Settings
from campaignpilot.llm.providers import Provider


def parse_trusted_proxies(raw: str) -> frozenset[str]:
    """Stub."""
    return frozenset()


def api_config_from_settings(settings: Settings) -> ApiConfig:
    """Stub."""
    raise NotImplementedError


def live_provider_factory(settings: Settings) -> Callable[[], Provider] | None:
    """Stub."""
    return None


def create_production_app(settings: Settings | None = None) -> FastAPI:
    """Stub."""
    return FastAPI()
