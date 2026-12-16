"""Límites del modo en vivo y resolución de la IP cliente (T4.3)."""

import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import threading
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import Request

# Un único cerrojo por proceso: serializa la lectura-modificación-escritura del fichero
# aunque existan varias instancias de LiveLimiter sobre la misma ruta.
_LOCK = threading.Lock()

# Sal aleatoria por proceso (nunca en el código ni en disco): el fichero solo guarda seudónimos
# de IP que no se pueden revertir ni vincular entre días o entre reinicios del Space.
_PROCESS_SALT = secrets.token_bytes(32)


def _empty_state(today: str) -> dict[str, Any]:
    return {"date": today, "total": 0, "per_ip": {}}


def _valid_state(state: Any) -> bool:
    """Comprueba la forma del estado: fecha, total entero y contadores por IP enteros."""
    if not isinstance(state, dict):
        return False
    if not isinstance(state.get("date"), str):
        return False
    total = state.get("total")
    if not isinstance(total, int) or isinstance(total, bool):
        return False
    per_ip = state.get("per_ip")
    if not isinstance(per_ip, dict):
        return False
    return all(
        isinstance(key, str) and isinstance(value, int) and not isinstance(value, bool)
        for key, value in per_ip.items()
    )


def ip_key(salt: bytes, day: str, ip: str) -> str:
    """Seudónimo de la IP para el contador: HMAC-SHA256 de `día:ip` con la sal, 16 hex."""
    return hmac.new(salt, f"{day}:{ip}".encode(), hashlib.sha256).hexdigest()[:16]


class LiveLimiter:
    """Contador diario y por IP (seudonimizada con HMAC) persistido en JSON."""

    def __init__(
        self,
        path: Path,
        daily_limit: int = 20,
        per_ip_limit: int = 3,
        today: Callable[[], date] = date.today,
        salt: bytes | None = None,
    ) -> None:
        self.salt = salt if salt is not None else _PROCESS_SALT
        self.path = path
        self.daily_limit = daily_limit
        self.per_ip_limit = per_ip_limit
        self.today = today

    def _load(self, today: str) -> dict[str, Any]:
        """Lee el estado; fichero inexistente, corrupto o de otro día → estado vacío."""
        try:
            state = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return _empty_state(today)
        if not _valid_state(state) or state["date"] != today:
            return _empty_state(today)
        return state

    def _save(self, state: dict[str, Any]) -> None:
        """Escritura atómica: fichero temporal y reemplazo con `os.replace`."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)

    def try_acquire(self, ip: str) -> bool:
        """Concede una llamada en vivo si quedan cupo diario y cupo de la IP."""
        with _LOCK:
            today = self.today().isoformat()
            state = self._load(today)
            if state["total"] >= self.daily_limit:
                return False
            key = ip_key(self.salt, today, ip)
            if state["per_ip"].get(key, 0) >= self.per_ip_limit:
                return False
            state["total"] += 1
            state["per_ip"][key] = state["per_ip"].get(key, 0) + 1
            self._save(state)
            return True


def _is_trusted(host: str, trusted_proxies: frozenset[str]) -> bool:
    """Indica si `host` es una IP exacta de confianza o pertenece a una red de confianza."""
    if host in trusted_proxies:
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    for entry in trusted_proxies:
        if "/" not in entry:
            continue
        try:
            network = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            continue
        if address.version == network.version and address in network:
            return True
    return False


def client_ip(request: Request, trusted_proxies: frozenset[str]) -> str:
    """IP del cliente para el límite por IP (Enmienda 3 de ADR-005).

    Solo si la petición llega de un proxy de confianza se lee `X-Forwarded-For`, de derecha a
    izquierda: cada proxy añade al final la IP que le habló, así que el primer valor lo controla
    el cliente. Se saltan las IP de confianza y se devuelve la primera que no lo es; si esa
    entrada no es una IP válida, o todas son de confianza, se usa el host (conservador).
    Los proxies de confianza son IP exactas o redes en notación CIDR (`10.0.0.0/8`).
    """
    host = request.client.host if request.client else "desconocida"
    forwarded = request.headers.get("x-forwarded-for")
    if not forwarded or not _is_trusted(host, trusted_proxies):
        return host
    for raw in reversed(forwarded.split(",")):
        entry = raw.strip()
        try:
            ipaddress.ip_address(entry)
        except ValueError:
            return host
        if not _is_trusted(entry, trusted_proxies):
            return entry
    return host
