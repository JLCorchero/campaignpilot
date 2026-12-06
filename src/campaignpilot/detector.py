"""Detector baseline por z-score robusto con regla horaria (ADR-004).

Lee solo tablas públicas de DuckDB (`campaigns`, `ad_metrics_daily`,
`ad_metrics_hourly` y `shop_orders_daily`). No importa el generador ni los
escenarios: la verdad del mundo nunca llega aquí.
"""

import math
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import yaml

FEATURES: tuple[str, ...] = ("cpc", "cvr", "ctr", "spend", "conversions", "tracking_ratio")
"""Las seis features semanales por campaña (ADR-004 §1)."""

COUNT_COLUMNS: tuple[str, ...] = (
    "impressions",
    "clicks",
    "channel_conversions",
    "shop_orders",
)
"""Recuentos semanales que alimentan el error de muestreo (ADR-004, Enmienda 1)."""

CONFIG_PATH = Path(__file__).resolve().parents[2] / "eval" / "config" / "detector.yaml"
"""Configuración por defecto del detector."""

BUDGET_EXCLUDED_CHANNEL = "email"
"""El email no tiene subasta, así que la regla horaria no se le aplica."""

MAD_SCALE = 1.4826
"""Factor que hace comparable la MAD con la desviación típica de una normal."""

NUMERIC_FLOOR = 1e-9
"""Suelo numérico del denominador de la z robusta."""

_WEEKLY_SQL = """
    WITH campaign_weeks AS (
        SELECT
            strftime(m.date, '%G-W%V') AS iso_week,
            m.campaign_id,
            c.channel,
            SUM(m.spend) AS spend,
            SUM(m.impressions) AS impressions,
            SUM(m.clicks) AS clicks,
            SUM(m.conversions) AS conversions
        FROM ad_metrics_daily AS m
        JOIN campaigns AS c USING (campaign_id)
        WHERE m.date BETWEEN ? AND ?
        GROUP BY ALL
    ),
    channel_weeks AS (
        SELECT
            iso_week,
            channel,
            SUM(conversions) AS conversions
        FROM campaign_weeks
        GROUP BY iso_week, channel
    ),
    channel_orders AS (
        SELECT
            strftime(s.date, '%G-W%V') AS iso_week,
            s.channel,
            SUM(s.orders) AS orders
        FROM shop_orders_daily AS s
        WHERE s.date BETWEEN ? AND ?
        GROUP BY ALL
    )
    SELECT
        w.campaign_id,
        w.iso_week,
        w.spend / NULLIF(w.clicks, 0) AS cpc,
        w.clicks * 1.0 / NULLIF(w.impressions, 0) AS ctr,
        w.conversions * 1.0 / NULLIF(w.clicks, 0) AS cvr,
        w.spend AS spend,
        w.conversions * 1.0 AS conversions,
        cw.conversions * 1.0 / NULLIF(co.orders, 0) AS tracking_ratio,
        w.impressions * 1.0 AS impressions,
        w.clicks * 1.0 AS clicks,
        cw.conversions * 1.0 AS channel_conversions,
        co.orders * 1.0 AS shop_orders
    FROM campaign_weeks AS w
    LEFT JOIN channel_weeks AS cw
        ON cw.iso_week = w.iso_week AND cw.channel = w.channel
    LEFT JOIN channel_orders AS co
        ON co.iso_week = w.iso_week AND co.channel = w.channel
    ORDER BY w.iso_week, w.campaign_id
"""

_HOURLY_SQL = """
    SELECT
        h.campaign_id,
        c.channel,
        CAST(h.ts AS DATE) AS day,
        EXTRACT(hour FROM h.ts) AS hour,
        SUM(h.spend) AS spend
    FROM ad_metrics_hourly AS h
    JOIN campaigns AS c USING (campaign_id)
    WHERE CAST(h.ts AS DATE) BETWEEN ? AND ?
    GROUP BY ALL
"""


@dataclass(frozen=True)
class DetectorConfig:
    """Parámetros del detector, cargados de `eval/config/detector.yaml`."""

    history_weeks: int
    mad_floor: float
    tau: float
    hourly_history_weeks: int
    cap_hour_margin: int
    tau_grid: tuple[float, ...]
    healthy_fp_max: float


@dataclass(frozen=True)
class Detection:
    """Campaña marcada por el detector en la semana analizada."""

    campaign_id: str
    channel: str
    zscores: dict[str, float]
    budget_exhausted: bool
    score: float


def load_detector_config(path: Path | None = None) -> DetectorConfig:
    """Carga la configuración del detector. Por defecto, `eval/config/detector.yaml`."""
    with (path or CONFIG_PATH).open(encoding="utf-8") as handle:
        raw = yaml.safe_load(handle)
    return DetectorConfig(
        history_weeks=int(raw["history_weeks"]),
        mad_floor=float(raw["mad_floor"]),
        tau=float(raw["tau"]),
        hourly_history_weeks=int(raw["hourly_history_weeks"]),
        cap_hour_margin=int(raw["cap_hour_margin"]),
        tau_grid=tuple(float(value) for value in raw["tau_grid"]),
        healthy_fp_max=float(raw["healthy_fp_max"]),
    )


def _week_bounds(week: str) -> tuple[date, date]:
    """Devuelve el lunes y el domingo de una semana ISO con formato `AAAA-Wss`."""
    year_text, week_text = week.split("-W")
    monday = date.fromisocalendar(int(year_text), int(week_text), 1)
    return monday, monday + timedelta(days=6)


def weekly_features(
    conn: duckdb.DuckDBPyConnection, week: str = "2026-W48", history_weeks: int = 8
) -> pd.DataFrame:
    """Features semanales por campaña como razón de sumas, una fila por campaña y semana.

    `tracking_ratio` es el cociente entre las conversiones del canal y sus pedidos de
    tienda; es igual para todas las campañas del canal. Sin pedidos vale NULL y con
    pérdida total de tracking vale 0.
    """
    monday, sunday = _week_bounds(week)
    start = monday - timedelta(weeks=history_weeks)
    frame = conn.execute(_WEEKLY_SQL, [start, sunday, start, sunday]).df()
    return frame[["campaign_id", "iso_week", *FEATURES, *COUNT_COLUMNS]]


def _finite_median(values: np.ndarray) -> float:
    """Mediana de los valores finitos, o NaN si no hay ninguno."""
    finite = np.asarray(values, dtype=float)
    finite = finite[np.isfinite(finite)]
    return float(np.median(finite)) if finite.size else float("nan")


def robust_z(
    history: np.ndarray, value: float, mad_floor: float, sampling_se: float = 0.0
) -> float:
    """z robusto del valor frente a la historia finita (ADR-004, Enmienda 1).

    Denominador `max(1,4826·MAD, mad_floor·|mediana|, sampling_se, 1e-9)`. El término
    `sampling_se` es el error estándar de muestreo de la semana analizada; por defecto
    vale 0. Evita z infinita con historia constante. Si la historia es vacía o el valor
    no es finito, vale 0.
    """
    finite = np.asarray(history, dtype=float)
    finite = finite[np.isfinite(finite)]
    if finite.size == 0 or not np.isfinite(value):
        return 0.0
    median = float(np.median(finite))
    mad = float(np.median(np.abs(finite - median)))
    se = float(sampling_se) if np.isfinite(sampling_se) else 0.0
    scale = max(MAD_SCALE * mad, mad_floor * abs(median), se, NUMERIC_FLOOR)
    return (float(value) - median) / scale


def _count(value: float) -> float:
    """Recuento para el error de muestreo: NULL, NaN o 0 cuentan como 1 (ADR-004 §1)."""
    return float(value) if np.isfinite(value) and value > 0 else 1.0


def sampling_se(feature: str, median: float, counts: dict[str, float]) -> float:
    """Error estándar de muestreo de la semana analizada para una feature (ADR-004 §1).

    `median` es la mediana histórica de la feature y `counts` los recuentos de la semana
    analizada (claves de `COUNT_COLUMNS`). `cpc` y `spend` no tienen SE. Sin mediana
    finita, vale 0.
    """
    if feature in ("cpc", "spend") or not np.isfinite(median):
        return 0.0
    if feature == "conversions":
        return math.sqrt(max(median, 0.0))
    if feature == "tracking_ratio":
        conversions = _count(counts["channel_conversions"])
        orders = _count(counts["shop_orders"])
        return abs(median) * math.sqrt(1 / conversions + 1 / orders)
    rate = min(max(median, 0.0), 1.0)
    trials = counts["clicks"] if feature == "cvr" else counts["impressions"]
    return math.sqrt(rate * (1 - rate) / _count(trials))


def _last_spend_hours(conn: duckdb.DuckDBPyConnection, first: date, last: date) -> pd.DataFrame:
    """Última hora con gasto por campaña y día, sin email. Las horas a 0 no cuentan."""
    hourly = conn.execute(_HOURLY_SQL, [first, last]).df()
    hourly["day"] = pd.to_datetime(hourly["day"]).dt.date
    hourly = hourly[(hourly["spend"] > 0) & (hourly["channel"] != BUDGET_EXCLUDED_CHANNEL)]
    return hourly.groupby(["campaign_id", "day"], as_index=False)["hour"].max()


def _budget_exhausted(
    conn: duckdb.DuckDBPyConnection, config: DetectorConfig, week: str
) -> set[str]:
    """Campañas que en algún día de la semana cortan el gasto antes de su hora habitual."""
    monday, sunday = _week_bounds(week)
    history_start = monday - timedelta(weeks=config.hourly_history_weeks)
    last = _last_spend_hours(conn, history_start, sunday)
    analyzed = last[(last["day"] >= monday) & (last["day"] <= sunday)]
    history = last[(last["day"] < monday)]
    typical = history.groupby("campaign_id")["hour"].median()
    exhausted: set[str] = set()
    for row in analyzed.itertuples(index=False):
        if row.campaign_id not in typical.index:
            continue
        if float(row.hour) <= float(typical[row.campaign_id]) - config.cap_hour_margin:
            exhausted.add(row.campaign_id)
    return exhausted


def detect(
    conn: duckdb.DuckDBPyConnection, config: DetectorConfig, week: str = "2026-W48"
) -> list[Detection]:
    """Campañas marcadas en la semana analizada, ordenadas por (score desc, campaign_id asc).

    Una campaña queda marcada si `max |z| > tau` o si tiene presupuesto agotado.
    """
    features = weekly_features(conn, week=week, history_weeks=config.history_weeks)
    exhausted = _budget_exhausted(conn, config, week)
    analyzed = features[features["iso_week"] == week]
    history = features[features["iso_week"] != week]
    channels = conn.execute("SELECT campaign_id, channel FROM campaigns").df()
    channel_of = dict(zip(channels["campaign_id"], channels["channel"], strict=True))

    detections: list[Detection] = []
    for row in analyzed.itertuples(index=False):
        campaign_id = row.campaign_id
        past = history[history["campaign_id"] == campaign_id]
        counts = {name: float(getattr(row, name)) for name in COUNT_COLUMNS}
        zscores = {}
        for feature in FEATURES:
            values = past[feature].to_numpy()
            se = sampling_se(feature, _finite_median(values), counts)
            zscores[feature] = robust_z(
                values, getattr(row, feature), config.mad_floor, sampling_se=se
            )
        score = max(abs(value) for value in zscores.values())
        budget = campaign_id in exhausted
        if score > config.tau or budget:
            detections.append(
                Detection(
                    campaign_id=campaign_id,
                    channel=channel_of[campaign_id],
                    zscores=zscores,
                    budget_exhausted=budget,
                    score=score,
                )
            )
    return sorted(detections, key=lambda d: (-d.score, d.campaign_id))
