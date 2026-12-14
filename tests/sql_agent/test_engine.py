"""Contrato de la copia aislada y del validador de consultas de B (T5.2, rojo)."""

import json
from pathlib import Path

import duckdb
import pytest

from campaignpilot.sql_agent.engine import (
    MAX_ROWS,
    TIMEOUT_S,
    ToolError,
    open_readonly_copy,
    validate_select,
)


@pytest.fixture
def source_conn():
    """Base efímera con variación real y nombres públicos de tabla."""
    conn = duckdb.connect(":memory:")
    conn.execute("CREATE TABLE campaigns (campaign_id VARCHAR, name VARCHAR)")
    conn.execute("INSERT INTO campaigns VALUES ('cmp_01', 'campaña')")
    conn.execute("CREATE TABLE ad_metrics_daily (date DATE, spend DOUBLE)")
    conn.execute("INSERT INTO ad_metrics_daily VALUES ('2026-11-23', 12.5)")
    try:
        yield conn
    finally:
        conn.close()


def test_ca2_readonly_copy_is_separate_and_blocks_mutation(source_conn):
    """La copia comparte contenido, no conexión, y rechaza escrituras y cambios de ajuste."""
    expected = source_conn.execute("SELECT * FROM ad_metrics_daily").fetchall()
    with open_readonly_copy(source_conn) as copied:
        is_separate = copied is not source_conn
        copied_rows = copied.execute("SELECT * FROM ad_metrics_daily").fetchall()
        rejected = []
        for sql in (
            "CREATE TABLE forbidden (x INTEGER)",
            "INSERT INTO ad_metrics_daily VALUES ('2026-11-24', 3)",
            "SET enable_external_access=true",
        ):
            try:
                copied.execute(sql)
            except duckdb.Error:
                rejected.append(sql)
        source_unchanged = (
            source_conn.execute("SELECT * FROM ad_metrics_daily").fetchall() == expected
        )
    assert is_separate and copied_rows == expected and len(rejected) == 3 and source_unchanged


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE TABLE x(a INT)",
        "DROP TABLE campaigns",
        "INSERT INTO campaigns VALUES ('cmp_02', 'x')",
        "UPDATE campaigns SET name='x'",
        "DELETE FROM campaigns",
        "ATTACH ':memory:' AS other",
        "COPY campaigns TO 'x.csv'",
        "EXPORT DATABASE 'out'",
        "PRAGMA version",
        "CALL duckdb_tables()",
        "INSTALL json",
        "LOAD json",
        "SET enable_external_access=true",
        "SELECT * FROM read_text('x')",
        "SELECT * FROM glob('*')",
        "SELECT * FROM duckdb_settings()",
        "SELECT * FROM 'datos.csv'",
        "SELECT * FROM information_schema.tables",
        "WITH public_name AS (SELECT * FROM forbidden_table) SELECT * FROM public_name",
        "SELECT * FROM (SELECT * FROM information_schema.tables) AS hidden_relation",
        "SELECT 1; SELECT 2",
    ],
)
def test_ca3_rejects_non_selects_and_unsafe_relations(source_conn, sql):
    """Cada sentencia o relación fuera del subconjunto público falla en español."""
    with pytest.raises(ToolError, match=r"[A-Za-zÁÉÍÓÚáéíóúñÑ]"):
        validate_select(source_conn, sql, {"campaigns", "ad_metrics_daily"})


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT spend FROM ad_metrics_daily",
        "SELECT m.spend FROM ad_metrics_daily AS m JOIN campaigns AS c USING (campaign_id)",
        "WITH ad_metrics_daily AS (SELECT 2 AS spend) SELECT spend FROM ad_metrics_daily",
        "SELECT 1 UNION ALL SELECT 2",
        "SELECT spend FROM ad_metrics_daily WHERE spend IN (SELECT spend FROM ad_metrics_daily)",
    ],
)
def test_ca3_accepts_select_join_cte_union_and_nested_select(source_conn, sql):
    """El subconjunto de solo lectura admite consultas relacionales compuestas seguras."""
    assert validate_select(source_conn, sql, {"campaigns", "ad_metrics_daily"}) is not None


def test_ca3_duckdb_json_serializer_shape_and_non_select_behavior(source_conn):
    """El serializador entrega un objeto con sentencias y marca no-SELECT como error."""
    select_ast = json.loads(
        source_conn.execute(
            "SELECT json_serialize_sql(?)", ["SELECT spend FROM ad_metrics_daily"]
        ).fetchone()[0]
    )
    create_ast = json.loads(
        source_conn.execute("SELECT json_serialize_sql(?)", ["CREATE TABLE x(a INT)"]).fetchone()[0]
    )
    multi_ast = json.loads(
        source_conn.execute("SELECT json_serialize_sql(?)", ["SELECT 1; SELECT 2"]).fetchone()[0]
    )

    assert select_ast["error"] is False
    assert len(select_ast["statements"]) == 1
    assert select_ast["statements"][0]["node"]["type"] == "SELECT_NODE"
    assert create_ast["error"] is True
    assert "Only SELECT" in create_ast["error_message"]
    assert len(multi_ast["statements"]) == 2


def test_ca4_limits_are_fixed_by_the_ticket():
    """Los límites públicos del motor coinciden con el presupuesto aprobado."""
    assert MAX_ROWS == 100
    assert TIMEOUT_S == 5.0


def test_ca2_readonly_copy_lives_outside_the_repository(source_conn):
    """La copia temporal no se escribe en el árbol del repositorio."""
    repo_root = Path(__file__).resolve().parents[2]
    with open_readonly_copy(source_conn) as copied:
        database_file = Path(
            copied.execute(
                "SELECT path FROM duckdb_databases() WHERE NOT internal AND path IS NOT NULL"
            ).fetchone()[0]
        ).resolve()
    assert repo_root not in database_file.parents
    assert not database_file.exists()


def test_t56a_ca2_parser_error_exposes_first_line_for_trailing_quote(source_conn):
    """T5.6a CA-2: un error de análisis expone la primera línea real de DuckDB."""
    with pytest.raises(ToolError) as exc_info:
        validate_select(source_conn, 'SELECT 1 AS x ORDER BY 1"', {"campaigns", "ad_metrics_daily"})
    message = str(exc_info.value)
    assert "unterminated quoted identifier" in message
    assert "\n" not in message


def test_t56a_ca2_non_select_still_rejected_with_select_only_message(source_conn):
    """T5.6a CA-2: una sentencia no-SELECT conserva el mensaje de solo SELECT."""
    with pytest.raises(ToolError) as exc_info:
        validate_select(source_conn, "DELETE FROM campaigns", {"campaigns", "ad_metrics_daily"})
    assert "solo se admiten consultas SELECT" in str(exc_info.value)


def test_t56a_ca2_parser_error_truncated_to_200_chars(source_conn):
    """T5.6a CA-2: la frontera del error de parser queda en <= 200 caracteres."""
    long_sql = 'SELECT "' + ("a" * 260)
    with pytest.raises(ToolError) as exc_info:
        validate_select(source_conn, long_sql, {"campaigns", "ad_metrics_daily"})
    message = str(exc_info.value)
    assert len(message) <= 200
    assert "\n" not in message
