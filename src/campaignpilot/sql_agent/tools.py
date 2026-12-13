"""Herramientas SQL y libro de evidencias aislado del agente B."""

import math
import threading
from collections.abc import Sequence
from decimal import Decimal
from numbers import Real
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from campaignpilot.agent.catalog import unit_for
from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.tools import ToolSpec
from campaignpilot.sql_agent.engine import (
    MAX_ROWS,
    TIMEOUT_S,
    ToolError,
    format_duckdb_error,
    validate_select,
)


class SqlToolModel(BaseModel):
    """Configuración común de los argumentos tipados del agente SQL."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class SqlResult(SqlToolModel):
    """Filas devueltas por una consulta SQL, antes de registrar evidencias."""

    query_id: str
    query: str
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool


class RunSqlArgs(SqlToolModel):
    """Consulta de lectura que se ejecutará en la copia aislada."""

    sql: str = Field(min_length=1)


class FactCell(BaseModel):
    """Celda existente y metadatos declarados que se copiarán al libro de B."""

    query_id: str = Field(min_length=1)
    row: int = Field(ge=0, strict=True)
    column: str = Field(min_length=1)
    metric: str = Field(min_length=1)
    entity: str = Field(min_length=1)
    period: str = Field(min_length=1)


class RecordFactArgs(SqlToolModel):
    """Lote de celdas que se copiarán al libro de B."""

    facts: list[FactCell]


class RecordFactResult(SqlToolModel):
    """Identificadores de las evidencias copiadas desde celdas SQL."""

    evidence_ids: list[str] = Field(default_factory=list)


class SqlSession:
    """Estado mutable que pertenece a una única ejecución de B."""

    def __init__(
        self,
        conn: Any,
        *,
        ledger: EvidenceLedger | None = None,
        timeout_s: float = TIMEOUT_S,
        allowed_tables: set[str] | None = None,
    ) -> None:
        """Crea un estado vacío asociado a la conexión de esa ejecución."""
        self.conn = conn
        self.ledger = ledger if ledger is not None else EvidenceLedger()
        self.timeout_s = timeout_s
        if allowed_tables is None:
            allowed_tables = {
                row[0]
                for row in conn.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'main' AND table_type = 'BASE TABLE'"
                ).fetchall()
            }
        self.allowed_tables = set(allowed_tables)
        self.queries: dict[str, SqlResult] = {}
        self.next_query_number = 1


def _json_safe(value: Any) -> Any:
    """Normaliza valores no finitos para que la salida de herramientas sea JSON estable."""
    if isinstance(value, float) and not math.isfinite(value):
        if math.isnan(value):
            return "NaN"
        return "Infinity" if value > 0 else "-Infinity"
    return value


def run_sql(session: SqlSession, sql: str) -> SqlResult:
    """Valida y ejecuta SQL de solo lectura con límite de tiempo y filas."""
    validate_select(session.conn, sql, session.allowed_tables)
    timed_out = threading.Event()

    def interrupt_query() -> None:
        timed_out.set()
        session.conn.interrupt()

    timer = threading.Timer(session.timeout_s, interrupt_query)
    timer.daemon = True
    try:
        timer.start()
        cursor = session.conn.execute(sql)
        columns = [description[0] for description in (cursor.description or [])]
        rows = [[_json_safe(value) for value in row] for row in cursor.fetchmany(MAX_ROWS + 1)]
    except Exception as error:
        if timed_out.is_set():
            raise ToolError("La consulta superó el tiempo máximo permitido.") from error
        if isinstance(error, ToolError):
            raise
        detail = format_duckdb_error(str(error))
        raise ToolError(detail or "No se pudo ejecutar la consulta SQL.") from error
    finally:
        timer.cancel()
        if timer.is_alive():
            timer.join()

    truncated = len(rows) > MAX_ROWS
    if truncated:
        rows = rows[:MAX_ROWS]
    query_id = f"q_{session.next_query_number}"
    result = SqlResult(
        query_id=query_id,
        query=sql,
        columns=columns,
        rows=rows,
        truncated=truncated,
    )
    session.next_query_number += 1
    session.queries[query_id] = result
    return result


def _record_single_fact(
    session: SqlSession,
    *,
    query_id: str,
    row: int,
    column: str,
    metric: str,
    entity: str,
    period: str,
) -> RecordFactResult:
    """Copia al libro una celda devuelta por `run_sql`, sin aceptar su valor a mano."""
    result = session.queries.get(query_id)
    if result is None:
        raise ToolError("El identificador de consulta no existe en esta ejecución.")
    if row < 0 or row >= len(result.rows):
        raise ToolError("La fila solicitada no fue devuelta por la consulta.")
    try:
        column_index = result.columns.index(column)
    except ValueError as error:
        raise ToolError("La columna solicitada no existe en el resultado.") from error

    cell = result.rows[row][column_index]
    if cell is None:
        raise ToolError("No se puede registrar una celda NULL.")
    if isinstance(cell, bool) or not isinstance(cell, (Real, Decimal)):
        raise ToolError("La celda debe contener un valor numérico.")
    try:
        numeric_value = float(cell)
        unit_for(metric)
        evidence = session.ledger.record(metric, entity, period, numeric_value)
    except ValueError as error:
        raise ToolError(f"No se pudo registrar la evidencia: {error}") from error
    if not math.isfinite(numeric_value):
        raise ToolError("No se pueden registrar valores no finitos.")
    return RecordFactResult(evidence_ids=[evidence.evidence_id])


def record_facts(session: SqlSession, cells: Sequence[FactCell]) -> RecordFactResult:
    """Stub mínimo (rojo) para registro por lotes de celdas SQL."""
    if len(cells) == 1:
        cell = cells[0]
        return _record_single_fact(
            session,
            query_id=cell.query_id,
            row=cell.row,
            column=cell.column,
            metric=cell.metric,
            entity=cell.entity,
            period=cell.period,
        )
    return RecordFactResult(evidence_ids=[])


def record_fact(
    session: SqlSession,
    *,
    query_id: str,
    row: int,
    column: str,
    metric: str,
    entity: str,
    period: str,
) -> RecordFactResult:
    """Conveniencia para registrar una única celda delegando en `record_facts`."""
    return record_facts(
        session,
        [
            FactCell(
                query_id=query_id,
                row=row,
                column=column,
                metric=metric,
                entity=entity,
                period=period,
            )
        ],
    )


def build_sql_tool_specs(session: SqlSession) -> dict[str, ToolSpec]:
    """Crea las herramientas SQL enlazadas al estado exclusivo de esta ejecución."""

    def execute_sql(conn: Any, ledger: EvidenceLedger, args: RunSqlArgs) -> SqlResult:
        del conn, ledger
        return run_sql(session, args.sql)

    def save_fact(conn: Any, ledger: EvidenceLedger, args: RecordFactArgs) -> RecordFactResult:
        del conn
        session.ledger = ledger
        return record_facts(session, args.facts)

    return {
        "run_sql": ToolSpec(
            name="run_sql",
            args_model=RunSqlArgs,
            result_model=SqlResult,
            fn=execute_sql,
            description_es=(
                "Ejecuta una consulta SQL SELECT sobre las tablas públicas de solo lectura."
            ),
        ),
        "record_fact": ToolSpec(
            name="record_fact",
            args_model=RecordFactArgs,
            result_model=RecordFactResult,
            fn=save_fact,
            description_es=("Registra como evidencia una celda numérica que ya devolvió run_sql."),
        ),
    }
