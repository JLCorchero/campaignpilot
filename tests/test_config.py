"""Tests de la configuración de T0.1 (Entrega 1, en rojo)."""

from pathlib import Path

import pytest

from campaignpilot.config import Settings, get_settings

VARS = ("GROQ_API_KEY", "GOOGLE_API_KEY", "OPENROUTER_API_KEY")


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    """Limpia la caché de `get_settings` antes y después de cada test.

    Si la función no tiene `cache_clear` (stub), no hace nada y el test falla por aserción.
    """
    clear = getattr(get_settings, "cache_clear", None)
    if callable(clear):
        clear()
    yield
    clear = getattr(get_settings, "cache_clear", None)
    if callable(clear):
        clear()


def test_settings_without_env_file(tmp_path, monkeypatch):
    """Sin `.env` ni variables, `Settings()` arranca con los valores por defecto."""
    monkeypatch.chdir(tmp_path)
    for name in VARS:
        monkeypatch.delenv(name, raising=False)

    s = Settings()

    assert s.groq_api_key is None
    assert s.google_api_key is None
    assert s.openrouter_api_key is None
    assert s.llm_temperature == 0.0
    assert s.data_dir == Path("data")


def test_secret_not_exposed(tmp_path, monkeypatch):
    """La clave cargada no aparece en `repr()` ni en `str()`, pero sigue accesible."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-123")

    s = Settings()

    assert "sk-test-123" not in repr(s)
    assert "sk-test-123" not in str(s)
    assert s.groq_api_key.get_secret_value() == "sk-test-123"


def test_get_settings_is_cached(tmp_path, monkeypatch):
    """`get_settings()` devuelve siempre la misma instancia."""
    monkeypatch.chdir(tmp_path)
    for name in VARS:
        monkeypatch.delenv(name, raising=False)

    assert get_settings() is get_settings()
