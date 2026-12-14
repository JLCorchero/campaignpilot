"""Copia aislada y validación estructural de consultas SQL del agente B."""

import json
import re
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any

import duckdb

from campaignpilot.agent.tools import ToolError

MAX_ROWS = 100
TIMEOUT_S = 5.0

_LOCAL_PATH_RE = re.compile(r"(?:/(?:Users|tmp|var|home|private)[^\s'\"]*|[A-Za-z]:\\[^\s'\"]*)")


def format_duckdb_error(error_message: str, max_chars: int = 200) -> str:
    """Extrae la primera línea no vacía de un error de DuckDB, oculta rutas locales y recorta."""
    first_line = next(
        (line.strip() for line in error_message.splitlines() if line.strip()),
        "",
    )
    sanitized = _LOCAL_PATH_RE.sub("<ruta>", first_line).replace("\\", "/")
    if len(sanitized) > max_chars:
        return sanitized[:max_chars]
    return sanitized


def _quote_identifier(identifier: str) -> str:
    """Escapa un identificador de DuckDB para construir DDL interno."""
    return '"' + identifier.replace('"', '""') + '"'


@contextmanager
def open_readonly_copy(conn: Any) -> Iterator[Any]:
    """Copia las tablas `main` a un fichero temporal y lo abre bloqueado en solo lectura."""
    with tempfile.TemporaryDirectory(prefix="campaignpilot-sql-") as directory:
        database_path = Path(directory) / "scenario.duckdb"
        attached = False
        try:
            source_tables = [
                row[0]
                for row in conn.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'main' AND table_type = 'BASE TABLE' "
                    "ORDER BY table_name"
                ).fetchall()
            ]
            escaped_path = str(database_path).replace("'", "''")
            conn.execute(f"ATTACH '{escaped_path}' AS campaignpilot_copy")
            attached = True
            for table_name in source_tables:
                quoted = _quote_identifier(table_name)
                conn.execute(
                    f"CREATE TABLE campaignpilot_copy.main.{quoted} AS SELECT * FROM main.{quoted}"
                )
            conn.execute("DETACH campaignpilot_copy")
            attached = False
            readonly = duckdb.connect(
                str(database_path),
                read_only=True,
                config={"enable_external_access": False, "lock_configuration": True},
            )
        except Exception as error:
            if attached:
                with suppress(Exception):
                    conn.execute("DETACH campaignpilot_copy")
            raise ToolError("No se pudo preparar la copia DuckDB de solo lectura.") from error

        try:
            yield readonly
        finally:
            readonly.close()


def _cte_names(node: dict[str, Any]) -> set[str]:
    """Obtiene los nombres CTE definidos directamente en un nodo de consulta."""
    cte_map = node.get("cte_map")
    entries = cte_map.get("map", []) if isinstance(cte_map, dict) else []
    return {
        str(entry["key"]).casefold()
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("key"), str)
    }


def _validate_tree(
    value: Any,
    allowed_tables: set[str],
    ctes_in_scope: frozenset[str] = frozenset(),
) -> None:
    """Recorre de forma genérica todo el JSON y valida cada relación del AST."""
    if isinstance(value, list):
        for item in value:
            _validate_tree(item, allowed_tables, ctes_in_scope)
        return
    if not isinstance(value, dict):
        return

    node_type = value.get("type")
    if node_type == "TABLE_FUNCTION":
        raise ToolError("Las funciones de tabla no están permitidas en las consultas.")

    next_ctes = ctes_in_scope
    if node_type in {"SELECT_NODE", "SET_OPERATION_NODE"}:
        next_ctes = ctes_in_scope | frozenset(_cte_names(value))

    if node_type == "BASE_TABLE":
        table_name = value.get("table_name")
        schema_name = value.get("schema_name") or ""
        catalog_name = value.get("catalog_name") or ""
        if schema_name and schema_name.casefold() != "main":
            raise ToolError("Solo se permite consultar el esquema main.")
        if catalog_name:
            raise ToolError("No se permiten catálogos DuckDB explícitos.")
        if not isinstance(table_name, str):
            raise ToolError("La consulta contiene una tabla no reconocida.")
        normalized = table_name.casefold()
        if normalized not in allowed_tables and normalized not in next_ctes:
            raise ToolError(f"La tabla {table_name} no está permitida.")

    for child in value.values():
        _validate_tree(child, allowed_tables, next_ctes)


def validate_select(conn: Any, sql: str, allowed_tables: set[str]) -> bool:
    """Exige una consulta SELECT única y limita el AST a las tablas públicas autorizadas."""
    try:
        serialized = conn.execute("SELECT json_serialize_sql(?)", [sql]).fetchone()[0]
        ast = json.loads(serialized)
    except Exception as error:
        raise ToolError("No se pudo analizar la consulta SQL.") from error

    if not isinstance(ast, dict):
        raise ToolError("DuckDB rechazó la consulta: solo se admiten consultas SELECT.")
    if ast.get("error") is True:
        if ast.get("error_type") == "parser":
            detail = format_duckdb_error(str(ast.get("error_message") or ""))
            if detail:
                raise ToolError(detail)
        raise ToolError("DuckDB rechazó la consulta: solo se admiten consultas SELECT.")
    statements = ast.get("statements")
    if not isinstance(statements, list) or len(statements) != 1:
        raise ToolError("La consulta debe contener exactamente una sentencia.")
    statement = statements[0]
    node = statement.get("node") if isinstance(statement, dict) else None
    if not isinstance(node, dict) or node.get("type") not in {
        "SELECT_NODE",
        "SET_OPERATION_NODE",
    }:
        raise ToolError("Solo se admiten sentencias SELECT o UNION/INTERSECT/EXCEPT.")

    normalized_tables = {table.casefold() for table in allowed_tables}
    _validate_tree(node, normalized_tables)
    return True
