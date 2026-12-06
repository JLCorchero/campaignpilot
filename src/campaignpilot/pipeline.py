"""Stub de T2.4 para el pipeline C determinista."""

from pydantic import BaseModel, ConfigDict, Field

from campaignpilot.contracts import AnswerStatus, Lever, RootCause
from campaignpilot.detector import Detection, DetectorConfig, detect

PIPELINE_LEVERS: dict[RootCause, tuple[Lever, ...]] = {
    RootCause.tracking_loss: (Lever.fix_tracking,),
    RootCause.budget_cap: (Lever.raise_budget,),
    RootCause.cpc_increase: (Lever.adjust_bid,),
    RootCause.cvr_drop: (Lever.review_landing,),
    RootCause.creative_fatigue: (Lever.refresh_creative,),
}


class Diagnosis(BaseModel):
    """Resultado estructurado del pipeline de diagnóstico."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: AnswerStatus
    root_causes: list[RootCause] = Field(max_length=2)
    levers: list[Lever]
    affected_entities: list[str]
    evidence: dict[str, float]


def diagnose(
    detections: list[Detection],
    config: DetectorConfig,
    conn,
    week: str = "2026-W48",
) -> Diagnosis:
    """Stub rojo: devuelve una abstención sin analizar las detecciones."""
    return Diagnosis(
        status=AnswerStatus.no_anomaly,
        root_causes=[],
        levers=[],
        affected_entities=[],
        evidence={},
    )


def run_pipeline(conn, config: DetectorConfig, week: str = "2026-W48") -> Diagnosis:
    """Encadena detección y diagnóstico (implementación pendiente)."""
    return diagnose(detect(conn, config, week), config, conn, week)
