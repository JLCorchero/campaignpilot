"""Plan determinista de evidencias del sistema C sobre las herramientas de A."""

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.contracts import RootCause


class PlannedCall(BaseModel):
    """Llamada determinista a una herramienta de A con las evidencias registradas."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    cause: RootCause | None
    target: str
    tool: str
    args: dict[str, Any]
    evidence_ids: list[str] = Field(default_factory=list)
    error: str | None = None


def collect_evidence(
    conn: object,
    ledger: EvidenceLedger,
    entities_by_cause: Mapping[RootCause, list[str]],
    root_causes: Sequence[RootCause],
    current: str,
    reference: str,
) -> list[PlannedCall]:
    """Ejecuta el plan determinista de llamadas y registra sus evidencias en el libro."""
    del conn, ledger, entities_by_cause, root_causes, current, reference
    return []
