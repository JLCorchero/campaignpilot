"""Contratos iniciales de las herramientas SQL y del libro propio de B."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from campaignpilot.agent.evidence import EvidenceLedger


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


class RecordFactArgs(SqlToolModel):
    """Celda existente y metadatos declarados que se copiarán al libro de B."""

    query_id: str = Field(min_length=1)
    row: int = Field(ge=0)
    column: str = Field(min_length=1)
    metric: str = Field(min_length=1)
    entity: str = Field(min_length=1)
    period: str = Field(min_length=1)


class RecordFactResult(SqlToolModel):
    """Identificador de la evidencia copiada desde una celda SQL."""

    evidence_id: str


class SqlSession:
    """Estado mutable que pertenece a una única ejecución de B."""

    def __init__(
        self,
        conn: Any,
        *,
        ledger: EvidenceLedger | None = None,
        timeout_s: float = 5.0,
    ) -> None:
        """Crea un estado vacío asociado a la conexión de esa ejecución."""
        self.conn = conn
        self.ledger = ledger or EvidenceLedger()
        self.timeout_s = timeout_s
        self.queries: dict[str, SqlResult] = {}
        self.next_query_number = 1


def run_sql(session: SqlSession, sql: str) -> SqlResult | None:
    """Ejecuta una consulta validada y conserva las filas para `record_fact`."""
    return None


def record_fact(
    session: SqlSession,
    *,
    query_id: str,
    row: int,
    column: str,
    metric: str,
    entity: str,
    period: str,
) -> RecordFactResult | None:
    """Copia al libro una celda devuelta por `run_sql`, sin aceptar su valor a mano."""
    return None
