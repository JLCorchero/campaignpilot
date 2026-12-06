"""Carga del mundo sintético en DuckDB (T1.3).

Crea las tablas públicas del mundo, excluye las columnas internas (verdad
oculta del generador) y define la vista `ad_metrics_daily_by_campaign` con las
métricas derivadas como razón de sumas. Los datos entran por DataFrames
registrados; el SQL es constante y nunca concatena datos.
"""

from pathlib import Path

import duckdb
import pandas as pd

from campaignpilot.generator.world import World

PUBLIC_TABLES: tuple[str, ...] = (
    "campaigns",
    "ad_metrics_hourly",
    "ad_metrics_daily",
    "shop_orders_daily",
)

INTERNAL_COLUMNS: tuple[str, ...] = (
    "true_conversions",
    "true_conversion_value",
    "shop_multiplier",
)

_DAILY_BY_CAMPAIGN_VIEW = """
CREATE VIEW ad_metrics_daily_by_campaign AS
SELECT
    date,
    campaign_id,
    spend,
    impressions,
    clicks,
    conversions,
    conversion_value,
    clicks * 1.0 / NULLIF(impressions, 0) AS ctr,
    spend / NULLIF(clicks, 0) AS cpc,
    conversions * 1.0 / NULLIF(clicks, 0) AS cvr,
    spend / NULLIF(conversions, 0) AS cpa,
    conversion_value / NULLIF(spend, 0) AS roas
FROM (
    SELECT
        date,
        campaign_id,
        SUM(spend) AS spend,
        SUM(impressions) AS impressions,
        SUM(clicks) AS clicks,
        SUM(conversions) AS conversions,
        SUM(conversion_value) AS conversion_value
    FROM ad_metrics_daily
    GROUP BY date, campaign_id
)
"""


def _public_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Devuelve una copia sin las columnas internas del generador."""
    return frame.drop(columns=list(INTERNAL_COLUMNS), errors="ignore")


def _create_table(conn: duckdb.DuckDBPyConnection, table: str, frame: pd.DataFrame) -> None:
    """Crea una tabla a partir de un DataFrame y quita el registro temporal."""
    source = f"_source_{table}"
    conn.register(source, frame)
    try:
        conn.execute(f"CREATE TABLE {table} AS SELECT * FROM {source}")
    finally:
        conn.unregister(source)


def load_world(world: World, path: str | Path = ":memory:") -> duckdb.DuckDBPyConnection:
    """Carga el mundo en DuckDB y devuelve la conexión abierta.

    Las tablas públicas no contienen columnas internas. La vista
    `ad_metrics_daily_by_campaign` suma los dispositivos y calcula los ratios
    como razón de sumas; un denominador 0 produce `NULL`.
    """
    conn = duckdb.connect(str(path))
    frames = {
        "campaigns": world.campaigns,
        "ad_metrics_hourly": world.ad_metrics_hourly,
        "ad_metrics_daily": world.ad_metrics_daily,
        "shop_orders_daily": world.shop_orders_daily,
    }
    for table in PUBLIC_TABLES:
        _create_table(conn, table, _public_frame(frames[table]))
    conn.execute(_DAILY_BY_CAMPAIGN_VIEW)
    return conn
