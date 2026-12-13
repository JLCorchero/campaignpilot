"""Fixtures offline para comprobar el agente B con escenarios reproducibles."""

from collections.abc import Callable
from pathlib import Path

import pytest

from campaignpilot.contracts import AgentAnswer, AnswerStatus
from campaignpilot.llm.providers import ChatResponse, ToolCall
from campaignpilot.scenarios import load_scenarios, materialize
from campaignpilot.store import load_world

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"


@pytest.fixture
def world_factory() -> Callable:
    """Materializa una conexión DuckDB aislada para el escenario pedido."""

    def make_world(scenario_id: str):
        spec = next(item for item in load_scenarios(SCENARIOS) if item.scenario_id == scenario_id)
        world, _ = materialize(spec)
        conn = load_world(world)
        channels = dict(conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall())
        return conn, channels

    return make_world


@pytest.fixture
def chat_response() -> Callable:
    """Crea una respuesta del proveedor determinista sin contactar con un LLM."""

    def make_response(*, content: str | None = None, tool_calls: list[ToolCall] | None = None):
        return ChatResponse(
            content=content,
            tool_calls=tool_calls or [],
            provider="scripted",
            model="scripted-model",
        )

    return make_response


@pytest.fixture
def tool_call() -> Callable:
    """Crea una llamada de herramienta compatible con el doble guionado."""

    def make_call(name: str, arguments: dict, call_id: str = "call-1") -> ToolCall:
        return ToolCall(id=call_id, name=name, arguments=arguments)

    return make_call


@pytest.fixture
def empty_answer() -> Callable:
    """Crea estados sin claims para probar las abstenciones del contrato."""

    def make_answer(status: AnswerStatus) -> AgentAnswer:
        return AgentAnswer(status=status, root_causes=[], claims=[], actions=[])

    return make_answer
