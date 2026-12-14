"""Pipeline C: diagnóstico determinista sobre las tablas públicas de DuckDB."""

from collections import defaultdict
from datetime import date, timedelta
from statistics import median

import duckdb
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
    entities_by_cause: dict[RootCause, list[str]] = Field(default_factory=dict)


def diagnose(
    detections: list[Detection],
    config: DetectorConfig,
    conn: duckdb.DuckDBPyConnection,
    week: str = "2026-W48",
) -> Diagnosis:
    """Aplica las reglas de C y ordena las causas por impacto público observado."""
    if not detections:
        return _no_anomaly()

    channel_rows = conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall()
    channel_campaigns: dict[str, set[str]] = defaultdict(set)
    for campaign_id, channel in channel_rows:
        channel_campaigns[channel].add(campaign_id)

    tracking_channels = {
        item.channel for item in detections if item.zscores["tracking_ratio"] < -config.tau
    }

    cause_entities: dict[RootCause, set[str]] = defaultdict(set)
    evidence_by_cause: dict[RootCause, dict[str, float]] = defaultdict(dict)

    # El nivel canal se evalúa primero, sin excluir las reglas por campaña.
    for channel in sorted(tracking_channels):
        cause_entities[RootCause.tracking_loss].update(channel_campaigns[channel])
        detection = next(item for item in detections if item.channel == channel)
        evidence_by_cause[RootCause.tracking_loss][f"{channel}:tracking_ratio"] = detection.zscores[
            "tracking_ratio"
        ]

    # Las reglas por campaña son excluyentes entre sí y respetan el orden del ADR.
    for item in sorted(detections, key=lambda detection: detection.campaign_id):
        campaign_id = item.campaign_id
        channel = item.channel
        z = item.zscores
        cause: RootCause | None = None
        metrics: tuple[str, ...] = ()

        if item.budget_exhausted and channel != "email":
            cause = RootCause.budget_cap
            metrics = ()
        elif z["ctr"] < -config.tau:
            cause = RootCause.creative_fatigue
            metrics = ("ctr",)
        elif (
            channel != "email"
            and z["cpc"] > config.tau
            and abs(z["ctr"]) <= config.tau
            and (channel in tracking_channels or abs(z["cvr"]) <= config.tau)
        ):
            cause = RootCause.cpc_increase
            metrics = ("cpc", "ctr", "cvr")
        elif (
            z["cvr"] < -config.tau
            and abs(z["ctr"]) <= config.tau
            and channel not in tracking_channels
        ):
            cause = RootCause.cvr_drop
            metrics = ("cvr", "ctr")

        if cause is not None:
            cause_entities[cause].add(campaign_id)
            evidence = evidence_by_cause[cause]
            if cause == RootCause.budget_cap:
                # La regla horaria es binaria y no produce un z-score.
                evidence[f"{campaign_id}:budget_exhausted"] = 1.0
            for metric in metrics:
                evidence[f"{campaign_id}:{metric}"] = z[metric]

    if not cause_entities:
        return _no_anomaly()

    impacts = _cause_impacts(conn, cause_entities, week, config.history_weeks)
    ordered_causes = sorted(
        cause_entities,
        key=lambda cause: (-impacts[cause], cause.value),
    )[:2]
    selected_entities = set().union(*(cause_entities[cause] for cause in ordered_causes))
    evidence = {
        key: value for cause in ordered_causes for key, value in evidence_by_cause[cause].items()
    }
    entities_by_cause = {cause: sorted(cause_entities[cause]) for cause in ordered_causes}
    return Diagnosis(
        status=AnswerStatus.answered,
        root_causes=ordered_causes,
        levers=[lever for cause in ordered_causes for lever in PIPELINE_LEVERS[cause]],
        affected_entities=sorted(selected_entities),
        evidence=evidence,
        entities_by_cause=entities_by_cause,
    )


def _no_anomaly() -> Diagnosis:
    """Construye el resultado estable cuando ninguna regla diagnostica una causa."""
    return Diagnosis(
        status=AnswerStatus.no_anomaly,
        root_causes=[],
        levers=[],
        affected_entities=[],
        evidence={},
    )


def _cause_impacts(
    conn: duckdb.DuckDBPyConnection,
    cause_entities: dict[RootCause, set[str]],
    week: str,
    history_weeks: int,
) -> dict[RootCause, float]:
    """Calcula |margen actual - mediana histórica| con datos públicos de DuckDB."""
    year_text, week_text = week.split("-W")
    monday = date.fromisocalendar(int(year_text), int(week_text), 1)
    first_day = monday - timedelta(weeks=history_weeks)
    sunday = monday + timedelta(days=6)
    rows = conn.execute(
        """
        SELECT strftime(date, '%G-W%V') AS iso_week, campaign_id,
               SUM(conversion_value) - SUM(spend) AS margin
        FROM ad_metrics_daily
        WHERE date BETWEEN ? AND ?
        GROUP BY iso_week, campaign_id
        """,
        [first_day, sunday],
    ).fetchall()
    margins: dict[str, dict[str, float]] = defaultdict(dict)
    for iso_week, campaign_id, margin in rows:
        margins[iso_week][campaign_id] = float(margin)

    history_weeks_list = [
        (monday - timedelta(weeks=offset)).strftime("%G-W%V")
        for offset in range(1, history_weeks + 1)
    ]
    current = margins.get(week, {})
    impacts: dict[RootCause, float] = {}
    for cause, entities in cause_entities.items():
        current_margin = sum(current.get(entity, 0.0) for entity in entities)
        historical_margins = [
            sum(margins.get(history_week, {}).get(entity, 0.0) for entity in entities)
            for history_week in history_weeks_list
        ]
        baseline = median(historical_margins) if historical_margins else 0.0
        impacts[cause] = abs(current_margin - baseline)
    return impacts


def run_pipeline(
    conn: duckdb.DuckDBPyConnection, config: DetectorConfig, week: str = "2026-W48"
) -> Diagnosis:
    """Encadena el detector y las reglas de diagnóstico; la pregunta no interviene."""
    return diagnose(detect(conn, config, week), config, conn, week)
