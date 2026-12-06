"""Renderizador determinista: sustituye los marcadores `{ev_N}` por cifras del libro.

STUB de la Etapa 1 (T3.4, rojo). Las funciones devuelven valores vacíos para que los tests
fallen por aserción. La implementación real llega en la Etapa 2.
"""

from dataclasses import dataclass

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.contracts import AgentAnswer, Claim, Evidence


class RenderError(ValueError):
    """Un marcador no existe en el libro de evidencias."""


@dataclass(frozen=True)
class RenderedAnswer:
    """Respuesta renderizada: líneas de texto y acciones presentadas."""

    text_lines: tuple[str, ...]
    actions: tuple[str, ...]


def format_value(evidence: Evidence) -> str:
    """Formatea una evidencia según la tabla de formato es-ES (stub)."""
    return ""


def render_claim(claim: Claim, ledger: EvidenceLedger) -> str:
    """Sustituye los marcadores de un claim por cifras del libro (stub)."""
    return ""


def render_answer(answer: AgentAnswer, ledger: EvidenceLedger) -> RenderedAnswer:
    """Renderiza una respuesta completa (stub)."""
    return RenderedAnswer(text_lines=(), actions=())
