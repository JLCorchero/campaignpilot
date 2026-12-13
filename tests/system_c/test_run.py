"""Tests de CA-3 a CA-7: diagnóstico fijo, redactor nulo/LLM y manejo de errores."""

import json

import pytest

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.loop import AgentConfig
from campaignpilot.agent.prompts import (
    DATA_CLOSE,
    DATA_OPEN,
    ROOT_CAUSE_CONVENTION,
    SCALE_CONVENTION,
)
from campaignpilot.agent.tools import TOOL_REGISTRY, ComparePeriodsArgs, compare_periods
from campaignpilot.agent.verifier import verify
from campaignpilot.contracts import AnswerStatus, Claim, EvidenceRef, Lever, RootCause
from campaignpilot.llm.providers import (
    ChatRequest,
    ChatResponse,
    ProviderError,
    ScriptedProvider,
)
from campaignpilot.llm.schema import strict_schema
from campaignpilot.system_c.prompts import C_REDACTION_PROMPT
from campaignpilot.system_c.redactor import RedactionDraft
from campaignpilot.system_c.run import run_system_c


class _RaisingProvider:
    """Doble de proveedor que lanza una excepción arbitraria."""

    name = "raising"
    model = "raising-model"

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def chat(self, req: ChatRequest) -> ChatResponse:
        del req
        raise self._exc


def _first_cpc_claim(conn) -> Claim:
    """Construye un claim válido usando la primera evidencia real de `cmp_06`."""
    ledger = EvidenceLedger()
    compare_periods(
        conn,
        ledger,
        ComparePeriodsArgs(
            entity="cmp_06",
            current="2026-W48",
            reference="2026-W47",
            metrics=["cpc", "ctr", "cvr"],
        ),
    )
    ev = ledger.get("ev_1")
    return Claim(
        text_template=f"El {ev.metric} de {ev.entity} en {ev.period} fue {{{ev.evidence_id}}}.",
        refs=[
            EvidenceRef(
                evidence_id=ev.evidence_id,
                metric=ev.metric,
                entity=ev.entity,
                period=ev.period,
            )
        ],
    )


@pytest.mark.parametrize(
    ("scenario_id", "expected_actions"),
    [
        ("sc_001", [(Lever.adjust_bid, "cmp_06")]),
        ("sc_003", [(Lever.fix_tracking, "meta")]),
        ("sc_004", [(Lever.raise_budget, "cmp_01")]),
    ],
)
def test_run_system_c_diagnosed_actions(
    world_factory,
    detector_config,
    scenario_id: str,
    expected_actions: list[tuple[Lever, str]],
):
    """CA-3: acciones fijas con `requires_human=True` y orden determinista."""
    conn, channels = world_factory(scenario_id)
    run = run_system_c(
        "¿Qué ha pasado en las campañas?",
        conn,
        channels,
        None,
        detector_config,
    )

    assert run.answer.status == AnswerStatus.answered
    assert [(a.lever, a.target_entity) for a in run.answer.actions] == expected_actions
    assert all(a.requires_human is True for a in run.answer.actions)
    assert all(len(a.evidence_ids) > 0 for a in run.answer.actions)


def test_run_system_c_confounded_sc_007_order(world_factory, detector_config):
    """CA-3: en `sc_007`, `fix_tracking` sobre `meta` va primero y después `adjust_bid`."""
    conn, channels = world_factory("sc_007")
    run = run_system_c(
        "¿Por qué ha subido el CPA en Meta?",
        conn,
        channels,
        None,
        detector_config,
    )

    assert run.answer.status == AnswerStatus.answered
    assert run.answer.root_causes == [RootCause.tracking_loss, RootCause.cpc_increase]
    assert len(run.answer.actions) == 2
    assert (run.answer.actions[0].lever, run.answer.actions[0].target_entity) == (
        Lever.fix_tracking,
        "meta",
    )
    assert run.answer.actions[1].lever == Lever.adjust_bid
    assert run.answer.actions[1].target_entity in {"cmp_06", "cmp_07", "cmp_08", "cmp_09", "cmp_10"}


def test_run_system_c_no_anomaly_sc_006(world_factory, detector_config):
    """CA-3: semana sana devuelve `no_anomaly`, sin causas ni acciones y con libro no vacío."""
    conn, channels = world_factory("sc_006")
    run = run_system_c(
        "¿Hay alguna anomalía?",
        conn,
        channels,
        None,
        detector_config,
    )

    assert run.answer.status == AnswerStatus.no_anomaly
    assert run.answer.root_causes == []
    assert run.answer.actions == []
    assert len(run.ledger) > 0


def test_run_system_c_trims_actions_to_three(world_factory, detector_config):
    """CA-3 (frontera): con 4 llamadas candidatas, `actions` se recorta a 3."""
    conn, channels = world_factory("sc_001")
    # Disparamos cpc_increase también en cmp_07, cmp_08 y cmp_09 en W48.
    conn.execute(
        """
        UPDATE ad_metrics_daily
        SET spend = spend * 4.0
        WHERE campaign_id IN ('cmp_07', 'cmp_08', 'cmp_09')
          AND date BETWEEN DATE '2026-11-23' AND DATE '2026-11-29'
        """
    )
    run = run_system_c(
        "¿Por qué ha subido el CPC?",
        conn,
        channels,
        None,
        detector_config,
    )

    assert run.answer.status == AnswerStatus.answered
    assert len(run.answer.actions) == 3
    assert [a.target_entity for a in run.answer.actions] == ["cmp_06", "cmp_07", "cmp_08"]


def test_run_system_c_empty_ledger_on_answered_abstains(world_factory, detector_config):
    """CA-3: si `answered` deja el libro vacío, devuelve `insufficient_data` y `sin_evidencias`."""
    conn, channels = world_factory("sc_004")
    conn.execute("UPDATE campaigns SET daily_budget = NULL WHERE campaign_id = 'cmp_01'")
    run = run_system_c(
        "¿Qué pasa con cmp_01?",
        conn,
        channels,
        None,
        detector_config,
    )

    assert run.answer.status == AnswerStatus.insufficient_data
    assert run.answer.root_causes == []
    assert run.answer.actions == []
    assert run.degraded_reason == "sin_evidencias"


@pytest.mark.parametrize("scenario_id", ["sc_001", "sc_006"])
def test_null_redactor_validates_renders_and_ignores_question(
    world_factory, detector_config, scenario_id: str
):
    """CA-4: redactor nulo verifica, renderiza, traza plantilla y no depende de la pregunta."""
    conn, channels = world_factory(scenario_id)
    run1 = run_system_c("¿Por qué subió el CPA en Meta?", conn, channels, None, detector_config)
    run2 = run_system_c("¿Qué día rindió mejor TikTok?", conn, channels, None, detector_config)

    assert verify(run1.answer, run1.ledger, channels).ok is True
    assert len(run1.rendered.text_lines) >= 1
    assert run1.degraded_reason is None
    assert any(step.kind == "fallback" and step.verdict == "plantilla" for step in run1.trace)
    assert run1.answer == run2.answer
    assert run1.rendered == run2.rendered
    assert run1.ledger.entries() == run2.ledger.entries()


def test_llm_redactor_happy_path_preserves_diagnosis(world_factory, detector_config, chat_response):
    """CA-5: camino feliz usa claims del LLM y conserva estado, causas y acciones idénticos."""
    conn, channels = world_factory("sc_001")
    null_run = run_system_c("¿Qué pasó?", conn, channels, None, detector_config)
    claim = _first_cpc_claim(conn)
    provider = ScriptedProvider(
        [chat_response(content=RedactionDraft(claims=[claim]).model_dump_json())]
    )

    run = run_system_c("¿Qué pasó?", conn, channels, provider, detector_config)

    assert run.answer.claims == [claim]
    assert run.answer.status == null_run.answer.status
    assert run.answer.root_causes == null_run.answer.root_causes
    assert run.answer.actions == null_run.answer.actions
    assert run.degraded_reason is None
    assert verify(run.answer, run.ledger, channels).ok is True
    assert len(provider.requests) == 1


def test_llm_redactor_request_contract(world_factory, detector_config, chat_response):
    """CA-5: la petición no lleva la pregunta ni tools, incluye convenciones y datos envueltos."""
    conn, channels = world_factory("sc_001")
    claim = _first_cpc_claim(conn)
    question = "PREGUNTA_SECRETA_QUE_NO_DEBE_VIAJAR"
    config = AgentConfig(max_tokens=1234)
    provider = ScriptedProvider(
        [chat_response(content=RedactionDraft(claims=[claim]).model_dump_json())]
    )

    run_system_c(question, conn, channels, provider, detector_config, config=config)

    assert len(provider.requests) == 1
    req = provider.requests[0]
    assert req.tools is None
    assert req.max_tokens == 1234
    assert req.response_schema == strict_schema(RedactionDraft)
    assert len(req.messages) == 2

    system_msg, user_msg = req.messages
    assert system_msg.role == "system"
    assert ROOT_CAUSE_CONVENTION in C_REDACTION_PROMPT
    assert SCALE_CONVENTION in C_REDACTION_PROMPT
    assert ROOT_CAUSE_CONVENTION in (system_msg.content or "")
    assert SCALE_CONVENTION in (system_msg.content or "")
    assert "{ev_N}" in (system_msg.content or "")
    assert "no puedes cambiar estado, causas ni acciones" in (system_msg.content or "").lower()
    for tool_name in TOOL_REGISTRY:
        assert tool_name not in C_REDACTION_PROMPT

    assert user_msg.role == "user"
    user_text = user_msg.content or ""
    assert DATA_OPEN in user_text and DATA_CLOSE in user_text
    assert question not in (system_msg.content or "")
    assert question not in user_text
    inner = user_text.split(DATA_OPEN, 1)[1].split(DATA_CLOSE, 1)[0]
    payload = json.loads(inner)
    assert set(payload) == {"diagnostico", "evidencias"}
    assert set(payload["diagnostico"]) == {"status", "root_causes", "actions"}
    assert len(payload["evidencias"]) > 0


def test_llm_redactor_rejects_diagnosis_fields_and_falls_back(
    world_factory, detector_config, chat_response
):
    """CA-6: un doble que intenta cambiar `status`/`root_causes`/`actions` es rechazado (máx 2)."""
    conn, channels = world_factory("sc_001")
    null_run = run_system_c("¿Qué pasó?", conn, channels, None, detector_config)
    claim = _first_cpc_claim(conn)
    bad_payload = json.dumps(
        {
            "status": "no_anomaly",
            "root_causes": [],
            "actions": [],
            "claims": [claim.model_dump(mode="json")],
        }
    )
    provider = ScriptedProvider(
        [chat_response(content=bad_payload), chat_response(content=bad_payload)]
    )

    run = run_system_c("¿Qué pasó?", conn, channels, provider, detector_config)

    assert len(provider.requests) == 2
    assert run.degraded_reason == "plantilla_redactor"
    assert run.answer.status == null_run.answer.status
    assert run.answer.root_causes == null_run.answer.root_causes
    assert run.answer.actions == null_run.answer.actions
    assert verify(run.answer, run.ledger, channels).ok is True


def test_llm_redactor_bad_marker_twice_falls_back_to_template(
    world_factory, detector_config, chat_response
):
    """CA-6: `{ev_999}` dos veces falla la verificación y cae a plantilla determinista."""
    conn, channels = world_factory("sc_001")
    bad_claim = Claim(
        text_template="El CPC subió a {ev_999}.",
        refs=[EvidenceRef(evidence_id="ev_999", metric="cpc", entity="cmp_06", period="2026-W48")],
    )
    bad_json = RedactionDraft(claims=[bad_claim]).model_dump_json()
    provider = ScriptedProvider([chat_response(content=bad_json), chat_response(content=bad_json)])

    run = run_system_c("¿Qué pasó?", conn, channels, provider, detector_config)

    assert len(provider.requests) == 2
    assert run.degraded_reason == "plantilla_redactor"
    assert verify(run.answer, run.ledger, channels).ok is True


def test_llm_redactor_recovers_on_second_attempt_without_consuming_third(
    world_factory, detector_config, chat_response
):
    """CA-6 (frontera): 1er intento inválido y 2º válido → claims del LLM y 3er guion sin usar."""
    conn, channels = world_factory("sc_001")
    bad_claim = Claim(
        text_template="El CPC subió a {ev_999}.",
        refs=[EvidenceRef(evidence_id="ev_999", metric="cpc", entity="cmp_06", period="2026-W48")],
    )
    good_claim = _first_cpc_claim(conn)
    provider = ScriptedProvider(
        [
            chat_response(content=RedactionDraft(claims=[bad_claim]).model_dump_json()),
            chat_response(content=RedactionDraft(claims=[good_claim]).model_dump_json()),
            chat_response(content=RedactionDraft(claims=[bad_claim]).model_dump_json()),
        ]
    )

    run = run_system_c("¿Qué pasó?", conn, channels, provider, detector_config)

    assert len(provider.requests) == 2
    assert len(provider.script) == 1
    assert run.degraded_reason is None
    assert run.answer.claims == [good_claim]
    retry_msg = provider.requests[1].messages[-1].content or ""
    assert DATA_OPEN in retry_msg and "incidencias" in retry_msg


def test_llm_redactor_provider_error_falls_back_to_template(world_factory, detector_config):
    """CA-7: `ProviderError` cae a plantilla con `degraded_reason='proveedor:<type>'`."""
    conn, channels = world_factory("sc_001")
    null_run = run_system_c("¿Qué pasó?", conn, channels, None, detector_config)
    provider = _RaisingProvider(ProviderError("openrouter", "rate_limit", 429))

    run = run_system_c("¿Qué pasó?", conn, channels, provider, detector_config)

    assert run.degraded_reason == "proveedor:rate_limit"
    assert run.answer.status == null_run.answer.status
    assert run.answer.root_causes == null_run.answer.root_causes
    assert run.answer.actions == null_run.answer.actions
    assert verify(run.answer, run.ledger, channels).ok is True


def test_llm_redactor_propagates_unexpected_exception(world_factory, detector_config):
    """CA-7: cualquier excepción distinta de `ProviderError` se propaga sin capturar."""
    conn, channels = world_factory("sc_001")
    provider = _RaisingProvider(RuntimeError("presupuesto agotado"))

    with pytest.raises(RuntimeError, match="presupuesto agotado"):
        run_system_c("¿Qué pasó?", conn, channels, provider, detector_config)
