"""Mundo base sintético de CampaignPilot (T1.1).

A partir de una semilla genera 16 campañas de cuatro canales, sus métricas horarias y diarias
y los pedidos diarios de la tienda. Las métricas horarias se generan para todo el periodo, pero
solo se publican desde `HOURLY_START`. Toda la aleatoriedad sale de un único
`numpy.random.Generator` creado con `default_rng(seed)` y pasado explícitamente.
"""

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

from campaignpilot.contracts import Channel

START_DATE = date(2026, 6, 1)
"""Primer día del periodo (lunes)."""

END_DATE = date(2026, 11, 29)
"""Último día del periodo (domingo). El periodo son 26 semanas."""

HOURLY_START = date(2026, 11, 2)
"""Primer día del que se publican datos horarios (últimas 4 semanas)."""

ANALYZED_WEEK = "2026-W48"
"""Semana ISO analizada: del 2026-11-23 al 2026-11-29."""

DAYS = (END_DATE - START_DATE).days + 1
"""Número de días del periodo (182)."""

HOURS_PER_DAY = 24
DEVICES = ("mobile", "desktop")
DEVICE_SHARE = np.array([0.6, 0.4])
"""Reparto de impresiones entre dispositivos (móvil domina en comercio online)."""

CHANNELS = (Channel.google_search, Channel.meta, Channel.tiktok, Channel.email)
CAMPAIGN_CHANNELS = (
    (Channel.google_search,) * 5
    + (Channel.meta,) * 5
    + (Channel.tiktok,) * 3
    + (Channel.email,) * 3
)
"""Canal de cada campaña: cmp_01 a cmp_05 en búsqueda, cmp_06 a cmp_10 en Meta, etc."""

CHANNEL_LABELS = {
    Channel.google_search: "Búsqueda",
    Channel.meta: "Meta",
    Channel.tiktok: "TikTok",
    Channel.email: "Email",
}

WEEKLY_PROFILE = np.array([1.00, 0.95, 1.00, 1.02, 1.08, 1.15, 1.05])
"""Factor semanal de lunes a domingo. Los fines de semana convierten más en comercio español."""

_HOURLY_PROFILE_RAW = np.array(
    [
        0.35, 0.25, 0.20, 0.20, 0.25, 0.40, 0.70, 1.00, 1.20, 1.30, 1.35, 1.40,
        1.40, 1.35, 1.30, 1.30, 1.35, 1.40, 1.50, 1.60, 1.55, 1.30, 0.90, 0.60,
    ]
)  # fmt: skip
HOURLY_PROFILE = _HOURLY_PROFILE_RAW / _HOURLY_PROFILE_RAW.mean()
"""Perfil horario normalizado a media 1: valle de madrugada y pico a las 19-20 h."""

TREND_GROWTH = 0.05
"""Crecimiento lineal de la demanda a lo largo del periodo (+5 %)."""

IMPRESSION_NOISE_SIGMA = 0.10
"""Desviación del ruido lognormal de las impresiones por campaña, dispositivo y hora."""

CAMPAIGN_SCALE_SIGMA = 0.20
"""Desviación del tamaño de cada campaña (lognormal) respecto a su canal."""

UNIT_JITTER = (0.90, 1.10)
"""Rango uniforme que varía el CPC y la CVR de cada campaña respecto a su canal."""

LAG_DAYS = 2
LAG_KEEP_RANGE = (0.84, 0.86)
"""Fracción de conversiones que reporta la plataforma en los dos últimos días (latencia).

El test exige un cociente en [0,80, 0,90]. El rango es estrecho porque el redondeo del
acumulado añade hasta ±0,5 conversiones por serie; con un rango más amplio, alguna semilla
de 0 a 39 queda fuera del intervalo del test.
"""

SHOP_FACTOR_RANGE = (0.95, 1.05)
"""Factor constante por canal y semilla entre pedidos de tienda y ventas reales.

El test exige un cociente en [0,85, 1,15]. Con sigma = 0,02 de ruido diario, un factor cerca de
1,10 hace que el máximo diario supere 1,15 en casi la mitad de las semillas de 0 a 39. Por eso
el rango es [0,95, 1,05]: la desviación máxima queda muy por debajo del límite del test.
"""

SHOP_NOISE_SIGMA = 0.02
"""Desviación del ruido lognormal diario de la tienda."""

BUDGET_HEADROOM = 1.35
"""Presupuesto diario frente al gasto diario máximo de la campaña (mínimo exigido: 1,3)."""


@dataclass(frozen=True)
class ChannelParams:
    """Parámetros base de un canal, por campaña y día.

    Cifras orientativas para un comercio online español. En `email`, `daily_impressions` son
    envíos, `ctr` es la tasa de clic y `fixed_daily_cost` el coste fijo diario del servicio de
    envío (no hay subasta, así que su gasto no depende de los clics).
    """

    daily_impressions: float
    ctr: float
    cpc: float
    cvr: float
    aov: float
    fixed_daily_cost: float = 0.0


CHANNEL_PARAMS: dict[Channel, ChannelParams] = {
    Channel.google_search: ChannelParams(
        daily_impressions=9_000, ctr=0.05, cpc=0.55, cvr=0.035, aov=62.0
    ),
    Channel.meta: ChannelParams(daily_impressions=30_000, ctr=0.012, cpc=0.40, cvr=0.02, aov=58.0),
    Channel.tiktok: ChannelParams(
        daily_impressions=40_000, ctr=0.010, cpc=0.25, cvr=0.015, aov=52.0
    ),
    Channel.email: ChannelParams(
        daily_impressions=30_000, ctr=0.03, cpc=0.0, cvr=0.025, aov=65.0, fixed_daily_cost=55.0
    ),
}
"""Parámetros base por canal.

El ROAS de plataforma de cada canal de pago queda cerca de 3. El coste fijo de email (55 €/día
por campaña) da un ROAS de unos 20-30, dentro del rango realista de un servicio de envío (ESP)
con una base de contactos propia.
"""


@dataclass(frozen=True)
class World:
    """Mundo sintético completo: semilla y tablas de campañas, métricas y tienda.

    Las columnas `true_conversions`, `true_conversion_value` y `shop_multiplier` son internas:
    la base de datos no las publica.
    """

    seed: int
    campaigns: pd.DataFrame
    ad_metrics_hourly: pd.DataFrame
    ad_metrics_daily: pd.DataFrame
    shop_orders_daily: pd.DataFrame


def _to_daily(hourly: np.ndarray, n_campaigns: int) -> np.ndarray:
    """Suma las 24 horas de cada día: (campañas, dispositivos, horas) a (..., días)."""
    return hourly.reshape(n_campaigns, len(DEVICES), DAYS, HOURS_PER_DAY).sum(axis=-1)


def _largest_remainder(counts: np.ndarray, keep: float) -> np.ndarray:
    """Reduce `counts` a una fracción `keep` con enteros que suman round(keep * total).

    Cada fila queda entre floor(keep * n) y floor(keep * n) + 1, así que nunca supera su valor
    original. Las unidades sobrantes van a las filas con mayor resto, con desempate estable.
    """
    scaled = counts * keep
    floored = np.floor(scaled)
    target = int(np.rint(scaled.sum()))
    extra = target - int(floored.sum())
    order = np.argsort(-(scaled - floored), kind="stable")
    floored[order[:extra]] += 1
    return floored.astype(np.int64)


def _to_long(
    time_name: str,
    time_values: np.ndarray,
    campaign_ids: np.ndarray,
    values: dict[str, np.ndarray],
) -> pd.DataFrame:
    """Convierte arrays (campañas, dispositivos, tiempo) en una tabla larga ordenada."""
    n_campaigns, n_devices, n_times = next(iter(values.values())).shape
    c_idx, d_idx, k_idx = np.meshgrid(
        np.arange(n_campaigns), np.arange(n_devices), np.arange(n_times), indexing="ij"
    )
    frame = pd.DataFrame(
        {
            time_name: time_values[k_idx.ravel()],
            "campaign_id": campaign_ids[c_idx.ravel()],
            "device": np.array(DEVICES, dtype=object)[d_idx.ravel()],
        }
    )
    for name, array in values.items():
        frame[name] = array.ravel()
    return frame.sort_values([time_name, "campaign_id", "device"], kind="stable").reset_index(
        drop=True
    )


def generate_base_world(seed: int) -> World:
    """Genera el mundo base de la semilla `seed`, de forma reproducible.

    Orden de generación: campañas y tamaños, latencia y tienda por canal, impresiones por hora,
    clics y conversiones, gasto, presupuesto (a partir del gasto generado) y tienda.
    """
    rng = np.random.default_rng(seed)
    n_campaigns = len(CAMPAIGN_CHANNELS)
    n_devices = len(DEVICES)
    total_hours = DAYS * HOURS_PER_DAY

    params = [CHANNEL_PARAMS[channel] for channel in CAMPAIGN_CHANNELS]
    campaign_channel = np.array([CHANNELS.index(channel) for channel in CAMPAIGN_CHANNELS])
    is_email = np.array([channel == Channel.email for channel in CAMPAIGN_CHANNELS])

    scale = rng.lognormal(0.0, CAMPAIGN_SCALE_SIGMA, n_campaigns)
    daily_impressions = np.array([p.daily_impressions for p in params]) * scale
    ctr = np.array([p.ctr for p in params])
    cpc = np.array([p.cpc for p in params]) * rng.uniform(*UNIT_JITTER, n_campaigns)
    cvr = np.array([p.cvr for p in params]) * rng.uniform(*UNIT_JITTER, n_campaigns)
    aov = np.array([p.aov for p in params])
    email_cost = np.array([p.fixed_daily_cost for p in params]) * rng.uniform(0.8, 1.2, n_campaigns)
    lag_keep = rng.uniform(*LAG_KEEP_RANGE, len(CHANNELS))
    shop_factor = rng.uniform(*SHOP_FACTOR_RANGE, len(CHANNELS))

    # Impresiones: base x dispositivo x perfil horario x semana x tendencia x ruido lognormal.
    hours = np.arange(total_hours)
    day_index = hours // HOURS_PER_DAY
    weekday = (day_index + START_DATE.weekday()) % 7
    time_factor = (
        HOURLY_PROFILE[hours % HOURS_PER_DAY]
        * WEEKLY_PROFILE[weekday]
        * (1 + TREND_GROWTH * day_index / (DAYS - 1))
    )
    noise = rng.lognormal(
        -(IMPRESSION_NOISE_SIGMA**2) / 2,
        IMPRESSION_NOISE_SIGMA,
        size=(n_campaigns, n_devices, total_hours),
    )
    mean_impressions = (
        (daily_impressions[:, None, None] * DEVICE_SHARE[None, :, None] / HOURS_PER_DAY)
        * time_factor[None, None, :]
        * noise
    )
    impressions = np.rint(mean_impressions).astype(np.int64)

    # Embudo: clics ~ Binomial(impresiones, CTR); conversiones reales ~ Binomial(clics, CVR).
    clicks = rng.binomial(impressions, ctr[:, None, None]).astype(np.int64)
    true_conversions = rng.binomial(clicks, cvr[:, None, None]).astype(np.int64)

    # Latencia: en los dos últimos días la plataforma reporta una fracción fija del canal.
    # El total de cada canal se reparte entre sus filas con el método de restos mayores, así el
    # error del cociente es de como mucho 0,5 conversiones por canal (no por serie).
    platform_conversions = true_conversions.copy()
    lag_start = total_hours - LAG_DAYS * HOURS_PER_DAY
    for channel_number, keep in enumerate(lag_keep):
        campaign_rows = np.flatnonzero(campaign_channel == channel_number)
        window = np.ix_(campaign_rows, range(n_devices), range(lag_start, total_hours))
        thinned = _largest_remainder(true_conversions[window].ravel(), keep)
        platform_conversions[window] = thinned.reshape(
            len(campaign_rows), n_devices, LAG_DAYS * HOURS_PER_DAY
        )

    # Gasto: CPC por clic en los canales de pago; coste fijo repartido por hora en email.
    email_hourly_cost = (email_cost / (n_devices * HOURS_PER_DAY))[:, None, None]
    spend = np.where(
        is_email[:, None, None],
        email_hourly_cost,
        clicks * cpc[:, None, None],
    )

    aov_campaign = aov[:, None, None]
    true_value = true_conversions * aov_campaign
    platform_value = platform_conversions * aov_campaign

    # Presupuesto: a partir del gasto diario máximo generado, así nunca se agota en el base.
    daily_spend = _to_daily(spend, n_campaigns).sum(axis=1)
    budget = np.ceil(daily_spend.max(axis=1) * BUDGET_HEADROOM * 100) / 100

    # Tienda: pedidos = ventas reales del canal por factor por canal por ruido diario.
    daily_true_conversions = _to_daily(true_conversions, n_campaigns).sum(axis=1)
    daily_true_value = _to_daily(true_value, n_campaigns).sum(axis=1)
    channel_true_conversions = np.zeros((len(CHANNELS), DAYS))
    channel_true_value = np.zeros((len(CHANNELS), DAYS))
    np.add.at(channel_true_conversions, campaign_channel, daily_true_conversions)
    np.add.at(channel_true_value, campaign_channel, daily_true_value)
    shop_noise = rng.lognormal(0.0, SHOP_NOISE_SIGMA, size=(len(CHANNELS), DAYS))
    shop_multiplier = shop_factor[:, None] * shop_noise
    shop_orders = np.rint(channel_true_conversions * shop_multiplier).astype(np.int64)
    shop_revenue = np.round(channel_true_value * shop_multiplier, 2)

    # Tablas publicadas.
    campaign_ids = np.array([f"cmp_{i:02d}" for i in range(1, n_campaigns + 1)], dtype=object)
    channel_counter: dict[Channel, int] = {}
    names = []
    for channel in CAMPAIGN_CHANNELS:
        channel_counter[channel] = channel_counter.get(channel, 0) + 1
        names.append(f"{CHANNEL_LABELS[channel]} {channel_counter[channel]:02d}")
    campaigns = pd.DataFrame(
        {
            "campaign_id": campaign_ids,
            "name": names,
            "channel": [channel.value for channel in CAMPAIGN_CHANNELS],
            "objective": [
                "fidelización" if channel == Channel.email else "ventas"
                for channel in CAMPAIGN_CHANNELS
            ],
            "daily_budget": budget,
            "start_date": [START_DATE] * n_campaigns,
            "end_date": [END_DATE] * n_campaigns,
        }
    )

    dates = np.array([START_DATE + timedelta(days=i) for i in range(DAYS)], dtype=object)
    hourly_timestamps = (
        np.datetime64(START_DATE.isoformat(), "h") + hours.astype("timedelta64[h]")
    ).astype("datetime64[ns]")
    published_from = (HOURLY_START - START_DATE).days * HOURS_PER_DAY

    metric_names = (
        "spend",
        "impressions",
        "clicks",
        "conversions",
        "conversion_value",
        "true_conversions",
        "true_conversion_value",
    )
    hourly_values = {
        "spend": spend,
        "impressions": impressions,
        "clicks": clicks,
        "conversions": platform_conversions,
        "conversion_value": platform_value,
        "true_conversions": true_conversions,
        "true_conversion_value": true_value,
    }
    ad_metrics_hourly = _to_long(
        "ts",
        hourly_timestamps[published_from:],
        campaign_ids,
        {name: hourly_values[name][:, :, published_from:] for name in metric_names},
    )

    daily_values = {
        "spend": _to_daily(spend, n_campaigns),
        "impressions": _to_daily(impressions, n_campaigns),
        "clicks": _to_daily(clicks, n_campaigns),
        "conversions": _to_daily(platform_conversions, n_campaigns),
        "conversion_value": _to_daily(platform_value, n_campaigns),
        "true_conversions": _to_daily(true_conversions, n_campaigns),
        "true_conversion_value": _to_daily(true_value, n_campaigns),
    }
    ad_metrics_daily = _to_long("date", dates, campaign_ids, daily_values)

    channel_ids = np.array([channel.value for channel in CHANNELS], dtype=object)
    channel_grid, day_grid = np.meshgrid(np.arange(len(CHANNELS)), np.arange(DAYS), indexing="ij")
    shop_orders_daily = (
        pd.DataFrame(
            {
                "date": dates[day_grid.ravel()],
                "channel": channel_ids[channel_grid.ravel()],
                "orders": shop_orders.ravel(),
                "revenue": shop_revenue.ravel(),
                "shop_multiplier": shop_multiplier.ravel(),
            }
        )
        .sort_values(["date", "channel"], kind="stable")
        .reset_index(drop=True)
    )

    return World(
        seed=seed,
        campaigns=campaigns,
        ad_metrics_hourly=ad_metrics_hourly,
        ad_metrics_daily=ad_metrics_daily,
        shop_orders_daily=shop_orders_daily,
    )
