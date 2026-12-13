"""Redactor LLM acotado del sistema C: solo redacta claims sobre el libro."""

from pydantic import BaseModel, ConfigDict, Field

from campaignpilot.contracts import Claim


class RedactionDraft(BaseModel):
    """Borrador de redacción permitido para el LLM del sistema C."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claims: list[Claim] = Field(min_length=1)
