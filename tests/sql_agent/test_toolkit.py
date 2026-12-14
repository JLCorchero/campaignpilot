"""Estado exclusivo por ejecución y fronteras públicas del toolkit de B (T5.2, rojo)."""

import duckdb

from campaignpilot.sql_agent.toolkit import build_sql_toolkit
from campaignpilot.sql_agent.tools import run_sql


def test_ca10_sessions_do_not_share_query_ids_or_rows():
    """Dos toolkits mantienen sus contadores y resultados SQL completamente separados."""
    first_conn = duckdb.connect(":memory:")
    second_conn = duckdb.connect(":memory:")
    first_conn.execute("CREATE TABLE source (value INTEGER)")
    second_conn.execute("CREATE TABLE source (value INTEGER)")
    first_conn.execute("INSERT INTO source VALUES (11)")
    second_conn.execute("INSERT INTO source VALUES (22)")
    try:
        _first_toolkit, first_session = build_sql_toolkit(first_conn)
        _second_toolkit, second_session = build_sql_toolkit(second_conn)
        first = run_sql(first_session, "SELECT value FROM source")
        second = run_sql(second_session, "SELECT value FROM source")

        assert first_session is not second_session
        assert first is not None and second is not None
        assert first.query_id == second.query_id == "q_1"
        assert first.rows == [[11]]
        assert second.rows == [[22]]
        assert first_session.queries is not second_session.queries
    finally:
        first_conn.close()
        second_conn.close()
