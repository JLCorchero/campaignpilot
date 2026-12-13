"""Punto de entrada del sistema C: diagnóstico determinista y redacción verificada."""

import time
from collections.abc import Callable

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.loop import AgentConfig, AgentRun
from campaignpilot.agent.render import render_answer
from campaignpilot.contracts import AgentAnswer, AnswerStatus
from campaignpilot.detector import DetectorConfig
from campaignpilot.llm.providers import Provider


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
    del question, conn, campaign_channels, provider, detector_config, config, clock
    ledger = EvidenceLedger()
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
        trace=[],
        degraded_reason="stub",
    )
