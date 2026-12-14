"""Fixtures offline para probar el sistema C con escenarios reproducibles."""

from collections.abc import Callable
from pathlib import Path

import pytest

from campaignpilot.detector import DetectorConfig, load_detector_config
from campaignpilot.llm.providers import ChatResponse
from campaignpilot.scenarios import load_scenarios, materialize
from campaignpilot.store import load_world

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"


@pytest.fixture
def world_factory() -> Callable:
    """Materializa una conexión DuckDB aislada para el escenario pedido y la cierra al acabar."""
    connections = []

    def make_world(scenario_id: str):
        spec = next(item for item in load_scenarios(SCENARIOS) if item.scenario_id == scenario_id)
        world, _ = materialize(spec)
        conn = load_world(world)
        connections.append(conn)
        channels = dict(conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall())
        return conn, channels

    yield make_world
    for conn in connections:
        conn.close()


@pytest.fixture
def detector_config() -> DetectorConfig:
    """Configuración calibrada del detector para el pipeline C."""
    return load_detector_config()


@pytest.fixture
def chat_response() -> Callable:
    """Crea una respuesta del proveedor determinista sin contactar con un LLM."""

    def make_response(*, content: str | None = None) -> ChatResponse:
        return ChatResponse(
            content=content,
            tool_calls=[],
            provider="scripted",
            model="scripted-model",
        )

    return make_response
