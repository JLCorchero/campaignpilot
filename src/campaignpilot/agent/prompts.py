"""Prompts y formato de datos del bucle del agente (stub T4.2, Entrega 1)."""

from campaignpilot.llm.providers import ToolSchema

SYSTEM_PROMPT = ""
SYNTHESIS_PROMPT = ""
DATA_OPEN = "<<<DATOS"
DATA_CLOSE = "DATOS>>>"


def wrap_tool_output(payload: dict) -> str:
    """Envuelve el resultado de una herramienta como bloque de datos."""
    return ""


def tool_schemas() -> list[ToolSchema]:
    """Construye los esquemas públicos de las herramientas disponibles."""
    return []
