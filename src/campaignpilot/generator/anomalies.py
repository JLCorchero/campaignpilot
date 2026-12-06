"""Catálogo e inyección de anomalías del generador (T1.2).

Cada anomalía modifica solo los días de su ventana, siempre dentro de los datos horarios
publicados, y recalcula en cascada lo que depende de ella: conversiones de plataforma (con la
latencia del mundo base), valores, presupuesto y pedidos de tienda. Los recuentos se reducen con
reparto determinista por restos mayores, así que inyectar no usa aleatoriedad y no toca el ruido
base.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from campaignpilot.contracts import Channel, RootCause
from campaignpilot.generator.world import END_DATE, HOURLY_START, World

MAX_ANOMALIES = 2
"""Número máximo de anomalías en un mismo mundo."""
RANGES_PATH = Path(__file__).with_name("anomaly_ranges.yaml")
ANALYZED_START = END_DATE - timedelta(days=6)
"""Primer día de la semana analizada (2026-11-23)."""
METRIC_COLUMNS = (
    "spend",
    "impressions",
    "clicks",
    "conversions",
    "conversion_value",
    "true_conversions",
    "true_conversion_value",
)
COUNT_COLUMNS = ("impressions", "clicks", "conversions", "true_conversions")
"""Recuentos: se redondean a enteros tras cualquier escalado."""

COMPATIBLE_CHANNELS: dict[RootCause, frozenset[Channel]] = {
    RootCause.cpc_increase: frozenset({Channel.google_search, Channel.meta, Channel.tiktok}),
    RootCause.cvr_drop: frozenset(Channel),
    RootCause.tracking_loss: frozenset(Channel),
    RootCause.budget_cap: frozenset({Channel.google_search, Channel.meta, Channel.tiktok}),
    RootCause.creative_fatigue: frozenset(Channel),
}
"""Canales en los que puede aparecer cada causa. `email` no tiene subasta."""


@dataclass(frozen=True)
class AnomalySpec:
    """Anomalía concreta: causa, campaña, intensidad y ventana de días."""

    root_cause: RootCause
    campaign_id: str
    magnitude: float
    start_day: date
    duration_days: int
    cap_hour: int | None = None
    """Hora de agotamiento del presupuesto. Solo se usa en `budget_cap`."""


def load_ranges(path: Path | None = None) -> dict[str, Any]:
    """Lee los rangos de magnitud del YAML del paquete, o del `path` indicado."""
    source = RANGES_PATH if path is None else path
    with source.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def sample_anomaly(
    root_cause: RootCause,
    rng: np.random.Generator,
    world: World,
    *,
    campaign_id: str | None = None,
) -> AnomalySpec:
    """Muestrea una anomalía compatible con el canal, dentro de la semana analizada.

    Si se indica `campaign_id`, debe existir y ser compatible con la causa; si no, se elige
    una campaña compatible al azar.
    """
    channels = world.campaigns.set_index("campaign_id")["channel"]
    compatible = {channel.value for channel in COMPATIBLE_CHANNELS[root_cause]}
    if campaign_id is None:
        eligible = [cid for cid in channels.index if channels[cid] in compatible]
        campaign_id = eligible[int(rng.integers(len(eligible)))]
    elif campaign_id not in channels.index:
        raise ValueError(f"Campaña desconocida: {campaign_id}")
    elif channels[campaign_id] not in compatible:
        raise ValueError(f"`{root_cause.value}` no es compatible con el canal de {campaign_id}")

    ranges = load_ranges()
    kind = "subtle" if rng.random() < ranges["subtle_share"] else "normal"
    duration_low, duration_high = ranges["duration_days"]
    duration = int(rng.integers(duration_low, duration_high + 1))
    offset = int(rng.integers(0, 7 - duration + 1))
    start_day = ANALYZED_START + timedelta(days=offset)

    if root_cause == RootCause.budget_cap:
        cap_low, cap_high = ranges["budget_cap"]["cap_hour"][kind]
        return AnomalySpec(
            root_cause=root_cause,
            campaign_id=campaign_id,
            magnitude=0.0,
            start_day=start_day,
            duration_days=duration,
            cap_hour=int(rng.integers(cap_low, cap_high + 1)),
        )
    low, high = ranges[root_cause.value][kind]
    return AnomalySpec(
        root_cause=root_cause,
        campaign_id=campaign_id,
        magnitude=float(rng.uniform(low, high)),
        start_day=start_day,
        duration_days=duration,
    )


def inject(world: World, specs: list[AnomalySpec]) -> World:
    """Devuelve un mundo nuevo con las anomalías aplicadas. No modifica el de entrada.

    Admite como máximo dos anomalías, sin causas repetidas. El resultado es determinista.
    """
    _validate(world, specs)
    campaigns = world.campaigns.copy()
    hourly = world.ad_metrics_hourly.copy()
    touched_days: set[date] = set()
    for spec in specs:
        if spec.root_cause == RootCause.budget_cap:
            _budget_cap(hourly, campaigns, spec)
        else:
            mask = _window_mask(hourly, _scope_ids(campaigns, spec), spec)
            if spec.root_cause == RootCause.cpc_increase:
                _cpc_increase(hourly, mask, spec.magnitude)
            elif spec.root_cause == RootCause.cvr_drop:
                _cvr_drop(hourly, mask, spec.magnitude)
            elif spec.root_cause == RootCause.tracking_loss:
                _tracking_loss(hourly, mask, spec.magnitude)
            else:
                fixed_cost = _channel_of(campaigns, spec.campaign_id) == Channel.email.value
                _creative_fatigue(hourly, mask, spec, fixed_cost=fixed_cost)
        touched_days.update(_window_days(spec))

    daily = _rebuild_daily(world.ad_metrics_daily, hourly, touched_days)
    shop = _rebuild_shop(world, campaigns, daily)
    return World(
        seed=world.seed,
        campaigns=campaigns,
        ad_metrics_hourly=hourly,
        ad_metrics_daily=daily,
        shop_orders_daily=shop,
    )


def _validate(world: World, specs: list[AnomalySpec]) -> None:
    """Comprueba número, causas repetidas, campañas, canales, ventanas y hora de tope."""
    if len(specs) > MAX_ANOMALIES:
        raise ValueError(f"Como máximo {MAX_ANOMALIES} anomalías por mundo")
    causes = [spec.root_cause for spec in specs]
    if len(set(causes)) != len(causes):
        raise ValueError("No se admiten dos anomalías de la misma causa")
    channels = world.campaigns.set_index("campaign_id")["channel"]
    for spec in specs:
        if spec.campaign_id not in channels.index:
            raise ValueError(f"Campaña desconocida: {spec.campaign_id}")
        compatible = {channel.value for channel in COMPATIBLE_CHANNELS[spec.root_cause]}
        if channels[spec.campaign_id] not in compatible:
            raise ValueError(f"`{spec.root_cause.value}` no es compatible con {spec.campaign_id}")
        if spec.duration_days < 1:
            raise ValueError("La duración debe ser de al menos un día")
        days = _window_days(spec)
        if days[0] < HOURLY_START or days[-1] > END_DATE:
            raise ValueError("La ventana debe caer en los datos horarios publicados")
        if spec.root_cause == RootCause.budget_cap and (
            spec.cap_hour is None or not 1 <= spec.cap_hour <= 23
        ):
            raise ValueError("`budget_cap` necesita una hora de tope entre 1 y 23")


def _channel_of(campaigns: pd.DataFrame, campaign_id: str) -> str:
    """Canal de una campaña existente, como texto."""
    return str(campaigns.loc[campaigns["campaign_id"] == campaign_id, "channel"].iloc[0])


def _window_days(spec: AnomalySpec) -> list[date]:
    """Días de la ventana de un spec, en orden."""
    return [spec.start_day + timedelta(days=k) for k in range(spec.duration_days)]


def _window_mask(hourly: pd.DataFrame, campaign_ids: list[str], spec: AnomalySpec) -> np.ndarray:
    """Filas horarias de las campañas dadas que caen dentro de la ventana del spec."""
    dates = hourly["ts"].dt.date
    in_window = (dates >= spec.start_day) & (
        dates < spec.start_day + timedelta(days=spec.duration_days)
    )
    return (hourly["campaign_id"].isin(campaign_ids) & in_window).to_numpy(dtype=bool)


def _scope_ids(campaigns: pd.DataFrame, spec: AnomalySpec) -> list[str]:
    """Campañas afectadas: la del spec, o todas las de su canal si es `tracking_loss`."""
    if spec.root_cause != RootCause.tracking_loss:
        return [spec.campaign_id]
    channel = campaigns.loc[campaigns["campaign_id"] == spec.campaign_id, "channel"].iloc[0]
    return campaigns.loc[campaigns["channel"] == channel, "campaign_id"].tolist()


def _ratio(numerator: np.ndarray, denominator: np.ndarray) -> np.ndarray:
    """Cociente elemento a elemento, con 0 donde el denominador es 0."""
    numerator = numerator.astype(float)
    denominator = denominator.astype(float)
    return np.divide(
        numerator,
        denominator,
        out=np.zeros_like(numerator),
        where=denominator > 0,
    )


def _propagate_true(hourly: pd.DataFrame, mask: np.ndarray, new_true: np.ndarray) -> None:
    """Fija las ventas reales nuevas y recalcula conversiones de plataforma con la latencia.

    La fracción que reporta la plataforma (`conversions / true_conversions`) se conserva fila a
    fila, así que la latencia de los dos últimos días del mundo base sigue presente.
    """
    true = hourly.loc[mask, "true_conversions"].to_numpy()
    conversions = hourly.loc[mask, "conversions"].to_numpy()
    true_value = hourly.loc[mask, "true_conversion_value"].to_numpy()
    aov = _ratio(true_value, true)
    latency = _ratio(conversions, true)
    new_conversions = np.rint(new_true * latency).astype(np.int64)
    hourly.loc[mask, "true_conversions"] = new_true
    hourly.loc[mask, "true_conversion_value"] = new_true * aov
    hourly.loc[mask, "conversions"] = new_conversions
    hourly.loc[mask, "conversion_value"] = new_conversions * aov


def _cpc_increase(hourly: pd.DataFrame, mask: np.ndarray, magnitude: float) -> None:
    """Sube el CPC multiplicando el gasto; clics, conversiones y tienda no cambian."""
    hourly.loc[mask, "spend"] = hourly.loc[mask, "spend"].to_numpy() * (1 + magnitude)


def _thin(
    frame: pd.DataFrame, mask: np.ndarray, counts: np.ndarray, keep: np.ndarray | float
) -> np.ndarray:
    """Reparte `round(sum(counts * keep))` entre las filas de `mask` por restos mayores.

    Igual que la latencia del mundo base: cada fila recibe `floor(n * keep)` o una unidad más,
    las unidades sobrantes van a las filas con mayor resto y el desempate es estable por
    `(ts, device)`. Como `keep <= 1`, ninguna fila supera su valor original.
    """
    keep_rows = np.broadcast_to(np.asarray(keep, dtype=float), counts.shape)
    rows = frame.loc[mask, ["ts", "device"]].reset_index(drop=True)
    order = rows.sort_values(["ts", "device"], kind="stable").index.to_numpy()
    scaled = counts[order].astype(float) * keep_rows[order]
    floored = np.floor(scaled)
    extra = int(np.rint(scaled.sum())) - int(floored.sum())
    remainder_order = np.argsort(-(scaled - floored), kind="stable")
    floored[remainder_order[:extra]] += 1
    result = np.zeros(len(counts), dtype=np.int64)
    result[order] = floored
    return result


def _cvr_drop(hourly: pd.DataFrame, mask: np.ndarray, magnitude: float) -> None:
    """Reduce las ventas reales al (1 - m) de forma determinista y recalcula la cascada."""
    true = hourly.loc[mask, "true_conversions"].to_numpy()
    _propagate_true(hourly, mask, _thin(hourly, mask, true, 1 - magnitude))


def _tracking_loss(hourly: pd.DataFrame, mask: np.ndarray, magnitude: float) -> None:
    """Reduce solo lo que reporta la plataforma; las ventas reales y la tienda no cambian.

    Las conversiones de plataforma se reparten con restos mayores sobre el total de la ventana
    del canal, como la latencia del mundo base.
    """
    conversions = hourly.loc[mask, "conversions"].to_numpy()
    value = hourly.loc[mask, "conversion_value"].to_numpy()
    kept = _thin(hourly, mask, conversions, 1 - magnitude)
    hourly.loc[mask, "conversions"] = kept
    hourly.loc[mask, "conversion_value"] = _ratio(value, conversions) * kept


def _creative_fatigue(
    hourly: pd.DataFrame, mask: np.ndarray, spec: AnomalySpec, *, fixed_cost: bool
) -> None:
    """Hace caer el CTR linealmente hasta (1 - m) al final de la ventana y arrastra la cascada.

    En `email` el gasto es coste fijo (ESP), así que no se escala; solo bajan clics y ventas.
    """
    day_offset = (
        hourly.loc[mask, "ts"].dt.normalize() - pd.Timestamp(spec.start_day)
    ).dt.days.to_numpy()
    span = max(spec.duration_days - 1, 1)
    factor = 1 - spec.magnitude * day_offset / span
    clicks = hourly.loc[mask, "clicks"].to_numpy()
    new_clicks = _thin(hourly, mask, clicks, factor)
    keep = _ratio(new_clicks, clicks)
    if not fixed_cost:
        hourly.loc[mask, "spend"] = hourly.loc[mask, "spend"].to_numpy() * keep
    hourly.loc[mask, "clicks"] = new_clicks
    true = hourly.loc[mask, "true_conversions"].to_numpy()
    _propagate_true(hourly, mask, _thin(hourly, mask, true, keep))


def _budget_cap(hourly: pd.DataFrame, campaigns: pd.DataFrame, spec: AnomalySpec) -> None:
    """Agota el presupuesto a la hora `cap_hour` de cada día de la ventana.

    Las horas anteriores al tope no cambian. Desde la hora de tope todas las métricas, también
    las ventas reales, valen 0. El presupuesto nuevo es el máximo gasto diario previo al tope
    dentro de la ventana, de modo que ningún día lo supera.
    """
    window = _window_mask(hourly, [spec.campaign_id], spec)
    hour = hourly["ts"].dt.hour.to_numpy()
    day = hourly["ts"].dt.normalize()
    before = window & (hour < spec.cap_hour)
    after = window & ~before
    pre_cap_spend = hourly.loc[before, "spend"].groupby(day[before]).sum()
    budget = float(pre_cap_spend.max())
    for column in METRIC_COLUMNS:
        hourly.loc[after, column] = 0
    campaigns.loc[campaigns["campaign_id"] == spec.campaign_id, "daily_budget"] = budget


def _rebuild_daily(daily: pd.DataFrame, hourly: pd.DataFrame, days: set[date]) -> pd.DataFrame:
    """Recalcula las filas diarias de los días tocados como suma exacta de sus horas."""
    if not days:
        return daily.copy()
    keys = ["date", "campaign_id", "device"]
    with_date = hourly.assign(date=hourly["ts"].dt.date)
    selected = with_date[with_date["date"].isin(sorted(days))]
    sums = selected.groupby(keys)[list(METRIC_COLUMNS)].sum()
    result = daily.set_index(keys)
    result.loc[sums.index, list(METRIC_COLUMNS)] = sums.to_numpy()
    result = result.reset_index()
    for column in METRIC_COLUMNS:
        result[column] = result[column].astype(daily[column].dtype)
    return result[list(daily.columns)]


def _true_by_channel_day(daily: pd.DataFrame, channel_map: pd.Series) -> pd.DataFrame:
    """Ventas reales diarias por canal y día."""
    frame = pd.DataFrame(
        {
            "date": daily["date"],
            "channel": daily["campaign_id"].map(channel_map),
            "true_conversions": daily["true_conversions"],
            "true_conversion_value": daily["true_conversion_value"],
        }
    )
    return frame.groupby(["date", "channel"])[["true_conversions", "true_conversion_value"]].sum()


def _rebuild_shop(world: World, campaigns: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    """Recalcula pedidos e ingresos de tienda solo en los canal-día cuyas ventas reales cambian."""
    channel_map = campaigns.set_index("campaign_id")["channel"]
    old_true = _true_by_channel_day(world.ad_metrics_daily, channel_map)
    new_true = _true_by_channel_day(daily, channel_map)
    changed = old_true.loc[new_true.index, "true_conversions"] != new_true["true_conversions"]
    shop = world.shop_orders_daily.copy()
    changed_keys = changed[changed.to_numpy()].index
    if len(changed_keys) == 0:
        return shop
    keys = pd.MultiIndex.from_arrays([shop["date"], shop["channel"]])
    mask = np.asarray(keys.isin(changed_keys), dtype=bool)
    selected = keys[mask]
    multiplier = shop.loc[mask, "shop_multiplier"].to_numpy()
    true_orders = new_true.loc[selected, "true_conversions"].to_numpy()
    true_revenue = new_true.loc[selected, "true_conversion_value"].to_numpy()
    shop.loc[mask, "orders"] = np.rint(true_orders * multiplier).astype(np.int64)
    shop.loc[mask, "revenue"] = np.round(true_revenue * multiplier, 2)
    return shop
