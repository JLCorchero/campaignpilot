"""Bucle del agente A (stub T4.2, Entrega 1)."""

import time
from typing import Literal

from pydantic import BaseModel, ConfigDict

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.render import RenderedAnswer
from campaignpilot.contracts import AgentAnswer, AnswerStatus
from campaignpilot.llm.providers import Provider


class AgentConfig(BaseModel):
    """Presupuestos del bucle del agente."""

    model_config = ConfigDict(frozen=True)

    max_steps: int = 6
    max_tool_calls: int = 12
    max_tokens: int = 4096
    time_budget_s: float = 60.0


class TraceStep(BaseModel):
    """Paso saneado del recorrido de una pregunta."""

    step: int
    kind: Literal["tool", "synthesis", "degrade", "fallback"]
    tool: str | None = None
    args: dict | None = None
    latency_ms: float | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    verdict: str | None = None
    model: str | None = None
    provider: str | None = None
    error_type: str | None = None
    http_status: int | None = None


class AgentRun(BaseModel):
    """Resultado completo de una ejecución del agente."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    answer: AgentAnswer
    rendered: RenderedAnswer
    ledger: EvidenceLedger
    trace: list[TraceStep]
    degraded_reason: str | None = None

    def trace_jsonl(self) -> str:
        """Serializa la traza con una línea JSON por paso."""
        return ""


def run_agent(
    question: str,
    conn: object,
    campaign_channels: dict[str, str],
    provider: Provider,
    config: AgentConfig = AgentConfig(),  # noqa: B008
    clock=time.monotonic,
) -> AgentRun:
    """Ejecuta el protocolo de herramientas y síntesis (pendiente en Entrega 1)."""
    del question, conn, campaign_channels, provider, config, clock
    answer = AgentAnswer(
        status=AnswerStatus.insufficient_data,
        root_causes=[],
        claims=[],
        actions=[],
    )
    return AgentRun(
        answer=answer,
        rendered=RenderedAnswer(text_lines=(), actions=()),
        ledger=EvidenceLedger(),
        trace=[],
        degraded_reason="stub_entrega_1",
    )
