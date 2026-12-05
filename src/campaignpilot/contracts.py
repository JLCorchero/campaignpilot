"""Contratos públicos de CampaignPilot (T0.2, stub de la Etapa 1 en rojo).

Este fichero es solo un esqueleto para que los nombres sean importables y los tests de
`tests/test_contracts.py` fallen por aserción. Faltan a propósito valores de los enums,
validadores, restricciones (`min_length`, `pattern`, `extra="forbid"`, `allow_inf_nan=False`)
y las reglas de `AgentAnswer`. La implementación completa llega en la Etapa 2 (verde).
"""

from enum import StrEnum

from pydantic import BaseModel

# Sin el patrón `^ev_\d+$` (pendiente de la Etapa 2).
EvidenceId = str


class Channel(StrEnum):
    """Canales de adquisición de pago (stub: falta `email`)."""

    google_search = "google_search"
    meta = "meta"
    tiktok = "tiktok"


class RootCause(StrEnum):
    """Causas raíz de una anomalía (stub: falta `creative_fatigue`)."""

    cpc_increase = "cpc_increase"
    cvr_drop = "cvr_drop"
    tracking_loss = "tracking_loss"
    budget_cap = "budget_cap"


class Lever(StrEnum):
    """Palancas de acción recomendables (stub: falta `review_landing`)."""

    raise_budget = "raise_budget"
    shift_budget = "shift_budget"
    adjust_bid = "adjust_bid"
    fix_tracking = "fix_tracking"
    refresh_creative = "refresh_creative"


class AnswerStatus(StrEnum):
    """Estado de la respuesta del agente (completo; el stub no valida nada más)."""

    answered = "answered"
    no_anomaly = "no_anomaly"
    insufficient_data = "insufficient_data"
    out_of_scope = "out_of_scope"


class Evidence(BaseModel):
    """Entrada del libro de evidencias (stub sin restricciones)."""

    evidence_id: EvidenceId
    metric: str
    entity: str
    period: str
    value: float
    unit: str


class EvidenceRef(BaseModel):
    """Referencia a una evidencia desde un claim (stub sin restricciones)."""

    evidence_id: EvidenceId
    metric: str
    entity: str
    period: str


class Claim(BaseModel):
    """Afirmación con plantilla y referencias (stub sin restricciones)."""

    text_template: str
    refs: list[EvidenceRef]


class Action(BaseModel):
    """Acción recomendada (stub: `requires_human` con valor por defecto y sin validar)."""

    lever: Lever
    target_entity: str
    evidence_ids: list[EvidenceId]
    requires_human: bool = True


class AgentAnswer(BaseModel):
    """Respuesta final del agente (stub sin reglas de modelo)."""

    status: AnswerStatus
    root_causes: list[RootCause]
    claims: list[Claim]
    actions: list[Action]
