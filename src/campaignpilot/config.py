"""Configuración de CampaignPilot.

Los ajustes se leen de variables de entorno o de un fichero `.env` en el directorio de
trabajo. Las claves de proveedor son opcionales hasta la Fase 4 y se guardan como
`SecretStr` para que no aparezcan en `repr()` ni en `str()`.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ajustes del proyecto leídos de variables de entorno o de `.env`."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)

    groq_api_key: SecretStr | None = None
    google_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None
    llm_temperature: float = 0.0
    groq_model: str = "openai/gpt-oss-120b"
    openrouter_model: str = "nvidia/nemotron-3.5-super-vl:free"
    llm_max_tokens: int = 4096
    data_dir: Path = Path("data")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve la configuración, creándola una sola vez y reutilizándola después."""
    return Settings()
