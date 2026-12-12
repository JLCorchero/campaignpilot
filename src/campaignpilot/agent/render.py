"""Renderizador determinista: sustituye los marcadores `{ev_N}` por cifras del libro.

Formato es-ES: separador de miles con punto, decimales con coma, espacio antes de `€` y `%`,
signo menos U+2212 y redondeo medio hacia arriba. Las derivadas `delta_abs` y `contrib_*`
llevan signo explícito (`+`, o U+2212 si son negativas; el cero no lleva signo).
"""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.contracts import AgentAnswer, Claim, Evidence, Lever

_MARKER = re.compile(r"\{(ev_[0-9]+)\}")
_MINUS = "\u2212"
_LEVER_LABELS: dict[Lever, str] = {
    Lever.raise_budget: "Subir presupuesto",
    Lever.shift_budget: "Redistribuir presupuesto",
    Lever.adjust_bid: "Ajustar puja",
    Lever.fix_tracking: "Revisar el tracking",
    Lever.refresh_creative: "Renovar creatividades",
    Lever.review_landing: "Revisar la landing",
}
_PERCENT_BASES = frozenset({"ctr", "cvr"})
_PERCENT_1_BASES = frozenset({"tracking_ratio", "budget_share"})


class RenderError(ValueError):
    """Un marcador no existe en el libro de evidencias."""


@dataclass(frozen=True)
class RenderedAnswer:
    """Respuesta renderizada: líneas de texto y acciones presentadas."""

    text_lines: tuple[str, ...]
    actions: tuple[str, ...]


def _group(value: Decimal, decimals: int) -> str:
    """Formatea con punto de miles y coma decimal, sin signo."""
    text = f"{abs(value):,.{decimals}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _signed(value: Decimal, body: str, suffix: str, explicit: bool) -> str:
    """Añade el signo (U+2212 o `+` si `explicit`) y el sufijo. El cero nunca lleva signo."""
    if value < 0:
        sign = _MINUS
    elif value > 0 and explicit:
        sign = "+"
    else:
        sign = ""
    return f"{sign}{body}{suffix}"


def format_value(evidence: Evidence) -> str:
    """Formatea una evidencia según la tabla de formato es-ES y el tipo de su métrica."""
    base, _, derivation = evidence.metric.partition(".")
    explicit = derivation == "delta_abs" or derivation.startswith("contrib_")
    value = Decimal(repr(evidence.value))

    if derivation == "delta_pct":
        percent = (value * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        return _signed(percent, _group(percent, 1), " %", explicit=True)
    if derivation == "share" or base in _PERCENT_1_BASES:
        percent = (value * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        return _signed(percent, _group(percent, 1), " %", explicit=False)
    if base in _PERCENT_BASES:
        if explicit:
            points = (value * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            return _signed(points, _group(points, 2), " pp", explicit=True)
        percent = (value * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return _signed(percent, _group(percent, 2), " %", explicit=False)
    if evidence.unit == "hour":
        hour = int(value.to_integral_value(rounding=ROUND_HALF_UP))
        return f"{hour:02d}:00"
    if evidence.unit == "EUR":
        amount = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return _signed(amount, _group(amount, 2), " €", explicit=explicit)
    if evidence.unit == "count":
        count = value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return _signed(count, _group(count, 0), "", explicit=explicit)
    ratio = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return _signed(ratio, _group(ratio, 2), "", explicit=explicit)


def render_claim(claim: Claim, ledger: EvidenceLedger) -> str:
    """Sustituye cada marcador `{ev_N}` del claim por la cifra de su evidencia.

    Lanza `RenderError` si un marcador no existe en el libro.
    """

    def _replace(match: re.Match[str]) -> str:
        evidence_id = match.group(1)
        if evidence_id not in ledger:
            raise RenderError(f"Marcador desconocido: {{{evidence_id}}}")
        return format_value(ledger.get(evidence_id))

    return _MARKER.sub(_replace, claim.text_template)


@dataclass(frozen=True)
class Segment:
    """Trozo del texto renderizado; `evidence_id` marca las cifras que vienen del libro."""

    text: str
    evidence_id: str | None


def render_segments(claim: Claim, ledger: EvidenceLedger) -> tuple[Segment, ...]:
    """Divide el claim renderizado en texto y cifras; unidos dan `render_claim`.

    Lanza `RenderError` si un marcador no existe en el libro.
    """
    segments: list[Segment] = []
    cursor = 0
    for match in _MARKER.finditer(claim.text_template):
        evidence_id = match.group(1)
        if evidence_id not in ledger:
            raise RenderError(f"Marcador desconocido: {{{evidence_id}}}")
        if match.start() > cursor:
            segments.append(Segment(claim.text_template[cursor : match.start()], None))
        segments.append(Segment(format_value(ledger.get(evidence_id)), evidence_id))
        cursor = match.end()
    if cursor < len(claim.text_template):
        segments.append(Segment(claim.text_template[cursor:], None))
    return tuple(segments)


def render_answer(answer: AgentAnswer, ledger: EvidenceLedger) -> RenderedAnswer:
    """Renderiza una respuesta: una línea por claim y una por acción pendiente de aprobación."""
    text_lines = tuple(render_claim(claim, ledger) for claim in answer.claims)
    actions = tuple(
        f"{_LEVER_LABELS[action.lever]} en {action.target_entity} (requiere aprobación humana)"
        for action in answer.actions
    )
    return RenderedAnswer(text_lines=text_lines, actions=actions)
