"""Contratos públicos de CampaignPilot.

Son los modelos Pydantic v2 que comparten el agente, las herramientas, el verificador y la
API. Todos son inmutables, no admiten campos extra (así el LLM no puede colar texto libre)
y recortan espacios antes de validar. Ningún `str` admite cadenas vacías.

Las reglas de `AgentAnswer` no comprueban marcadores ni cifras: eso lo hace el verificador
de la Fase 3.
"""

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_CONFIG = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

EvidenceId = Annotated[str, Field(pattern=r"^ev_\d+$")]
"""Identificador de evidencia con la forma `ev_<dígitos>`."""


class Channel(StrEnum):
    """Canales de adquisición de pago."""

    google_search = "google_search"
    meta = "meta"
    tiktok = "tiktok"
    email = "email"


class RootCause(StrEnum):
    """Causas raíz de una anomalía. La semana sana no es una causa."""

    cpc_increase = "cpc_increase"
    cvr_drop = "cvr_drop"
    tracking_loss = "tracking_loss"
    budget_cap = "budget_cap"
    creative_fatigue = "creative_fatigue"


class Lever(StrEnum):
    """Palancas que el agente puede recomendar. «No hacer nada» es `actions=[]`."""

    raise_budget = "raise_budget"
    shift_budget = "shift_budget"
    adjust_bid = "adjust_bid"
    fix_tracking = "fix_tracking"
    refresh_creative = "refresh_creative"
    review_landing = "review_landing"


class AnswerStatus(StrEnum):
    """Estado de la respuesta: contestada o abstención por un motivo concreto."""

    answered = "answered"
    no_anomaly = "no_anomaly"
    insufficient_data = "insufficient_data"
    out_of_scope = "out_of_scope"


_ABSTENCIONES = frozenset(
    {AnswerStatus.no_anomaly, AnswerStatus.insufficient_data, AnswerStatus.out_of_scope}
)


def _sin_duplicados(valores: list, campo: str) -> list:
    """Comprueba que una lista no repite valores y la devuelve tal cual.

    Lanza `ValueError` con el nombre del campo para que el error quede asociado a él.
    """
    if len(set(valores)) != len(valores):
        raise ValueError(f"`{campo}` no admite valores repetidos")
    return valores


class Evidence(BaseModel):
    """Entrada del libro de evidencias: una cifra con su métrica, entidad y periodo."""

    model_config = _CONFIG

    evidence_id: EvidenceId
    metric: Annotated[str, Field(min_length=1)]
    entity: Annotated[str, Field(min_length=1)]
    period: Annotated[str, Field(min_length=1)]
    value: Annotated[float, Field(allow_inf_nan=False)]
    unit: Annotated[str, Field(min_length=1)]


class EvidenceRef(BaseModel):
    """Referencia a una evidencia desde un claim."""

    model_config = _CONFIG

    evidence_id: EvidenceId
    metric: Annotated[str, Field(min_length=1)]
    entity: Annotated[str, Field(min_length=1)]
    period: Annotated[str, Field(min_length=1)]


class Claim(BaseModel):
    """Afirmación con plantilla de texto. Puede no tener referencias (abstención explicada)."""

    model_config = _CONFIG

    text_template: Annotated[str, Field(min_length=1)]
    refs: list[EvidenceRef]


class Action(BaseModel):
    """Acción recomendada. Siempre requiere revisión humana y lleva evidencia."""

    model_config = _CONFIG

    lever: Lever
    target_entity: Annotated[str, Field(min_length=1)]
    evidence_ids: Annotated[list[EvidenceId], Field(min_length=1)]
    requires_human: Literal[True]

    @field_validator("evidence_ids")
    @classmethod
    def _evidencias_sin_duplicados(cls, valores: list[str]) -> list[str]:
        """Rechaza identificadores de evidencia repetidos."""
        return _sin_duplicados(valores, "evidence_ids")


class AgentAnswer(BaseModel):
    """Respuesta final del agente, con reglas de coherencia entre estado y contenido."""

    model_config = _CONFIG

    status: AnswerStatus
    root_causes: Annotated[list[RootCause], Field(max_length=2)]
    claims: list[Claim]
    actions: list[Action]

    @field_validator("root_causes")
    @classmethod
    def _causas_sin_duplicados(cls, valores: list[RootCause]) -> list[RootCause]:
        """Rechaza causas raíz repetidas."""
        return _sin_duplicados(valores, "root_causes")

    @model_validator(mode="after")
    def _coherencia_estado(self) -> Self:
        """Exige claims si contesta y prohíbe causas y acciones si se abstiene."""
        if self.status == AnswerStatus.answered:
            if not self.claims:
                raise ValueError("una respuesta `answered` necesita al menos un claim")
        elif self.status in _ABSTENCIONES:
            if self.root_causes:
                raise ValueError("una abstención no puede incluir causas raíz")
            if self.actions:
                raise ValueError("una abstención no puede incluir acciones")
        return self
