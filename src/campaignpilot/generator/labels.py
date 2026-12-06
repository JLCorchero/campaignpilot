"""Stubs de verdad etiquetada para la etapa roja de T1.4."""

from pydantic import BaseModel, ConfigDict

from campaignpilot.contracts import Lever, RootCause
from campaignpilot.generator.anomalies import AnomalySpec
from campaignpilot.generator.world import World

METRIC_UNITS = {
    "ctr": "ratio",
    "cpc": "EUR",
    "cvr": "ratio",
    "cpa": "EUR",
    "roas": "ratio",
    "spend": "EUR",
    "impressions": "count",
    "clicks": "count",
    "conversions": "count",
    "conversion_value": "EUR",
    "revenue": "EUR",
    "shop_orders": "count",
    "budget_exhausted_hour": "hour",
}


class ExpectedFact(BaseModel):
    """Forma mínima de un hecho esperado."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    metric: str
    entity: str
    period: str
    value: float
    unit: str


class FactQuery(BaseModel):
    """Forma mínima de una consulta de hecho."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    metric: str
    entity: str
    period: str


FACT_METRICS = {
    RootCause.cpc_increase: ("cpc", "cvr"),
    RootCause.cvr_drop: ("cvr", "ctr"),
    RootCause.tracking_loss: ("conversions", "shop_orders"),
    RootCause.budget_cap: ("spend", "budget_exhausted_hour"),
    RootCause.creative_fatigue: ("ctr",),
}
DEFAULT_LEVERS = {
    RootCause.cpc_increase: frozenset({Lever.adjust_bid, Lever.shift_budget}),
    RootCause.cvr_drop: frozenset({Lever.review_landing}),
    RootCause.tracking_loss: frozenset({Lever.fix_tracking}),
    RootCause.budget_cap: frozenset({Lever.raise_budget, Lever.shift_budget}),
    RootCause.creative_fatigue: frozenset({Lever.refresh_creative}),
}


def compute_fact(world: World, query: FactQuery) -> ExpectedFact:
    """Devuelve un hecho marcador mientras se implementa el cálculo."""
    del world
    return ExpectedFact(
        metric=query.metric,
        entity=query.entity,
        period=query.period,
        value=0.0,
        unit=METRIC_UNITS[query.metric],
    )


def compute_expected_facts(world: World, specs: list[AnomalySpec]) -> list[ExpectedFact]:
    """Devuelve hechos marcadores con la forma contractual."""
    del world
    facts = []
    for spec in specs:
        for metric in FACT_METRICS[spec.root_cause]:
            is_channel_metric = (
                spec.root_cause == RootCause.tracking_loss and metric == "shop_orders"
            )
            entity = "meta" if is_channel_metric else spec.campaign_id
            for period in ("2026-W48", "2026-W47"):
                facts.append(
                    ExpectedFact(
                        metric=metric,
                        entity=entity,
                        period=period,
                        value=0.05 if metric in {"cvr", "ctr", "roas"} else 0.0,
                        unit=METRIC_UNITS[metric],
                    )
                )
    return facts


def rank_by_impact(base: World, specs: list[AnomalySpec]) -> list[RootCause]:
    """Stub del orden de causas por impacto."""
    del base, specs
    return []
