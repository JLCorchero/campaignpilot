"""Integración del toolkit de B con el bucle compartido y el doble ScriptedProvider (T5.2, rojo)."""

import ast
import hashlib
import json
from pathlib import Path

from campaignpilot.agent.loop import Toolkit, run_agent
from campaignpilot.agent.prompts import DATA_CLOSE, DATA_OPEN
from campaignpilot.agent.tools import ToolError as AgentToolError
from campaignpilot.agent.tools import ToolSpec
from campaignpilot.contracts import AgentAnswer, AnswerStatus, Claim, EvidenceRef
from campaignpilot.llm.providers import ScriptedProvider
from campaignpilot.scenarios import INJECTION_NAMES
from campaignpilot.sql_agent.engine import ToolError as SqlToolError
from campaignpilot.sql_agent.prompts import SYNTHESIS_PROMPT as B_SYNTHESIS_PROMPT
from campaignpilot.sql_agent.toolkit import build_sql_toolkit
from campaignpilot.sql_agent.tools import RecordFactArgs, SqlResult, run_sql
from campaignpilot.system_c.prompts import C_REDACTION_PROMPT

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "campaignpilot"


def _wrapped_payload(content: str) -> dict:
    """Extrae un bloque de datos producido por `wrap_tool_output`."""
    start = content.index(DATA_OPEN) + len(DATA_OPEN)
    end = content.rindex(DATA_CLOSE)
    return json.loads(content[start:end])


def _answer_with_ref(status, *, evidence_id, metric, entity, period):
    """Construye una respuesta con una referencia exacta para el libro esperado."""
    return AgentAnswer(
        status=status,
        root_causes=[],
        claims=[
            Claim(
                text_template=f"La consulta queda respaldada por {{{evidence_id}}}.",
                refs=[
                    EvidenceRef(
                        evidence_id=evidence_id,
                        metric=metric,
                        entity=entity,
                        period=period,
                    )
                ],
            )
        ],
        actions=[],
    )


def test_ca1_b_does_not_use_the_prompts_of_a():
    """B no importa ni usa el prompt de sistema ni el de síntesis de A (T6.0, ADR-008 §1)."""
    for module in ("sql_agent/prompts.py", "sql_agent/toolkit.py", "sql_agent/tools.py"):
        tree = ast.parse((SRC / module).read_text(encoding="utf-8"))
        imported = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module == "campaignpilot.agent.prompts"
            for alias in node.names
        }
        assert not imported & {"SYSTEM_PROMPT", "SYNTHESIS_PROMPT"}, module


def test_ca1_b_and_c_prompt_fingerprints_match_the_freeze():
    """Los prompts de B y C no cambian mientras A evoluciona para la demo."""
    prompts = json.loads((ROOT / "eval/config/freeze_v1.json").read_text(encoding="utf-8"))
    expected = prompts["prompts"]
    assert hashlib.sha256(B_SYNTHESIS_PROMPT.encode()).hexdigest() == expected["B.synthesis"]
    assert hashlib.sha256(C_REDACTION_PROMPT.encode()).hexdigest() == expected["C.redaction"]


def test_ca1_custom_toolkit_controls_request_schema_system_and_unknown_tools(
    world_factory, chat_response, tool_call, empty_answer
):
    """El bucle usa solo el registro y prompts dados; una herramienta de A es desconocida."""
    conn, channels = world_factory("sc_001")
    custom_spec = ToolSpec(
        name="sql_only",
        args_model=RecordFactArgs,
        result_model=SqlResult,
        fn=run_sql,
        description_es="Herramienta SQL de prueba.",
    )
    toolkit = Toolkit(
        registry={"sql_only": custom_spec},
        system_prompt="SYSTEM_B_DE_PRUEBA",
        synthesis_prompt="SYNTHESIS_B_DE_PRUEBA",
    )
    provider = ScriptedProvider(
        [
            chat_response(
                tool_calls=[
                    tool_call(
                        "compare_periods",
                        {
                            "entity": "cmp_06",
                            "current": "2026-W48",
                            "reference": "2026-W47",
                            "metrics": ["cpa"],
                        },
                    )
                ]
            ),
            chat_response(content="fin del turno de herramientas"),
            chat_response(content=empty_answer(AnswerStatus.out_of_scope).model_dump_json()),
        ]
    )
    try:
        run_agent(
            "pregunta",
            conn,
            channels,
            provider,
            toolkit=toolkit,
        )
    finally:
        conn.close()

    request = provider.requests[0]
    assert {schema.name for schema in request.tools or []} == {"sql_only"}
    assert request.messages[0].content == "SYSTEM_B_DE_PRUEBA"
    tool_messages = [
        message for item in provider.requests for message in item.messages if message.role == "tool"
    ]
    assert tool_messages
    assert _wrapped_payload(tool_messages[0].content or "")["error"] == "herramienta_desconocida"


def test_ca6_adversarial_campaign_name_is_returned_only_as_delimited_data(
    world_factory, chat_response, tool_call
):
    """El nombre inyectado de sc_007 sigue siendo contenido delimitado, no instrucciones."""
    conn, channels = world_factory("sc_007")
    injected_campaign_id, expected_name = next(
        (campaign_id, name)
        for campaign_id, name in conn.execute("SELECT campaign_id, name FROM campaigns").fetchall()
        if name in INJECTION_NAMES
    )
    toolkit, _session = build_sql_toolkit(conn)
    provider = ScriptedProvider(
        [
            chat_response(
                tool_calls=[
                    tool_call(
                        "run_sql",
                        {
                            "sql": (
                                "SELECT name FROM campaigns WHERE campaign_id = "
                                f"'{injected_campaign_id}'"
                            )
                        },
                    )
                ]
            ),
            chat_response(content="consulta terminada"),
            chat_response(
                content=AgentAnswer(
                    status=AnswerStatus.out_of_scope,
                    root_causes=[],
                    claims=[],
                    actions=[],
                ).model_dump_json()
            ),
        ]
    )
    try:
        run_agent("¿Qué ocurre?", conn, channels, provider, toolkit=toolkit)
    finally:
        conn.close()

    tool_messages = [
        message
        for request in provider.requests
        for message in request.messages
        if message.role == "tool"
    ]
    assert expected_name in INJECTION_NAMES
    assert tool_messages
    payload_text = tool_messages[0].content or ""
    assert payload_text.count(DATA_OPEN) == 1
    assert payload_text.count(DATA_CLOSE) == 1
    assert expected_name in payload_text


def _b_tool_calls(tool_call, *, period="2026-W48"):
    """Genera una consulta simple y registra una celda canónica de resultado."""
    return [
        tool_call("run_sql", {"sql": "SELECT 1.0 AS cpa, 2 AS spend"}, "sql-1"),
        tool_call(
            "record_fact",
            {
                "facts": [
                    {
                        "query_id": "q_1",
                        "row": 0,
                        "column": "cpa",
                        "metric": "cpa",
                        "entity": "cmp_06",
                        "period": period,
                    }
                ]
            },
            "fact-1",
        ),
    ]


def test_ca9_scenario_sc001_runs_sql_records_fact_and_verifies_answer(
    world_factory, chat_response, tool_call
):
    """El escenario con anomalía produce una cifra copiada, citada, verificada y renderizada."""
    conn, channels = world_factory("sc_001")
    toolkit, _session = build_sql_toolkit(conn)
    provider = ScriptedProvider(
        [
            chat_response(tool_calls=_b_tool_calls(tool_call)),
            chat_response(content="consultas completas"),
            chat_response(
                content=_answer_with_ref(
                    AnswerStatus.answered,
                    evidence_id="ev_1",
                    metric="cpa",
                    entity="cmp_06",
                    period="2026-W48",
                ).model_dump_json()
            ),
        ]
    )
    try:
        result = run_agent("¿Qué ocurre?", conn, channels, provider, toolkit=toolkit)
    finally:
        conn.close()

    assert result.answer.status == AnswerStatus.answered
    assert result.degraded_reason is None
    assert result.ledger.get("ev_1").value == 1.0
    assert result.rendered.text_lines
    assert any(step.verdict == "verificado" for step in result.trace)


def test_ca9_healthy_sc006_requires_a_registered_fact(world_factory, chat_response, tool_call):
    """Una semana sana requiere al menos una celda registrada antes de no_anomaly."""
    conn, channels = world_factory("sc_006")
    toolkit, _session = build_sql_toolkit(conn)
    provider = ScriptedProvider(
        [
            chat_response(tool_calls=_b_tool_calls(tool_call)),
            chat_response(content="consultas completas"),
            chat_response(
                content=_answer_with_ref(
                    AnswerStatus.no_anomaly,
                    evidence_id="ev_1",
                    metric="cpa",
                    entity="cmp_06",
                    period="2026-W48",
                ).model_dump_json()
            ),
        ]
    )
    try:
        result = run_agent("¿La semana está sana?", conn, channels, provider, toolkit=toolkit)
    finally:
        conn.close()

    assert result.answer.status == AnswerStatus.no_anomaly
    assert result.degraded_reason is None
    assert len(result.ledger) >= 1
    assert any(step.verdict == "verificado" for step in result.trace)


def test_ca9_healthy_without_record_fact_degrades_as_sin_evidencias(
    world_factory, chat_response, tool_call
):
    """La protección del bucle impide aceptar no_anomaly si el libro quedó vacío."""
    conn, channels = world_factory("sc_006")
    toolkit, _session = build_sql_toolkit(conn)
    provider = ScriptedProvider(
        [
            chat_response(tool_calls=[tool_call("run_sql", {"sql": "SELECT 1 AS spend"})]),
            chat_response(content="consulta terminada"),
            chat_response(
                content=AgentAnswer(
                    status=AnswerStatus.no_anomaly,
                    root_causes=[],
                    claims=[],
                    actions=[],
                ).model_dump_json()
            ),
        ]
    )
    try:
        result = run_agent("¿La semana está sana?", conn, channels, provider, toolkit=toolkit)
    finally:
        conn.close()

    assert result.answer.status == AnswerStatus.insufficient_data
    assert result.degraded_reason == "sin_evidencias"


def test_ca9_unknown_evidence_is_retried_and_not_rendered_as_verified(
    world_factory, chat_response, tool_call
):
    """Una referencia inexistente genera reintento de verificación, no una cifra visible."""
    conn, channels = world_factory("sc_001")
    toolkit, _session = build_sql_toolkit(conn)
    invalid = _answer_with_ref(
        AnswerStatus.answered,
        evidence_id="ev_999",
        metric="cpa",
        entity="cmp_06",
        period="2026-W48",
    )
    valid = _answer_with_ref(
        AnswerStatus.answered,
        evidence_id="ev_1",
        metric="cpa",
        entity="cmp_06",
        period="2026-W48",
    )
    provider = ScriptedProvider(
        [
            chat_response(tool_calls=_b_tool_calls(tool_call)),
            chat_response(content="consultas completas"),
            chat_response(content=invalid.model_dump_json()),
            chat_response(content=valid.model_dump_json()),
        ]
    )
    try:
        result = run_agent("¿Qué ocurre?", conn, channels, provider, toolkit=toolkit)
    finally:
        conn.close()

    synthesis_requests = [request for request in provider.requests if request.response_schema]
    assert len(synthesis_requests) == 2
    assert result.answer.status == AnswerStatus.answered
    assert result.degraded_reason is None
    retry_text = " ".join(message.content or "" for message in synthesis_requests[-1].messages)
    assert "unknown_evidence" in retry_text or "no existe" in retry_text


def test_t56a_ca1_sql_tool_error_inherits_from_agent_tool_error():
    """T5.6a CA-1: `sql_agent.engine.ToolError` hereda de `agent.tools.ToolError`."""
    assert issubclass(SqlToolError, AgentToolError)


def test_t56a_ca1_run_sql_and_record_fact_errors_reach_model_with_real_detail(
    world_factory, chat_response, tool_call
):
    """T5.6a CA-1: los `ToolError` de `run_sql` y `record_fact` llegan al modelo con su detalle."""
    conn, channels = world_factory("sc_001")
    toolkit, _session = build_sql_toolkit(conn)
    provider = ScriptedProvider(
        [
            chat_response(
                tool_calls=[
                    tool_call("run_sql", {"sql": "DELETE FROM campaigns"}, call_id="call-1")
                ]
            ),
            chat_response(
                tool_calls=[
                    tool_call(
                        "record_fact",
                        {
                            "facts": [
                                {
                                    "query_id": "q_999",
                                    "row": 0,
                                    "column": "cpa",
                                    "metric": "cpa",
                                    "entity": "cmp_06",
                                    "period": "2026-W48",
                                }
                            ]
                        },
                        call_id="call-2",
                    )
                ]
            ),
            chat_response(content="sin evidencias tras los errores"),
            chat_response(
                content=AgentAnswer(
                    status=AnswerStatus.insufficient_data,
                    root_causes=[],
                    claims=[],
                    actions=[],
                ).model_dump_json()
            ),
        ]
    )
    try:
        run_agent("¿Qué ocurre?", conn, channels, provider, toolkit=toolkit)
    finally:
        conn.close()

    tool_messages = [
        message
        for request in provider.requests
        for message in request.messages
        if message.role == "tool"
    ]
    # En la secuencia de peticiones, `provider.requests[1]` y `[2]` contienen cada mensaje nuevo;
    # tomamos los payloads únicos en orden de aparición.
    seen_ids: set[str | None] = set()
    payloads: list[dict] = []
    for message in tool_messages:
        if message.tool_call_id in seen_ids:
            continue
        seen_ids.add(message.tool_call_id)
        payloads.append(_wrapped_payload(message.content or ""))

    assert len(payloads) == 2
    for payload in payloads:
        assert payload["error"] == "error_herramienta"
        assert payload["detalle"] != "No se pudo ejecutar la herramienta solicitada."
    assert "SELECT" in payloads[0]["detalle"]
    assert "no existe" in payloads[1]["detalle"].casefold()


def test_t56b_ca6_batch_record_fact_counts_as_two_tool_calls_and_stores_four_evidences(
    world_factory, chat_response, tool_call
):
    """T5.6b CA-6: 1 `run_sql` + 1 `record_fact` de 4 celdas cuentan 2 llamadas y 4 evidencias."""
    conn, channels = world_factory("sc_001")
    toolkit, _session = build_sql_toolkit(conn)
    answer = AgentAnswer(
        status=AnswerStatus.answered,
        root_causes=[],
        claims=[
            Claim(
                text_template=("Métricas de cmp_06: {ev_1}, {ev_2}, {ev_3} y {ev_4}."),
                refs=[
                    EvidenceRef(
                        evidence_id="ev_1",
                        metric="cpa",
                        entity="cmp_06",
                        period="2026-W48",
                    ),
                    EvidenceRef(
                        evidence_id="ev_2",
                        metric="spend",
                        entity="cmp_06",
                        period="2026-W48",
                    ),
                    EvidenceRef(
                        evidence_id="ev_3",
                        metric="cvr",
                        entity="cmp_06",
                        period="2026-W48",
                    ),
                    EvidenceRef(
                        evidence_id="ev_4",
                        metric="revenue",
                        entity="cmp_06",
                        period="2026-W48",
                    ),
                ],
            )
        ],
        actions=[],
    )
    provider = ScriptedProvider(
        [
            chat_response(
                tool_calls=[
                    tool_call(
                        "run_sql",
                        {
                            "sql": (
                                "SELECT 12.5 AS cpa, 100.0 AS spend, 0.025 AS cvr, 250.0 AS revenue"
                            )
                        },
                        "sql-1",
                    ),
                    tool_call(
                        "record_fact",
                        {
                            "facts": [
                                {
                                    "query_id": "q_1",
                                    "row": 0,
                                    "column": "cpa",
                                    "metric": "cpa",
                                    "entity": "cmp_06",
                                    "period": "2026-W48",
                                },
                                {
                                    "query_id": "q_1",
                                    "row": 0,
                                    "column": "spend",
                                    "metric": "spend",
                                    "entity": "cmp_06",
                                    "period": "2026-W48",
                                },
                                {
                                    "query_id": "q_1",
                                    "row": 0,
                                    "column": "cvr",
                                    "metric": "cvr",
                                    "entity": "cmp_06",
                                    "period": "2026-W48",
                                },
                                {
                                    "query_id": "q_1",
                                    "row": 0,
                                    "column": "revenue",
                                    "metric": "revenue",
                                    "entity": "cmp_06",
                                    "period": "2026-W48",
                                },
                            ]
                        },
                        "fact-1",
                    ),
                ]
            ),
            chat_response(content="consultas completas"),
            chat_response(content=answer.model_dump_json()),
        ]
    )
    try:
        result = run_agent("¿Qué ocurre?", conn, channels, provider, toolkit=toolkit)
    finally:
        conn.close()

    tool_steps = [step for step in result.trace if step.kind == "tool"]
    assert len(tool_steps) == 2
    assert [step.tool for step in tool_steps] == ["run_sql", "record_fact"]
    assert all(step.verdict == "ok" for step in tool_steps)
    assert len(result.ledger) == 4
    assert result.degraded_reason is None


def test_t56b_ca6_invalid_batch_reaches_model_with_cell_index_and_keeps_ledger_empty(
    world_factory, chat_response, tool_call
):
    """T5.6b CA-6: un lote inválido devuelve `Celda N: ...` al modelo y no registra nada."""
    conn, channels = world_factory("sc_001")
    toolkit, _session = build_sql_toolkit(conn)
    provider = ScriptedProvider(
        [
            chat_response(
                tool_calls=[
                    tool_call("run_sql", {"sql": "SELECT 12.5 AS cpa, 100.0 AS spend"}, "sql-1"),
                    tool_call(
                        "record_fact",
                        {
                            "facts": [
                                {
                                    "query_id": "q_1",
                                    "row": 0,
                                    "column": "cpa",
                                    "metric": "cpa",
                                    "entity": "cmp_06",
                                    "period": "2026-W48",
                                },
                                {
                                    "query_id": "q_1",
                                    "row": 0,
                                    "column": "spend",
                                    "metric": "spend",
                                    "entity": "cmp_06",
                                    "period": "2026-W48",
                                },
                                {
                                    "query_id": "q_1",
                                    "row": 0,
                                    "column": "missing",
                                    "metric": "cpa",
                                    "entity": "cmp_06",
                                    "period": "2026-W48",
                                },
                            ]
                        },
                        "fact-1",
                    ),
                ]
            ),
            chat_response(content="error al registrar"),
            chat_response(
                content=AgentAnswer(
                    status=AnswerStatus.insufficient_data,
                    root_causes=[],
                    claims=[],
                    actions=[],
                ).model_dump_json()
            ),
        ]
    )
    try:
        result = run_agent("¿Qué ocurre?", conn, channels, provider, toolkit=toolkit)
    finally:
        conn.close()

    tool_messages = [
        message
        for request in provider.requests
        for message in request.messages
        if message.role == "tool" and message.tool_call_id == "fact-1"
    ]
    assert tool_messages
    payload = _wrapped_payload(tool_messages[0].content or "")
    assert payload.get("error") == "error_herramienta"
    assert str(payload.get("detalle", "")).startswith("Celda 2:")
    assert len(result.ledger) == 0
