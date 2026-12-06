"""Verdad etiquetada y hechos calculados a partir de los datos publicados."""

import re
from datetime import date, timedelta
from typing import Self

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from campaignpilot.contracts import Lever, RootCause
from campaignpilot.generator.anomalies import AnomalySpec, inject
from campaignpilot.generator.world import World

METRIC_UNITS: dict[str, str] = {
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
    """Hecho esperado con métrica, entidad, periodo, valor y unidad coherentes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    metric: str = Field(min_length=1)
    entity: str = Field(min_length=1)
    period: str = Field(min_length=1)
    value: float = Field(allow_inf_nan=False)
    unit: str = Field(min_length=1)

    @model_validator(mode="after")
    def _unit_matches_metric(self) -> Self:
        """Exige la unidad fijada para la métrica."""
        expected_unit = METRIC_UNITS.get(self.metric)
        if expected_unit is None:
            raise ValueError(f"Métrica desconocida: {self.metric}")
        if self.unit != expected_unit:
            raise ValueError(f"La unidad de {self.metric} debe ser {expected_unit}, no {self.unit}")
        return self


class FactQuery(BaseModel):
    """Consulta un hecho sin anticipar su valor."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    metric: str = Field(min_length=1)
    entity: str = Field(min_length=1)
    period: str = Field(min_length=1)

    @model_validator(mode="after")
    def _query_is_supported(self) -> Self:
        """Rechaza métricas y periodos ajenos al contrato de hechos."""
        if self.metric not in METRIC_UNITS:
            raise ValueError(f"Métrica desconocida: {self.metric}")
        _period_bounds(self.period)
        return self


FACT_METRICS: dict[RootCause, tuple[str, ...]] = {
    RootCause.cpc_increase: ("cpc", "cvr"),
    RootCause.cvr_drop: ("cvr", "ctr"),
    RootCause.tracking_loss: ("conversions", "shop_orders"),
    RootCause.budget_cap: ("spend", "budget_exhausted_hour"),
    RootCause.creative_fatigue: ("ctr",),
}

DEFAULT_LEVERS: dict[RootCause, frozenset[Lever]] = {
    RootCause.cpc_increase: frozenset({Lever.adjust_bid, Lever.shift_budget}),
    RootCause.cvr_drop: frozenset({Lever.review_landing}),
    RootCause.tracking_loss: frozenset({Lever.fix_tracking}),
    RootCause.budget_cap: frozenset({Lever.raise_budget, Lever.shift_budget}),
    RootCause.creative_fatigue: frozenset({Lever.refresh_creative}),
}

_WEEK_PATTERN = re.compile(r"^(\d{4})-W(\d{2})$")
_DAY_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DAILY_COLUMNS = (
    "spend",
    "impressions",
    "clicks",
    "conversions",
    "conversion_value",
)


def _period_bounds(period: str) -> tuple[date, date]:
    """Convierte un día o semana ISO en un intervalo semiabierto de fechas."""
    week_match = _WEEK_PATTERN.fullmatch(period)
    if week_match:
        year, week = (int(value) for value in week_match.groups())
        try:
            start = date.fromisocalendar(year, week, 1)
        except ValueError as error:
            raise ValueError(f"Periodo ISO inválido: {period}") from error
        return start, start + timedelta(days=7)
    if _DAY_PATTERN.fullmatch(period):
        try:
            start = date.fromisoformat(period)
        except ValueError as error:
            raise ValueError(f"Periodo diario inválido: {period}") from error
        return start, start + timedelta(days=1)
    raise ValueError(f"El periodo debe ser una fecha ISO o una semana ISO: {period}")


def _campaign_ids(world: World, entity: str) -> list[str]:
    """Resuelve una entidad plana a la campaña indicada o a las campañas de un canal."""
    campaign_ids = world.campaigns["campaign_id"].tolist()
    if entity in campaign_ids:
        return [entity]
    channel_ids = world.campaigns.loc[world.campaigns["channel"] == entity, "campaign_id"]
    if not channel_ids.empty:
        return channel_ids.tolist()
    raise ValueError(f"Entidad desconocida: {entity}")


def _ratio(numerator: float, denominator: float, metric: str) -> float:
    """Calcula una razón de sumas y rechaza denominadores sin actividad."""
    if denominator == 0:
        raise ValueError(f"No se puede calcular {metric}: el denominador es cero")
    return numerator / denominator


def _first_zero_hour_median(world: World, campaign_id: str, start: date, end: date) -> float:
    """Devuelve la mediana de la primera hora sin gasto de cada día del intervalo."""
    hourly = world.ad_metrics_hourly
    timestamps = hourly["ts"]
    selected = hourly.loc[
        (hourly["campaign_id"] == campaign_id)
        & (timestamps.dt.date >= start)
        & (timestamps.dt.date < end),
        ["ts", "spend"],
    ]
    if selected.empty:
        raise ValueError(f"No hay datos horarios para {campaign_id} entre {start} y {end}")
    hourly_spend = selected.groupby("ts", sort=True)["spend"].sum()
    hourly_frame = hourly_spend.rename("spend").reset_index()
    hourly_frame["day"] = hourly_frame["ts"].dt.date
    hourly_frame["hour"] = hourly_frame["ts"].dt.hour
    exhausted_hours: list[int] = []
    for _, day_rows in hourly_frame.groupby("day", sort=True):
        day_rows = day_rows.sort_values("hour")
        positive_hours = day_rows.loc[day_rows["spend"] > 0, "hour"].to_numpy()
        if len(positive_hours) == 0:
            exhausted_hours.append(0)
        elif positive_hours[-1] < 23:
            exhausted_hours.append(int(positive_hours[-1]) + 1)
    if not exhausted_hours:
        raise ValueError(f"No se detectó una hora agotada para {campaign_id}")
    return float(np.median(exhausted_hours))


def compute_fact(world: World, query: FactQuery) -> ExpectedFact:
    """Calcula un hecho mediante razones de sumas sobre las columnas publicadas."""
    start, end = _period_bounds(query.period)
    if query.metric == "budget_exhausted_hour":
        if query.entity not in world.campaigns["campaign_id"].tolist():
            raise ValueError("`budget_exhausted_hour` necesita una entidad de campaña")
        value = _first_zero_hour_median(world, query.entity, start, end)
        return ExpectedFact(
            metric=query.metric,
            entity=query.entity,
            period=query.period,
            value=value,
            unit=METRIC_UNITS[query.metric],
        )

    if query.metric in {"shop_orders", "revenue"}:
        if query.entity not in world.campaigns["channel"].unique():
            raise ValueError(f"{query.metric} requiere una entidad de canal")
        shop = world.shop_orders_daily
        mask = (shop["channel"] == query.entity) & (shop["date"] >= start) & (shop["date"] < end)
        column = "orders" if query.metric == "shop_orders" else "revenue"
        value = float(shop.loc[mask, column].sum())
    else:
        ids = _campaign_ids(world, query.entity)
        daily = world.ad_metrics_daily
        mask = daily["campaign_id"].isin(ids) & (daily["date"] >= start) & (daily["date"] < end)
        totals = daily.loc[mask, list(_DAILY_COLUMNS)].sum()
        spend = float(totals["spend"])
        impressions = float(totals["impressions"])
        clicks = float(totals["clicks"])
        conversions = float(totals["conversions"])
        conversion_value = float(totals["conversion_value"])
        direct_values = {
            "spend": spend,
            "impressions": impressions,
            "clicks": clicks,
            "conversions": conversions,
            "conversion_value": conversion_value,
        }
        if query.metric in direct_values:
            value = float(direct_values[query.metric])
        elif query.metric == "ctr":
            value = _ratio(clicks, impressions, query.metric)
        elif query.metric == "cpc":
            value = _ratio(spend, clicks, query.metric)
        elif query.metric == "cvr":
            value = _ratio(conversions, clicks, query.metric)
        elif query.metric == "cpa":
            value = _ratio(spend, conversions, query.metric)
        else:
            value = _ratio(conversion_value, spend, query.metric)

    return ExpectedFact(
        metric=query.metric,
        entity=query.entity,
        period=query.period,
        value=value,
        unit=METRIC_UNITS[query.metric],
    )


def _campaign_channel(world: World, campaign_id: str) -> str:
    """Devuelve el canal de una campaña existente."""
    matches = world.campaigns.loc[world.campaigns["campaign_id"] == campaign_id, "channel"]
    if matches.empty:
        raise ValueError(f"Campaña desconocida: {campaign_id}")
    return str(matches.iloc[0])


def _affected_campaign_ids(world: World, spec: AnomalySpec) -> list[str]:
    """Resuelve el alcance de una anomalía a las campañas cuyas métricas afecta."""
    if spec.root_cause != RootCause.tracking_loss:
        if spec.campaign_id not in world.campaigns["campaign_id"].tolist():
            raise ValueError(f"Campaña desconocida: {spec.campaign_id}")
        return [spec.campaign_id]
    channel = _campaign_channel(world, spec.campaign_id)
    return world.campaigns.loc[world.campaigns["channel"] == channel, "campaign_id"].tolist()


def compute_expected_facts(world: World, specs: list[AnomalySpec]) -> list[ExpectedFact]:
    """Calcula los hechos W48 y W47 de cada causa a partir del mundo materializado."""
    facts: list[ExpectedFact] = []
    for spec in specs:
        channel = _campaign_channel(world, spec.campaign_id)
        for metric in FACT_METRICS[spec.root_cause]:
            entity = channel if spec.root_cause == RootCause.tracking_loss else spec.campaign_id
            periods = (
                ("2026-W48",)
                if metric == "budget_exhausted_hour"
                else (
                    "2026-W48",
                    "2026-W47",
                )
            )
            for period in periods:
                if metric == "budget_exhausted_hour":
                    value = _first_zero_hour_median(
                        world,
                        spec.campaign_id,
                        spec.start_day,
                        spec.start_day + timedelta(days=spec.duration_days),
                    )
                    fact = ExpectedFact(
                        metric=metric,
                        entity=entity,
                        period=period,
                        value=value,
                        unit=METRIC_UNITS[metric],
                    )
                else:
                    fact = compute_fact(
                        world,
                        FactQuery(metric=metric, entity=entity, period=period),
                    )
                facts.append(fact)
    return facts


def rank_by_impact(base: World, specs: list[AnomalySpec]) -> list[RootCause]:
    """Ordena las causas por el cambio absoluto de margen reportado en W48."""
    impacts: list[tuple[float, str, RootCause]] = []
    start, end = _period_bounds("2026-W48")
    for spec in specs:
        affected = _affected_campaign_ids(base, spec)
        changed = inject(base, [spec])
        base_rows = base.ad_metrics_daily.loc[
            base.ad_metrics_daily["campaign_id"].isin(affected)
            & (base.ad_metrics_daily["date"] >= start)
            & (base.ad_metrics_daily["date"] < end)
        ]
        changed_rows = changed.ad_metrics_daily.loc[
            changed.ad_metrics_daily["campaign_id"].isin(affected)
            & (changed.ad_metrics_daily["date"] >= start)
            & (changed.ad_metrics_daily["date"] < end)
        ]
        base_margin = float((base_rows["conversion_value"] - base_rows["spend"]).sum())
        changed_margin = float((changed_rows["conversion_value"] - changed_rows["spend"]).sum())
        impacts.append((abs(changed_margin - base_margin), spec.root_cause.value, spec.root_cause))
    impacts.sort(key=lambda item: (-item[0], item[1]))
    return [root_cause for _, _, root_cause in impacts]
