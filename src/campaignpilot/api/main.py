"""Punto de entrada de producción de la API de la demo (ADR-005, T4.6).

Arranque: `uvicorn --factory campaignpilot.api.main:create_production_app`. Toda la
configuración sale de `Settings` (variables de entorno); el modo en vivo solo existe si hay
clave de Groq, y su cadena de proveedores es la de la demo (`build_provider_chain`).
"""

import ipaddress
from collections.abc import Callable

from fastapi import FastAPI

from campaignpilot.api.app import ApiConfig, create_app
from campaignpilot.config import Settings, get_settings
from campaignpilot.llm.providers import Provider, build_provider_chain


def parse_trusted_proxies(raw: str) -> frozenset[str]:
    """Convierte `TRUSTED_PROXIES` (IP o redes CIDR separadas por comas) en un conjunto.

    Lanza `ValueError` si alguna entrada no es una IP o una red válida (sin bits de host).
    """
    entries: set[str] = set()
    for item in raw.split(","):
        entry = item.strip()
        if not entry:
            continue
        try:
            if "/" in entry:
                ipaddress.ip_network(entry, strict=True)
            else:
                ipaddress.ip_address(entry)
        except ValueError as error:
            raise ValueError(
                f"TRUSTED_PROXIES contiene una entrada no válida: {entry!r}"
            ) from error
        entries.add(entry)
    return frozenset(entries)


def api_config_from_settings(settings: Settings) -> ApiConfig:
    """Construye la configuración de la API a partir de los ajustes del entorno."""
    return ApiConfig(
        allowed_origin=settings.allowed_origin,
        trusted_proxies=parse_trusted_proxies(settings.trusted_proxies),
        scenarios_path=settings.scenarios_path,
        precomputed_dir=settings.precomputed_dir,
        counter_path=settings.counter_path,
    )


def live_provider_factory(settings: Settings) -> Callable[[], Provider] | None:
    """Fábrica de la cadena de la demo, o `None` si no hay clave de Groq (sin modo en vivo)."""
    if settings.groq_api_key is None:
        return None
    return lambda: build_provider_chain(settings, "demo")


def create_production_app(settings: Settings | None = None) -> FastAPI:
    """Crea la aplicación de producción; falla al arrancar si la configuración no es válida."""
    settings = settings or get_settings()
    return create_app(api_config_from_settings(settings), live_provider_factory(settings))
