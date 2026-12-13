"""Composición inicial del registro de herramientas y estado aislado de B."""

from typing import Any

from campaignpilot.agent.loop import Toolkit
from campaignpilot.sql_agent.prompts import SYNTHESIS_PROMPT, build_system_prompt
from campaignpilot.sql_agent.tools import SqlSession, build_sql_tool_specs


def build_sql_toolkit(conn_readonly: Any) -> tuple[Toolkit, SqlSession]:
    """Construye el toolkit y el estado que no se comparte entre ejecuciones."""
    session = SqlSession(conn_readonly)
    return (
        Toolkit(
            registry=build_sql_tool_specs(session),
            system_prompt=build_system_prompt(conn_readonly),
            synthesis_prompt=SYNTHESIS_PROMPT,
            ledger=session.ledger,
        ),
        session,
    )
