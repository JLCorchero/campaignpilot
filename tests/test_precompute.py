"""Cobertura offline de la elección de proveedor en `scripts/precompute.py`.

Hallazgo P1-2 de la auditoría de la Fase 6.

No hay red: se construyen los clientes sin llamar a ninguna API.
"""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

from campaignpilot.evaluation.demo_profile import DEMO_PAID_CAP_USD
from campaignpilot.evaluation.metered import MeteredProvider
from campaignpilot.llm.cache import CachedProvider
from campaignpilot.llm.pacing import PacedProvider

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def precompute(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("precompute", ROOT / "scripts" / "precompute.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "CACHE_DIR", tmp_path / "llm")
    monkeypatch.setattr(module, "CACHE_DIR_ORQ", tmp_path / "llm_orq")
    monkeypatch.setattr(module, "COST_PATH_ORQ", tmp_path / "cost_openrouter.json")
    return module


def test_ruta_openrouter_groq_mide_coste_con_el_tope_de_la_demo_y_cache_aparte(
    precompute, tmp_path, monkeypatch
):
    """La ruta de pago envuelve el proveedor en caché propia, ritmo y medidor con el tope de 4 $."""
    monkeypatch.setenv("EVAL_OPENROUTER_API_KEY", "sk-or-test")
    provider = precompute._build_provider("openrouter_groq")

    assert isinstance(provider, CachedProvider)
    assert provider.cache_dir == tmp_path / "llm_orq"
    paced = provider.inner
    assert isinstance(paced, PacedProvider)
    metered = paced.inner
    assert isinstance(metered, MeteredProvider)
    ledger = metered.ledger
    assert ledger.path == tmp_path / "cost_openrouter.json"
    assert ledger.global_cap_usd == DEMO_PAID_CAP_USD == 4.0
    assert ledger.caps_usd == {metered.name: DEMO_PAID_CAP_USD}
    assert ledger.stop_ratio == 1.0


def test_ruta_openrouter_groq_sin_clave_de_evaluacion_falla(precompute, monkeypatch):
    """Frontera negativa: sin `EVAL_OPENROUTER_API_KEY` la ruta de pago no arranca."""
    monkeypatch.delenv("EVAL_OPENROUTER_API_KEY", raising=False)
    with pytest.raises(Exception, match="EVAL_OPENROUTER_API_KEY"):
        precompute._build_provider("openrouter_groq")


def test_ruta_gratuita_no_mide_coste_y_usa_la_cache_de_groq(precompute, tmp_path, monkeypatch):
    """La ruta por defecto es Groq gratuito: caché y ritmo, sin medidor de coste."""
    sentinel = SimpleNamespace(name="groq", model="openai/gpt-oss-120b", cache_extra=None)
    monkeypatch.setattr(precompute, "make_groq", lambda _settings: sentinel)
    provider = precompute._build_provider("groq_free")

    assert isinstance(provider, CachedProvider)
    assert provider.cache_dir == tmp_path / "llm"
    assert isinstance(provider.inner, PacedProvider)
    assert provider.inner.inner is sentinel


def test_ruta_gratuita_sin_clave_de_groq_sale(precompute, monkeypatch):
    """Frontera negativa: sin cliente de Groq el script sale con un mensaje claro."""
    monkeypatch.setattr(precompute, "make_groq", lambda _settings: None)
    with pytest.raises(SystemExit, match="GROQ_API_KEY"):
        precompute._build_provider("groq_free")
