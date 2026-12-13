"""Punto de entrada del sistema C: diagnóstico determinista y redacción verificada."""

import time
from collections.abc import Callable
from typing import Any

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.loop import AgentConfig, AgentRun, TraceStep, _analysis_weeks
from campaignpilot.agent.render import render_answer
from campaignpilot.contracts import Action, AgentAnswer, AnswerStatus
from campaignpilot.detector import DetectorConfig
from campaignpilot.llm.providers import Provider
from campaignpilot.pipeline import PIPELINE_LEVERS, run_pipeline
from campaignpilot.system_c.evidence import collect_evidence
from campaignpilot.system_c.redactor import build_template_claims, redact_with_llm


def run_system_c(
    question: str,
    conn: object,
    campaign_channels: dict[str, str],
    provider: Provider | None,
    detector_config: DetectorConfig,
    config: AgentConfig = AgentConfig(),  # noqa: B008
    clock: Callable[[], float] = time.perf_counter,
) -> AgentRun:
    """Ejecuta el pipeline determinista y redacta claims con plantilla o LLM."""
    del question
    ledger = EvidenceLedger()
    trace: list[TraceStep] = []

    weeks = _analysis_weeks(conn)
    if weeks is None:
        answer = AgentAnswer(
            status=AnswerStatus.insufficient_data,
            root_causes=[],
            claims=[],
            actions=[],
        )
        return AgentRun(
            answer=answer,
            rendered=render_answer(answer, ledger),
            ledger=ledger,
            trace=trace,
            degraded_reason="sin_datos",
        )

    current, reference = weeks
    duck_conn: Any = conn
    diagnosis = run_pipeline(duck_conn, detector_config, week=current)
    calls = collect_evidence(
        conn,
        ledger,
        diagnosis.entities_by_cause,
        diagnosis.root_causes,
        current,
        reference,
    )

    if diagnosis.status == AnswerStatus.answered and len(ledger) == 0:
        answer = AgentAnswer(
            status=AnswerStatus.insufficient_data,
            root_causes=[],
            claims=[],
            actions=[],
        )
        return AgentRun(
            answer=answer,
            rendered=render_answer(answer, ledger),
            ledger=ledger,
            trace=trace,
            degraded_reason="sin_evidencias",
        )

    actions: list[Action] = []
    for call in calls:
        if call.cause is not None and call.evidence_ids:
            actions.append(
                Action(
                    lever=PIPELINE_LEVERS[call.cause][0],
                    target_entity=call.target,
                    evidence_ids=call.evidence_ids,
                    requires_human=True,
                )
            )
            if len(actions) == 3:
                break

    degraded_reason: str | None = None
    if provider is not None:
        llm_answer, degraded_reason = redact_with_llm(
            provider=provider,
            status=diagnosis.status,
            root_causes=diagnosis.root_causes,
            actions=actions,
            ledger=ledger,
            campaign_channels=campaign_channels,
            max_tokens=config.max_tokens,
            clock=clock,
            trace=trace,
        )
        if llm_answer is not None:
            return AgentRun(
                answer=llm_answer,
                rendered=render_answer(llm_answer, ledger),
                ledger=ledger,
                trace=trace,
                degraded_reason=None,
            )

    claims = build_template_claims(calls, ledger, diagnosis.status)
    trace.append(
        TraceStep(
            step=len(trace) + 1,
            kind="fallback",
            verdict="plantilla",
        )
    )
    answer = AgentAnswer(
        status=diagnosis.status,
        root_causes=diagnosis.root_causes,
        claims=claims,
        actions=actions,
    )
    return AgentRun(
        answer=answer,
        rendered=render_answer(answer, ledger),
        ledger=ledger,
        trace=trace,
        degraded_reason=degraded_reason,
    )
