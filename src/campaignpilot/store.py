"""Carga del mundo sintético en DuckDB (T1.3).

STUB de la Entrega 1 (ROJO): solo crea la tabla `campaigns`. La carga completa
de las tablas, las columnas internas excluidas y la vista de métricas derivadas
se implementan en la fase VERDE.
"""

from pathlib import Path

import duckdb

from campaignpilot.generator.world import World

PUBLIC_TABLES: tuple[str, ...] = (
    "campaigns",
    "ad_metrics_hourly",
    "ad_metrics_daily",
    "shop_orders_daily",
)


def load_world(world: World, path: str | Path = ":memory:") -> duckdb.DuckDBPyConnection:
    """Carga el mundo en DuckDB (stub: solo `campaigns`)."""
    conn = duckdb.connect(str(path))
    conn.register("campaigns_source", world.campaigns)
    conn.execute("CREATE TABLE campaigns AS SELECT * FROM campaigns_source")
    return conn
