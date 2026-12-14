"""Contrato de `run_sql` y del libro propio de evidencias del agente B (T5.2, rojo)."""

import json
import math
from decimal import Decimal

import duckdb
import pytest
from pydantic import ValidationError

from campaignpilot.agent.prompts import tool_schemas
from campaignpilot.sql_agent.engine import ToolError
from campaignpilot.sql_agent.toolkit import build_sql_toolkit
from campaignpilot.sql_agent.tools import (
    FactCell,
    RecordFactArgs,
    SqlResult,
    SqlSession,
    record_fact,
    record_facts,
    run_sql,
)


@pytest.fixture
def session():
    """Sesión SQL propia con base pequeña para ejecución offline."""
    conn = duckdb.connect(":memory:")
    conn.execute("CREATE TABLE ad_metrics_hourly (spend DOUBLE)")
    conn.execute("INSERT INTO ad_metrics_hourly VALUES (1), (2), (3)")
    # Tablas base creadas ANTES de la sesión (fijan su catálogo permitido). Se preparan con
    # `range` directamente sobre la conexión: el validador de B rechaza toda función de tabla.
    conn.execute("CREATE TABLE numbers_100 AS SELECT i FROM range(100) AS r(i)")
    conn.execute("CREATE TABLE numbers_101 AS SELECT i FROM range(101) AS r(i)")
    conn.execute("CREATE TABLE large_base AS SELECT i FROM range(5000) AS r(i)")
    current = SqlSession(conn)
    try:
        yield current
    finally:
        conn.close()


def test_ca4_row_limit_has_exact_and_over_limit_boundaries(session):
    """El límite distingue exactamente 100 resultados del siguiente resultado adicional."""
    exact = run_sql(session, "SELECT i FROM numbers_100")
    over = run_sql(session, "SELECT i FROM numbers_101")

    assert exact is not None
    assert len(exact.rows) == 100
    assert exact.truncated is False
    assert over is not None
    assert len(over.rows) == 100
    assert over.truncated is True


def test_ca5_timeout_interrupts_query_and_keeps_connection_usable(session):
    """Una consulta costosa se corta dentro del límite y la conexión admite otra consulta."""
    session.timeout_s = 0.2
    error = None
    try:
        run_sql(
            session,
            "SELECT count(*) FROM large_base AS a, large_base AS b, large_base AS c",
        )
    except ToolError as caught:
        error = caught

    assert error is not None
    assert "tiempo" in str(error).casefold()
    assert session.conn.execute("SELECT 42").fetchone() == (42,)


def test_ca6_result_has_sequential_query_metadata_and_stable_json(session):
    """Cada consulta conserva SQL, columnas, filas y una serialización JSON finita."""
    first = run_sql(
        session,
        "SELECT 1.25::DECIMAL(8, 2) AS amount, 'cmp_06' AS entity, '2026-W48' AS period",
    )
    second = run_sql(session, "SELECT 'Infinity'::DOUBLE AS not_finite")

    assert first is not None
    assert first.query_id == "q_1"
    assert first.query.startswith("SELECT")
    assert first.columns == ["amount", "entity", "period"]
    assert first.rows[0][0] == Decimal("1.25")
    assert second is not None
    assert second.query_id == "q_2"
    serialized = json.dumps(second.model_dump(mode="json"), allow_nan=False, sort_keys=True)
    assert serialized == json.dumps(second.model_dump(mode="json"), allow_nan=False, sort_keys=True)
    assert isinstance(second.rows[0][0], (str, int, float, type(None)))
    if isinstance(second.rows[0][0], float):
        assert math.isfinite(second.rows[0][0])


def test_ca7_record_fact_arguments_forbid_manual_value():
    """El modelo de argumentos no permite inyectar un valor que no venga de la celda."""
    cell = {
        "query_id": "q_1",
        "row": 0,
        "column": "cpa",
        "metric": "cpa",
        "entity": "cmp_06",
        "period": "2026-W48",
    }
    assert "value" not in FactCell.model_fields
    with pytest.raises(ValidationError):
        RecordFactArgs.model_validate({"facts": [{**cell, "value": 99.0}]})


def _session_with_query(*, rows, columns=("cpa",), truncated=False):
    """Prepara una salida SQL ya devuelta para aislar las validaciones de `record_fact`."""
    conn = duckdb.connect(":memory:")
    current = SqlSession(conn)
    current.queries["q_1"] = SqlResult(
        query_id="q_1",
        query="SELECT cpa FROM ad_metrics_daily",
        columns=list(columns),
        rows=rows,
        truncated=truncated,
    )
    return current, conn


def test_ca7_record_fact_copies_cell_to_ledger_without_value_argument():
    """La evidencia conserva exactamente la celda consultada y recibe un id secuencial."""
    current, conn = _session_with_query(rows=[[12.5]])
    try:
        result = record_fact(
            current,
            query_id="q_1",
            row=0,
            column="cpa",
            metric="cpa",
            entity="cmp_06",
            period="2026-W48",
        )
        assert result is not None
        assert len(result.evidence_ids) == 1
        evidence = current.ledger.get(result.evidence_ids[0])
        assert evidence.evidence_id == "ev_1"
        assert evidence.value == 12.5
        assert evidence.metric == "cpa"
        assert evidence.entity == "cmp_06"
        assert evidence.period == "2026-W48"
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("query_id", "row", "column", "metric", "entity", "period", "cell", "truncated"),
    [
        ("no_existe", 0, "cpa", "cpa", "cmp_06", "2026-W48", 12.5, False),
        ("q_1", 1, "cpa", "cpa", "cmp_06", "2026-W48", 12.5, False),
        ("q_1", 0, "missing", "cpa", "cmp_06", "2026-W48", 12.5, False),
        ("q_1", 0, "cpa", "cpa", "cmp_06", "2026-W48", None, False),
        ("q_1", 0, "cpa", "cpa", "cmp_06", "2026-W48", "12.5", False),
        ("q_1", 0, "cpa", "cpa", "cmp_06", "2026-W48", True, False),
        ("q_1", 0, "cpa", "no_metric", "cmp_06", "2026-W48", 12.5, False),
        ("q_1", 0, "cpa", "cpa", "campaña 6", "2026-W48", 12.5, False),
        ("q_1", 0, "cpa", "cpa", "cmp_06", "no_periodo", 12.5, False),
    ],
)
def test_ca7_rejects_invalid_or_unreturned_cells(
    query_id, row, column, metric, entity, period, cell, truncated
):
    """No se puede registrar una celda ausente, inválida, truncada o fuera del catálogo."""
    current, conn = _session_with_query(rows=[[cell]], truncated=truncated)
    try:
        with pytest.raises(ToolError, match=r"[A-Za-zÁÉÍÓÚáéíóúñÑ]"):
            record_fact(
                current,
                query_id=query_id,
                row=row,
                column=column,
                metric=metric,
                entity=entity,
                period=period,
            )
    finally:
        conn.close()


def test_t56a_ca3_execution_error_exposes_duckdb_first_line_and_function_name():
    """T5.6a CA-3: un fallo de ejecución en DuckDB expone su primera línea sin rutas locales."""
    conn = duckdb.connect(":memory:")
    conn.execute("CREATE TABLE daily_metrics (date DATE, spend DOUBLE)")
    conn.execute("INSERT INTO daily_metrics VALUES ('2026-11-23', 10.0)")
    current = SqlSession(conn)
    try:
        with pytest.raises(ToolError) as exc_info:
            run_sql(current, "SELECT iso_week_of(date) FROM daily_metrics")
        message = str(exc_info.value)
        assert "iso_week_of" in message
        assert "\n" not in message
        assert len(message) <= 200
        assert "/Users/" not in message and "/tmp/" not in message and "\\" not in message
    finally:
        conn.close()


def test_t56a_ca3_execution_error_truncated_to_200_chars(session):
    """T5.6a CA-3: la frontera de error largo en ejecución queda en <= 200 caracteres."""
    long_fn = "fn_" + ("x" * 240)
    with pytest.raises(ToolError) as exc_info:
        run_sql(session, f"SELECT {long_fn}(spend) FROM ad_metrics_hourly")
    message = str(exc_info.value)
    assert len(message) <= 200
    assert "\n" not in message


def _sample_cell(**overrides) -> dict:
    """Construye una celda válida reutilizable para pruebas de esquema y lotes."""
    base = {
        "query_id": "q_1",
        "row": 0,
        "column": "cpa",
        "metric": "cpa",
        "entity": "cmp_06",
        "period": "2026-W48",
    }
    base.update(overrides)
    return base


def test_t56b_ca1_batch_records_three_cells_in_order_and_is_idempotent():
    """T5.6b CA-1: un lote de 3 celdas devuelve 3 ids en orden y una repetida reutiliza id."""
    current, conn = _session_with_query(
        columns=("cpa", "spend"),
        rows=[[12.5, 100.0], [18.0, 200.0]],
    )
    try:
        cells = [
            FactCell.model_validate(_sample_cell(row=0, column="cpa", metric="cpa")),
            FactCell.model_validate(_sample_cell(row=1, column="cpa", metric="cpa", entity="meta")),
            FactCell.model_validate(_sample_cell(row=0, column="spend", metric="spend")),
        ]
        result = record_facts(current, cells)
        assert result.evidence_ids == ["ev_1", "ev_2", "ev_3"]
        assert current.ledger.get("ev_1").value == 12.5
        assert current.ledger.get("ev_2").value == 18.0
        assert current.ledger.get("ev_3").value == 100.0

        repeated = record_facts(current, [cells[0], cells[2]])
        assert repeated.evidence_ids == ["ev_1", "ev_3"]
        assert len(current.ledger) == 3
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("bad_overrides", "bad_cell_value"),
    [
        ({"query_id": "no_existe"}, 18.0),
        ({"row": 2}, 18.0),
        ({"column": "missing"}, 18.0),
        ({}, None),
        ({}, "18.0"),
        ({}, True),
        ({}, float("nan")),
        ({"metric": "no_metric"}, 18.0),
        ({"entity": "campaña 6"}, 18.0),
        ({"period": "no_periodo"}, 18.0),
    ],
)
def test_t56b_ca2_batch_is_atomic_when_third_cell_is_invalid(bad_overrides, bad_cell_value):
    """T5.6b CA-2: si falla la 3.ª celda, lanza `Celda 2: ...` y deja el libro vacío."""
    current, conn = _session_with_query(
        columns=("cpa", "spend"),
        rows=[[12.5, 100.0], [bad_cell_value, 200.0]],
    )
    try:
        third_payload = {**_sample_cell(row=1, column="cpa", metric="cpa"), **bad_overrides}
        cells = [
            FactCell.model_validate(_sample_cell(row=0, column="cpa", metric="cpa")),
            FactCell.model_validate(_sample_cell(row=0, column="spend", metric="spend")),
            FactCell.model_validate(third_payload),
        ]
        with pytest.raises(ToolError) as exc_info:
            record_facts(current, cells)
        assert str(exc_info.value).startswith("Celda 2:")
        assert len(current.ledger) == 0
    finally:
        conn.close()


def test_t56b_ca3_batch_size_boundaries():
    """T5.6b CA-3: acepta 6 celdas, rechaza 7 y rechaza 0."""
    six = RecordFactArgs.model_validate({"facts": [_sample_cell() for _ in range(6)]})
    assert len(six.facts) == 6

    with pytest.raises(ValidationError):
        RecordFactArgs.model_validate({"facts": [_sample_cell() for _ in range(7)]})

    with pytest.raises(ValidationError):
        RecordFactArgs.model_validate({"facts": []})


def test_t56b_ca4_fact_cell_forbids_manual_value():
    """T5.6b CA-4: `FactCell` rechaza cualquier campo `value` manual."""
    assert "value" not in FactCell.model_fields
    with pytest.raises(ValidationError):
        FactCell.model_validate({**_sample_cell(), "value": 99.0})


def test_t56b_ca5_tool_schema_exposes_max_items_6_and_batch_description():
    """T5.6b CA-5: el esquema de `record_fact` expone `maxItems == 6` y rango 1-6."""
    conn = duckdb.connect(":memory:")
    try:
        toolkit, _session = build_sql_toolkit(conn)
        schemas = tool_schemas(toolkit.registry)
    finally:
        conn.close()

    schema = next(item for item in schemas if item.name == "record_fact")
    facts_prop = schema.parameters["properties"]["facts"]
    assert facts_prop.get("minItems") == 1
    assert facts_prop.get("maxItems") == 6
    assert "1" in schema.description and "6" in schema.description
