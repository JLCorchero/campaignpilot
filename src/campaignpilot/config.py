"""Configuración de CampaignPilot.

Los ajustes se leen de variables de entorno o de un fichero `.env` en el directorio de
trabajo. Las claves de proveedor son opcionales hasta la Fase 4 y se guardan como
`SecretStr` para que no aparezcan en `repr()` ni en `str()`.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ajustes del proyecto leídos de variables de entorno o de `.env`."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)

    groq_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None
    # Invariante 1 de AGENTS.md: temperature=0 siempre (producto, demo y benchmark).
    llm_temperature: float = 0.0
    groq_model: str = "openai/gpt-oss-120b"
    openrouter_model: str = "nvidia/nemotron-3.5-super-vl:free"
    llm_max_tokens: int = 4096
    data_dir: Path = Path("data")
    # Despliegue de la demo (ADR-005): sin secretos; se sobrescriben con variables de entorno.
    allowed_origin: str = "http://localhost:5173"
    trusted_proxies: str = ""
    scenarios_path: Path = Path("eval/scenarios/scenarios_v0.yaml")
    precomputed_dir: Path = Path("eval/precomputed")
    counter_path: Path = Path("data/live_counter.json")

    @field_validator("llm_temperature")
    @classmethod
    def _temperature_is_zero(cls, value: float) -> float:
        """Rechaza cualquier temperatura distinta de 0 (invariante 1)."""
        if value != 0.0:
            raise ValueError("llm_temperature debe ser 0 (invariante de temperature=0)")
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve la configuración, creándola una sola vez y reutilizándola después."""
    return Settings()
