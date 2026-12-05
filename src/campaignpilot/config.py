"""Configuración de CampaignPilot (STUB en rojo de T0.1, pendiente de implementar).

Este fichero solo define las interfaces para que los tests de T0.1 importen y fallen
por aserción. Los valores y la protección de secretos no son los de la especificación.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ajustes del proyecto leídos de variables de entorno o de `.env`."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    groq_api_key: str | None = None
    google_api_key: str | None = None
    openrouter_api_key: str | None = None
    # Stub en rojo: la especificación exige 0.0.
    llm_temperature: float = 1.0
    data_dir: Path = Path("data")


def get_settings() -> Settings:
    """Devuelve la configuración (stub: sin caché, crea una instancia nueva)."""
    return Settings()
