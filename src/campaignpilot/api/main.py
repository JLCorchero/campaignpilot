"""Punto de entrada de producción de la API de la demo (ADR-005, T4.6).

Arranque: `uvicorn --factory campaignpilot.api.main:create_production_app`. Toda la
configuración sale de `Settings` (variables de entorno); el modo en vivo solo existe si hay
clave de Groq, y su cadena de proveedores es la de la demo (`build_provider_chain`).
"""

import ipaddress
import time
from collections.abc import Callable

from fastapi import FastAPI

from campaignpilot.api.app import ApiConfig, create_app
from campaignpilot.config import Settings, get_settings
from campaignpilot.llm.pacing import PacedProvider
from campaignpilot.llm.providers import Provider, build_provider_chain

# Groq gratuito limita los tokens por minuto (8000 en gpt-oss-120b) y una pregunta casi los
# agota. Con respaldo de OpenRouter configurado, un 429 salta a él al momento; sin respaldo
# (reproducción local a 0 €) se espera a que se libere el minuto. La cuota diaria o un
# retry-after mayor de un minuto nunca se esperan.
_LIVE_MAX_RETRY_AFTER_S = 60.0
_LIVE_COOLDOWN_S = 60.0
_LIVE_MAX_WAITS = 4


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


def live_provider_factory(
    settings: Settings, sleep: Callable[[float], None] = time.sleep
) -> Callable[[], Provider] | None:
    """Fábrica de la cadena de la demo, o `None` si no hay clave de Groq (sin modo en vivo).

    Con respaldo, un 429 de Groq pasa al momento al siguiente proveedor. Sin respaldo, Groq
    va envuelto en `PacedProvider`: ante un 429 por minuto espera y reintenta (con esperas
    acotadas).
    """
    if settings.groq_api_key is None:
        return None

    def factory() -> Provider:
        chain = build_provider_chain(settings, "demo")
        if len(chain.chain) > 1:
            return chain
        chain.chain = [
            PacedProvider(
                provider,
                min_interval_s=0.0,
                cooldown_s=_LIVE_COOLDOWN_S,
                max_waits=_LIVE_MAX_WAITS,
                max_retry_after_s=_LIVE_MAX_RETRY_AFTER_S,
                sleep=sleep,
            )
            if provider.name == "groq"
            else provider
            for provider in chain.chain
        ]
        return chain

    return factory


def create_production_app(settings: Settings | None = None) -> FastAPI:
    """Crea la aplicación de producción; falla al arrancar si la configuración no es válida."""
    settings = settings or get_settings()
    return create_app(api_config_from_settings(settings), live_provider_factory(settings))
