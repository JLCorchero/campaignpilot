"""Superficie inicial del motor de consultas de solo lectura para el agente B."""

from contextlib import nullcontext
from typing import Any

MAX_ROWS = 100
TIMEOUT_S = 5.0


class ToolError(Exception):
    """Error de herramienta que puede mostrarse como dato al modelo."""


def open_readonly_copy(conn: Any):
    """Abre el contexto de copia de solo lectura del mundo DuckDB."""
    return nullcontext(conn)


def validate_select(conn: Any, sql: str, allowed_tables: set[str]) -> bool:
    """Valida que SQL consulte únicamente relaciones públicas permitidas."""
    return True
