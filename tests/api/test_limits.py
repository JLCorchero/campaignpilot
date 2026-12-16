"""Contrato de los límites en vivo y de la IP cliente (T4.3, Entrega 1: pruebas en rojo)."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import pytest
from starlette.requests import Request

from campaignpilot.api.limits import LiveLimiter, client_ip, ip_key

_DAY = date(2026, 12, 12)


class _Clock:
    """Reloj inyectable: el día se cambia en el propio test."""

    def __init__(self, day: date = _DAY) -> None:
        self.day = day

    def __call__(self) -> date:
        return self.day


def _limiter(
    path: Path, clock: _Clock, *, daily_limit: int = 20, per_ip_limit: int = 3
) -> LiveLimiter:
    return LiveLimiter(path, daily_limit=daily_limit, per_ip_limit=per_ip_limit, today=clock)


def _request(host: str | None, headers: dict[str, str] | None = None) -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/ask",
        "query_string": b"",
        "headers": [
            (name.lower().encode("latin-1"), value.encode("latin-1"))
            for name, value in (headers or {}).items()
        ],
        "client": (host, 50000) if host is not None else None,
    }
    return Request(scope)


# --- CA-2: límite diario, límite por IP y persistencia ---


def test_veinteava_llamada_del_dia_se_acepta_y_la_veintiuna_se_rechaza(tmp_path):
    limiter = _limiter(tmp_path / "contador.json", _Clock())
    accepted = [limiter.try_acquire(f"10.0.0.{i}") for i in range(20)]
    assert all(accepted)
    assert limiter.try_acquire("10.0.0.99") is False


@pytest.mark.parametrize("per_ip_limit", [1, 3])
def test_llamada_que_supera_el_limite_por_ip_se_rechaza_sin_afectar_a_otras_ips(
    tmp_path, per_ip_limit
):
    limiter = _limiter(tmp_path / "contador.json", _Clock(), per_ip_limit=per_ip_limit)
    for _ in range(per_ip_limit):
        assert limiter.try_acquire("1.1.1.1") is True
    assert limiter.try_acquire("1.1.1.1") is False
    assert limiter.try_acquire("2.2.2.2") is True


def test_rechazos_por_ip_no_consumen_cupo_diario(tmp_path):
    limiter = _limiter(tmp_path / "contador.json", _Clock(), daily_limit=4, per_ip_limit=3)
    for _ in range(3):
        assert limiter.try_acquire("a") is True
    assert limiter.try_acquire("a") is False
    assert limiter.try_acquire("b") is True
    assert limiter.try_acquire("c") is False


def test_contador_persiste_en_el_fichero_entre_instancias(tmp_path):
    path = tmp_path / "contador.json"
    clock = _Clock()
    assert _limiter(path, clock, daily_limit=2).try_acquire("a") is True
    assert _limiter(path, clock, daily_limit=2).try_acquire("b") is True
    assert _limiter(path, clock, daily_limit=2).try_acquire("c") is False


def test_fichero_guarda_fecha_total_y_contador_por_ip_seudonimizada(tmp_path):
    """Seguridad P1-2: el fichero guarda la IP como HMAC con sal del proceso, nunca en claro."""
    path = tmp_path / "contador.json"
    salt = b"s" * 32
    limiter = LiveLimiter(path, today=_Clock(), salt=salt)
    assert limiter.try_acquire("1.1.1.1") is True
    raw = path.read_text(encoding="utf-8")
    assert "1.1.1.1" not in raw
    assert json.loads(raw) == {
        "date": "2026-12-12",
        "total": 1,
        "per_ip": {ip_key(salt, "2026-12-12", "1.1.1.1"): 1},
    }


def test_ip_key_es_hmac_corto_estable_y_depende_de_dia_sal_e_ip():
    """Seguridad P1-2: 16 hex, determinista y distinto al cambiar día, sal o IP."""
    salt = b"s" * 32
    key = ip_key(salt, "2026-12-12", "1.1.1.1")
    assert re.fullmatch(r"[0-9a-f]{16}", key)
    assert key == ip_key(salt, "2026-12-12", "1.1.1.1")
    assert key != ip_key(salt, "2026-12-13", "1.1.1.1")
    assert key != ip_key(b"t" * 32, "2026-12-12", "1.1.1.1")
    assert key != ip_key(salt, "2026-12-12", "1.1.1.2")


def test_la_sal_por_defecto_es_aleatoria_y_comun_a_las_instancias_del_proceso(tmp_path):
    """La sal no está en el código: dos instancias del proceso cuentan la misma IP juntas."""
    path = tmp_path / "contador.json"
    first = _limiter(path, _Clock(), per_ip_limit=1)
    second = _limiter(path, _Clock(), per_ip_limit=1)
    assert first.salt == second.salt
    assert len(first.salt) >= 32
    assert first.try_acquire("9.9.9.9") is True
    assert second.try_acquire("9.9.9.9") is False


def test_con_otra_sal_la_ip_no_se_reconoce_pero_el_total_diario_se_mantiene(tmp_path):
    """Frontera: un reinicio (sal nueva) no vincula la IP anterior; el cupo diario sigue."""
    path = tmp_path / "contador.json"
    clock = _Clock()
    before = LiveLimiter(path, daily_limit=2, per_ip_limit=1, today=clock, salt=b"a" * 32)
    after = LiveLimiter(path, daily_limit=2, per_ip_limit=1, today=clock, salt=b"b" * 32)
    assert before.try_acquire("1.1.1.1") is True
    assert after.try_acquire("1.1.1.1") is True
    assert after.try_acquire("2.2.2.2") is False


def test_contador_se_reinicia_al_cambiar_de_dia(tmp_path):
    path = tmp_path / "contador.json"
    clock = _Clock(_DAY)
    limiter = _limiter(path, clock, daily_limit=1)
    assert limiter.try_acquire("a") is True
    assert limiter.try_acquire("b") is False
    clock.day = _DAY + timedelta(days=1)
    assert limiter.try_acquire("b") is True
    assert json.loads(path.read_text(encoding="utf-8"))["date"] == "2026-12-13"


@pytest.mark.parametrize(
    "contenido",
    [
        "{no es json",
        "[]",
        '{"date": "2026-12-12", "total": "x", "per_ip": []}',
    ],
)
def test_fichero_corrupto_empieza_de_cero(tmp_path, contenido):
    path = tmp_path / "contador.json"
    path.write_text(contenido, encoding="utf-8")
    limiter = _limiter(path, _Clock(), daily_limit=1)
    assert limiter.try_acquire("a") is True
    assert limiter.try_acquire("b") is False


def test_limite_diario_cero_rechaza_la_primera_llamada(tmp_path):
    limiter = _limiter(tmp_path / "contador.json", _Clock(), daily_limit=0)
    assert limiter.try_acquire("a") is False


def test_llamadas_concurrentes_no_superan_el_limite_diario(tmp_path):
    path = tmp_path / "contador.json"
    limiter = _limiter(path, _Clock(), daily_limit=20, per_ip_limit=100)
    ips = [f"10.0.0.{i}" for i in range(60)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(limiter.try_acquire, ips))
    assert results.count(True) == 20
    assert json.loads(path.read_text(encoding="utf-8"))["total"] == 20


# --- CA-6: IP cliente y proxy de confianza ---


def test_t49a_con_proxy_de_confianza_la_ip_es_la_mas_a_la_derecha_no_fiable():
    """Enmienda 3 de ADR-005: el proxy añade la IP real al final; el primer valor es del cliente."""
    request = _request("10.0.0.1", {"X-Forwarded-For": "1.2.3.4, 5.6.7.8"})
    assert client_ip(request, frozenset({"10.0.0.1"})) == "5.6.7.8"


@pytest.mark.parametrize("falsa", ["9.9.9.9", "1.1.1.1", "no-es-ip", "203.0.113.99, 8.8.8.8"])
def test_t49a_un_primer_valor_falsificado_no_cambia_la_ip(falsa):
    request = _request("10.0.0.1", {"X-Forwarded-For": f"{falsa}, 203.0.113.7"})
    assert client_ip(request, frozenset({"10.0.0.0/8"})) == "203.0.113.7"


def test_t49a_se_saltan_los_proxies_de_confianza_encadenados():
    request = _request("10.0.0.1", {"X-Forwarded-For": "203.0.113.7, 10.0.0.5, 10.0.0.6"})
    assert client_ip(request, frozenset({"10.0.0.0/8"})) == "203.0.113.7"


@pytest.mark.parametrize("cabecera", ["  9.9.9.9  ,  5.6.7.8  ", "5.6.7.8"])
def test_t49a_valores_de_xff_se_recortan_de_espacios(cabecera):
    request = _request("10.0.0.1", {"X-Forwarded-For": cabecera})
    assert client_ip(request, frozenset({"10.0.0.1"})) == "5.6.7.8"


@pytest.mark.parametrize("cabecera", ["1.2.3.4, no-es-ip", "1.2.3.4, ", "10.0.0.2, 10.0.0.3"])
def test_t49a_sin_ip_valida_no_fiable_se_usa_el_host(cabecera):
    """Entrada no válida a la derecha o todo proxies de confianza: se cae al host (conservador)."""
    request = _request("10.0.0.1", {"X-Forwarded-For": cabecera})
    assert client_ip(request, frozenset({"10.0.0.0/8"})) == "10.0.0.1"


def test_sin_proxy_de_confianza_la_cabecera_xff_falsificada_se_ignora():
    request = _request("203.0.113.7", {"X-Forwarded-For": "1.2.3.4"})
    assert client_ip(request, frozenset()) == "203.0.113.7"


def test_host_que_no_es_proxy_de_confianza_ignora_xff():
    request = _request("203.0.113.7", {"X-Forwarded-For": "1.2.3.4"})
    assert client_ip(request, frozenset({"10.0.0.1"})) == "203.0.113.7"


# --- T4.6a CA-5: proxies de confianza por red (CIDR), necesarios tras el proxy de HF Spaces ---


@pytest.mark.parametrize(
    ("host", "esperada"),
    [
        ("10.1.2.3", "1.2.3.4"),  # dentro de 10.0.0.0/8: se usa XFF
        ("10.255.255.255", "1.2.3.4"),  # último de la red
        ("11.0.0.1", "11.0.0.1"),  # frontera negativa: fuera de la red
        ("9.255.255.255", "9.255.255.255"),  # frontera negativa: justo antes de la red
    ],
)
def test_t46a_red_cidr_de_confianza_usa_xff_solo_dentro_de_la_red(host, esperada):
    request = _request(host, {"X-Forwarded-For": "1.2.3.4, 10.0.0.9"})
    assert client_ip(request, frozenset({"10.0.0.0/8"})) == esperada


def test_t46a_ip_exacta_sigue_funcionando_junto_a_redes():
    request = _request("192.0.2.10", {"X-Forwarded-For": "1.2.3.4"})
    assert client_ip(request, frozenset({"10.0.0.0/8", "192.0.2.10"})) == "1.2.3.4"


@pytest.mark.parametrize("host", ["testclient", "desconocida", ""])
def test_t46a_host_que_no_es_ip_nunca_es_de_confianza_ni_rompe(host):
    request = _request(host, {"X-Forwarded-For": "1.2.3.4"})
    assert client_ip(request, frozenset({"0.0.0.0/0"})) == host


def test_t46a_red_ipv6_de_confianza():
    request = _request("fd00::5", {"X-Forwarded-For": "1.2.3.4"})
    assert client_ip(request, frozenset({"fd00::/8"})) == "1.2.3.4"
