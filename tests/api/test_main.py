"""Punto de entrada de producción de la API (T4.6a, Entrega 1: pruebas en rojo)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from campaignpilot.api.main import (
    api_config_from_settings,
    create_production_app,
    live_provider_factory,
    parse_trusted_proxies,
)
from campaignpilot.config import Settings
from campaignpilot.llm import providers as providers_module
from campaignpilot.llm.providers import FallbackProvider, ProviderError

_ROOT = Path(__file__).resolve().parents[2]
_FAKE_KEY = "gsk_falsa_t46a_0123456789abcdef"


def _settings(tmp_path: Path, **overrides) -> Settings:
    """Settings aislados del `.env` real del desarrollador."""
    values = {
        "_env_file": None,
        "groq_api_key": None,
        "openrouter_api_key": None,
        "scenarios_path": _ROOT / "eval" / "scenarios" / "scenarios_v0.yaml",
        "precomputed_dir": _ROOT / "eval" / "precomputed",
        "counter_path": tmp_path / "contador.json",
    }
    values.update(overrides)
    return Settings(**values)


# --- CA-1: valores por defecto de despliegue en Settings ---


def test_ca1_settings_tiene_valores_por_defecto_de_despliegue(monkeypatch):
    for name in ("ALLOWED_ORIGIN", "TRUSTED_PROXIES", "COUNTER_PATH"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None)
    assert settings.allowed_origin == "http://localhost:5173"
    assert settings.trusted_proxies == ""
    assert settings.scenarios_path == Path("eval/scenarios/scenarios_v0.yaml")
    assert settings.precomputed_dir == Path("eval/precomputed")
    assert settings.counter_path == Path("data/live_counter.json")


def test_ca1_settings_lee_despliegue_del_entorno(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGIN", "https://campaignpilot.vercel.app")
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.0/8")
    monkeypatch.setenv("COUNTER_PATH", "/tmp/cp/contador.json")
    settings = Settings(_env_file=None)
    assert settings.allowed_origin == "https://campaignpilot.vercel.app"
    assert settings.trusted_proxies == "10.0.0.0/8"
    assert settings.counter_path == Path("/tmp/cp/contador.json")


# --- CA-2: proxies de confianza y ApiConfig desde Settings ---


@pytest.mark.parametrize(
    ("raw", "esperado"),
    [
        ("", frozenset()),
        ("   ", frozenset()),
        ("10.0.0.1", frozenset({"10.0.0.1"})),
        (" 10.0.0.0/8 , 172.16.0.0/12,", frozenset({"10.0.0.0/8", "172.16.0.0/12"})),
        ("fd00::/8", frozenset({"fd00::/8"})),
    ],
)
def test_ca2_parse_trusted_proxies(raw, esperado):
    assert parse_trusted_proxies(raw) == esperado


@pytest.mark.parametrize("raw", ["10.0.0.0/33", "no-es-ip", "10.0.0.1/8"])
def test_ca2_parse_trusted_proxies_rechaza_entradas_invalidas(raw):
    with pytest.raises(ValueError, match="TRUSTED_PROXIES"):
        parse_trusted_proxies(raw)


def test_ca2_api_config_copia_los_ajustes(tmp_path):
    settings = _settings(
        tmp_path, allowed_origin="https://demo.example", trusted_proxies="10.0.0.0/8"
    )
    config = api_config_from_settings(settings)
    assert config.allowed_origin == "https://demo.example"
    assert config.trusted_proxies == frozenset({"10.0.0.0/8"})
    assert config.scenarios_path == settings.scenarios_path
    assert config.precomputed_dir == settings.precomputed_dir
    assert config.counter_path == tmp_path / "contador.json"


# --- CA-3: el modo en vivo solo existe si hay clave de Groq ---


def test_ca3_sin_clave_de_groq_no_hay_modo_en_vivo(tmp_path):
    assert live_provider_factory(_settings(tmp_path)) is None


def test_ca3_solo_openrouter_tampoco_activa_el_modo_en_vivo(tmp_path):
    settings = _settings(tmp_path, openrouter_api_key=_FAKE_KEY)
    assert live_provider_factory(settings) is None


def test_ca3_con_clave_de_groq_la_fabrica_crea_la_cadena_de_la_demo(tmp_path):
    factory = live_provider_factory(_settings(tmp_path, groq_api_key=_FAKE_KEY))
    assert factory is not None
    provider = factory()
    assert isinstance(provider, FallbackProvider)
    assert [p.name for p in provider.chain] == ["groq"]


# --- CA-4: aplicación de producción ---


def test_ca4_app_de_produccion_sirve_salud_escenarios_y_precalculado(tmp_path):
    client = TestClient(create_production_app(_settings(tmp_path)))
    assert client.get("/api/health").json() == {"status": "ok"}
    assert len(client.get("/api/scenarios").json()) == 8
    body = {"scenario_id": "sc_001", "question": "¿Por qué?", "mode": "precomputed"}
    response = client.post("/api/ask", json=body)
    assert response.status_code == 200
    assert response.json()["scenario_id"] == "sc_001"


def test_ca4_sin_clave_el_modo_en_vivo_responde_503(tmp_path):
    client = TestClient(create_production_app(_settings(tmp_path)))
    body = {"scenario_id": "sc_001", "question": "¿Por qué?", "mode": "live"}
    assert client.post("/api/ask", json=body).status_code == 503


def test_ca4_cors_solo_para_el_origen_configurado(tmp_path):
    app = create_production_app(_settings(tmp_path, allowed_origin="https://demo.example"))
    client = TestClient(app)
    ok = client.get("/api/health", headers={"Origin": "https://demo.example"})
    assert ok.headers.get("access-control-allow-origin") == "https://demo.example"
    otro = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert "access-control-allow-origin" not in otro.headers


def test_ca4_proxies_invalidos_impiden_arrancar(tmp_path):
    with pytest.raises(ValueError, match="TRUSTED_PROXIES"):
        create_production_app(_settings(tmp_path, trusted_proxies="no-es-ip"))


# --- Espera ante 429 transitorio de Groq en el modo en vivo ---


class _GroqFalso:
    """Proveedor falso con el nombre de Groq que lanza los errores indicados y luego responde."""

    name = "groq"
    model = "falso"

    def __init__(self, errores: list[ProviderError]) -> None:
        self.errores = list(errores)
        self.llamadas = 0

    def chat(self, req):
        self.llamadas += 1
        if self.errores:
            raise self.errores.pop(0)
        return "respuesta"


def _fabrica_con_groq_falso(tmp_path, monkeypatch, errores):
    groq = _GroqFalso(errores)
    monkeypatch.setattr(providers_module, "make_groq", lambda settings: groq)
    esperas: list[float] = []
    factory = live_provider_factory(
        _settings(tmp_path, groq_api_key=_FAKE_KEY), sleep=esperas.append
    )
    assert factory is not None
    return factory(), groq, esperas


def _limite_por_minuto(retry_after_s: float | None = 40.0) -> ProviderError:
    return ProviderError("groq", "RateLimitError", 429, retry_after_s=retry_after_s)


def test_429_transitorio_de_groq_espera_y_reintenta_sin_saltar_al_respaldo(tmp_path, monkeypatch):
    provider, groq, esperas = _fabrica_con_groq_falso(
        tmp_path, monkeypatch, [_limite_por_minuto(40.0)]
    )
    assert provider.chat(object()) == "respuesta"
    assert groq.llamadas == 2
    assert len(esperas) == 1
    assert 40.0 <= esperas[0] <= 60.0
    assert provider.trace == []


def test_429_sin_retry_after_espera_como_maximo_un_minuto(tmp_path, monkeypatch):
    provider, _groq, esperas = _fabrica_con_groq_falso(
        tmp_path, monkeypatch, [_limite_por_minuto(None)]
    )
    assert provider.chat(object()) == "respuesta"
    assert len(esperas) == 1
    assert 0.0 < esperas[0] <= 60.0


def test_cuota_diaria_de_groq_no_espera(tmp_path, monkeypatch):
    error = ProviderError("groq", "cuota_diaria", 429, retry_after_s=5000.0)
    provider, groq, esperas = _fabrica_con_groq_falso(tmp_path, monkeypatch, [error])
    with pytest.raises(ProviderError) as info:
        provider.chat(object())
    assert info.value.error_type == "cuota_diaria"
    assert groq.llamadas == 1
    assert esperas == []


def test_retry_after_de_mas_de_un_minuto_no_espera(tmp_path, monkeypatch):
    provider, groq, esperas = _fabrica_con_groq_falso(
        tmp_path, monkeypatch, [_limite_por_minuto(90.0)]
    )
    with pytest.raises(ProviderError):
        provider.chat(object())
    assert groq.llamadas == 1
    assert esperas == []


def test_429_persistentes_tienen_esperas_acotadas(tmp_path, monkeypatch):
    provider, groq, esperas = _fabrica_con_groq_falso(
        tmp_path, monkeypatch, [_limite_por_minuto(40.0) for _ in range(20)]
    )
    with pytest.raises(ProviderError):
        provider.chat(object())
    assert 1 <= len(esperas) <= 4
    assert groq.llamadas == len(esperas) + 1


def test_llamadas_sin_429_no_esperan(tmp_path, monkeypatch):
    provider, _groq, esperas = _fabrica_con_groq_falso(tmp_path, monkeypatch, [])
    for _ in range(3):
        assert provider.chat(object()) == "respuesta"
    assert esperas == []


class _OpenRouterFalso:
    name = "openrouter"
    model = "openai/gpt-oss-120b"

    def __init__(self) -> None:
        self.llamadas = 0

    def chat(self, req):
        self.llamadas += 1
        return "respuesta del respaldo"


def test_con_respaldo_configurado_un_429_de_groq_salta_al_respaldo_sin_esperar(
    tmp_path, monkeypatch
):
    groq = _GroqFalso([_limite_por_minuto(40.0)])
    openrouter = _OpenRouterFalso()
    monkeypatch.setattr(providers_module, "make_groq", lambda settings: groq)
    monkeypatch.setattr(providers_module, "make_openrouter", lambda settings: openrouter)
    esperas: list[float] = []
    factory = live_provider_factory(
        _settings(tmp_path, groq_api_key=_FAKE_KEY, openrouter_api_key=_FAKE_KEY),
        sleep=esperas.append,
    )
    assert factory is not None
    provider = factory()
    assert [p.name for p in provider.chain] == ["groq", "openrouter"]
    assert provider.chat(object()) == "respuesta del respaldo"
    assert esperas == []
    assert groq.llamadas == 1
    assert openrouter.llamadas == 1
