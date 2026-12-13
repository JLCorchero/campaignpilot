"""Plan determinista de evidencias del sistema C sobre las herramientas de A."""

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.tools import (
    BudgetPacingArgs,
    CheckTrackingArgs,
    ComparePeriodsArgs,
    ToolError,
    budget_pacing,
    check_tracking,
    compare_periods,
)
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


def _extract_evidence_ids(value: Any) -> list[str]:
    """Recorre un resultado Pydantic en orden de aparición y extrae `evidence_id` sin duplicar."""
    seen: set[str] = set()
    ordered: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, BaseModel):
            for field_name in type(node).model_fields:
                field_value = getattr(node, field_name)
                if field_name == "evidence_id" and isinstance(field_value, str):
                    if field_value not in seen:
                        seen.add(field_value)
                        ordered.append(field_value)
                else:
                    walk(field_value)
        elif isinstance(node, dict):
            for key, item in node.items():
                if key == "evidence_id" and isinstance(item, str):
                    if item not in seen:
                        seen.add(item)
                        ordered.append(item)
                else:
                    walk(item)
        elif isinstance(node, (list, tuple)):
            for item in node:
                walk(item)

    walk(value)
    return ordered


def _execute_call(
    conn: object,
    ledger: EvidenceLedger,
    cause: RootCause | None,
    target: str,
    tool_name: str,
    fn: Callable[[Any, EvidenceLedger, Any], BaseModel],
    args_model: BaseModel,
) -> PlannedCall:
    """Ejecuta una herramienta de A y captura `ToolError` sin detener el plan."""
    serialized_args = args_model.model_dump(mode="json")
    try:
        result = fn(conn, ledger, args_model)
    except ToolError as error:
        return PlannedCall(
            cause=cause,
            target=target,
            tool=tool_name,
            args=serialized_args,
            evidence_ids=[],
            error=str(error),
        )
    return PlannedCall(
        cause=cause,
        target=target,
        tool=tool_name,
        args=serialized_args,
        evidence_ids=_extract_evidence_ids(result),
        error=None,
    )


def _campaign_channels_map(conn: Any) -> dict[str, str]:
    """Lee el mapa `campaign_id -> channel` desde la tabla pública `campaigns`."""
    rows = conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall()
    return {str(campaign_id): str(channel) for campaign_id, channel in rows}


def collect_evidence(
    conn: object,
    ledger: EvidenceLedger,
    entities_by_cause: Mapping[RootCause, list[str]],
    root_causes: Sequence[RootCause],
    current: str,
    reference: str,
) -> list[PlannedCall]:
    """Ejecuta el plan determinista de llamadas y registra sus evidencias en el libro."""
    if not root_causes:
        return [
            _execute_call(
                conn,
                ledger,
                None,
                "all",
                "compare_periods",
                compare_periods,
                ComparePeriodsArgs(
                    entity="all",
                    current=current,
                    reference=reference,
                    metrics=["spend", "conversions", "cpa", "roas"],
                ),
            )
        ]

    channels_by_campaign: dict[str, str] | None = None
    calls: list[PlannedCall] = []

    for cause in root_causes:
        campaigns = sorted(set(entities_by_cause.get(cause, ())))
        if cause == RootCause.tracking_loss:
            if channels_by_campaign is None:
                channels_by_campaign = _campaign_channels_map(conn)
            channels = sorted(
                {channels_by_campaign[cid] for cid in campaigns if cid in channels_by_campaign}
            )
            for channel in channels:
                calls.append(
                    _execute_call(
                        conn,
                        ledger,
                        cause,
                        channel,
                        "check_tracking",
                        check_tracking,
                        CheckTrackingArgs(
                            channel=channel,
                            current=current,
                            reference=reference,
                        ),
                    )
                )
        elif cause == RootCause.budget_cap:
            for campaign in campaigns:
                calls.append(
                    _execute_call(
                        conn,
                        ledger,
                        cause,
                        campaign,
                        "budget_pacing",
                        budget_pacing,
                        BudgetPacingArgs(campaign_id=campaign, period=current),
                    )
                )
        elif cause == RootCause.cpc_increase:
            for campaign in campaigns:
                calls.append(
                    _execute_call(
                        conn,
                        ledger,
                        cause,
                        campaign,
                        "compare_periods",
                        compare_periods,
                        ComparePeriodsArgs(
                            entity=campaign,
                            current=current,
                            reference=reference,
                            metrics=["cpc", "ctr", "cvr"],
                        ),
                    )
                )
        elif cause == RootCause.cvr_drop:
            for campaign in campaigns:
                calls.append(
                    _execute_call(
                        conn,
                        ledger,
                        cause,
                        campaign,
                        "compare_periods",
                        compare_periods,
                        ComparePeriodsArgs(
                            entity=campaign,
                            current=current,
                            reference=reference,
                            metrics=["cvr", "ctr"],
                        ),
                    )
                )
        elif cause == RootCause.creative_fatigue:
            for campaign in campaigns:
                calls.append(
                    _execute_call(
                        conn,
                        ledger,
                        cause,
                        campaign,
                        "compare_periods",
                        compare_periods,
                        ComparePeriodsArgs(
                            entity=campaign,
                            current=current,
                            reference=reference,
                            metrics=["ctr"],
                        ),
                    )
                )

    return calls
