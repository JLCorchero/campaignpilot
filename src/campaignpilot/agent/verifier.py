"""Stub mínimo del verificador para la Entrega 1 (T3.5)."""

from collections.abc import Mapping
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.contracts import AgentAnswer, Lever, RootCause


class VerificationErrorCode(StrEnum):
    """Códigos de error previstos para la verificación de respuestas."""

    unknown_evidence = "unknown_evidence"
    ref_mismatch_metric = "ref_mismatch_metric"
    ref_mismatch_entity = "ref_mismatch_entity"
    ref_mismatch_period = "ref_mismatch_period"
    marker_without_ref = "marker_without_ref"
    ref_without_marker = "ref_without_marker"
    claim_without_refs = "claim_without_refs"
    literal_digit = "literal_digit"
    number_word = "number_word"
    action_unknown_evidence = "action_unknown_evidence"
    action_unknown_entity = "action_unknown_entity"
    action_entity_mismatch = "action_entity_mismatch"
    lever_incoherent = "lever_incoherent"


class VerificationIssue(BaseModel):
    """Incidencia de verificación asociada a un claim o una acción."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: VerificationErrorCode
    claim_index: int | None = None
    action_index: int | None = None
    detail_es: str


class VerificationReport(BaseModel):
    """Resultado de verificar una respuesta."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ok: bool
    issues: list[VerificationIssue]


LEVER_TABLE: dict[RootCause, frozenset[Lever]] = {
    RootCause.cpc_increase: frozenset({Lever.adjust_bid, Lever.shift_budget}),
    RootCause.cvr_drop: frozenset({Lever.review_landing}),
    RootCause.tracking_loss: frozenset({Lever.fix_tracking}),
    RootCause.budget_cap: frozenset({Lever.raise_budget, Lever.shift_budget}),
    RootCause.creative_fatigue: frozenset({Lever.refresh_creative}),
}


def verify(
    answer: AgentAnswer,
    ledger: EvidenceLedger,
    campaign_channels: Mapping[str, str],
) -> VerificationReport:
    """Stub: aceptación temporal para que la Entrega 1 compruebe el rechazo."""
    return VerificationReport(ok=True, issues=[])


def prune_unverified(answer: AgentAnswer, report: VerificationReport) -> AgentAnswer:
    """Stub: devuelve sin cambios la respuesta recibida."""
    return answer
