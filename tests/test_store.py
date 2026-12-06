"""Tests de T1.3: carga del mundo sintético en DuckDB."""

import dataclasses
from datetime import date

import duckdb
import pytest

from campaignpilot.generator.world import World, generate_base_world
from campaignpilot.store import PUBLIC_TABLES, load_world

SEED = 7
VIEW = "ad_metrics_daily_by_campaign"
EXPECTED_BASE_TABLES = {
    "campaigns",
    "ad_metrics_hourly",
    "ad_metrics_daily",
    "shop_orders_daily",
}
INTERNAL_COLUMNS = {"true_conversions", "true_conversion_value", "shop_multiplier"}
HOURLY_PUBLIC_COLUMNS = {
    "ts",
    "campaign_id",
    "device",
    "spend",
    "impressions",
    "clicks",
    "conversions",
    "conversion_value",
}
SAMPLE_CAMPAIGN = "cmp_01"
SAMPLE_DAY = date(2026, 11, 23)
DERIVED_METRICS = ("ctr", "cpc", "cvr", "cpa", "roas")
METRIC_COLUMNS = ["spend", "impressions", "clicks", "conversions", "conversion_value"]
INJECTION_NAME = "'; DROP TABLE campaigns; --"


@pytest.fixture(scope="module")
def base_world() -> World:
    """Mundo base con la semilla de referencia, generado una sola vez por módulo."""
    return generate_base_world(SEED)


@pytest.fixture
def loaded_conn(base_world: World):
    """Conexión en memoria con el mundo base cargado; se cierra al terminar."""
    conn = load_world(base_world)
    yield conn
    conn.close()


def _relation_names(conn: duckdb.DuckDBPyConnection) -> set[str]:
    """Nombres de tablas y vistas del esquema principal."""
    rows = conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
    ).fetchall()
    return {name for (name,) in rows}


def _require_relation(conn: duckdb.DuckDBPyConnection, name: str) -> None:
    """Falla por aserción si la tabla o vista no existe."""
    assert name in _relation_names(conn), f"falta la relación {name}"


def test_tables_created(loaded_conn: duckdb.DuckDBPyConnection) -> None:
    assert _relation_names(loaded_conn) == EXPECTED_BASE_TABLES | {VIEW}
    assert set(PUBLIC_TABLES) == EXPECTED_BASE_TABLES


def test_row_counts_match_world(base_world: World, loaded_conn: duckdb.DuckDBPyConnection) -> None:
    expected_counts = {
        "campaigns": len(base_world.campaigns),
        "ad_metrics_hourly": len(base_world.ad_metrics_hourly),
        "ad_metrics_daily": len(base_world.ad_metrics_daily),
        "shop_orders_daily": len(base_world.shop_orders_daily),
    }
    for table, expected in expected_counts.items():
        _require_relation(loaded_conn, table)
        count = loaded_conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        assert count == expected, table


def test_internal_columns_not_exposed(loaded_conn: duckdb.DuckDBPyConnection) -> None:
    rows = loaded_conn.execute(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'main'"
    ).fetchall()
    exposed = {column for _, column in rows}
    assert exposed & INTERNAL_COLUMNS == set()
    hourly_columns = {column for table, column in rows if table == "ad_metrics_hourly"}
    assert hourly_columns == HOURLY_PUBLIC_COLUMNS


def test_derived_metrics(base_world: World, loaded_conn: duckdb.DuckDBPyConnection) -> None:
    _require_relation(loaded_conn, VIEW)
    daily = base_world.ad_metrics_daily
    sub = daily[(daily["campaign_id"] == SAMPLE_CAMPAIGN) & (daily["date"] == SAMPLE_DAY)]
    assert len(sub) == 2  # un registro por dispositivo
    spend = float(sub["spend"].sum())
    impressions = int(sub["impressions"].sum())
    clicks = int(sub["clicks"].sum())
    conversions = int(sub["conversions"].sum())
    conversion_value = float(sub["conversion_value"].sum())
    expected = {
        "ctr": clicks / impressions,
        "cpc": spend / clicks,
        "cvr": conversions / clicks,
        "cpa": spend / conversions,
        "roas": conversion_value / spend,
    }

    row = loaded_conn.execute(
        f"SELECT spend, impressions, clicks, conversions, conversion_value, "
        f"ctr, cpc, cvr, cpa, roas FROM {VIEW} "
        "WHERE date = ? AND campaign_id = ?",
        [SAMPLE_DAY, SAMPLE_CAMPAIGN],
    ).fetchone()
    assert row is not None
    got = dict(zip(METRIC_COLUMNS, row[:5], strict=True))
    assert got["spend"] == pytest.approx(spend, rel=1e-9)
    assert got["impressions"] == impressions
    assert got["clicks"] == clicks
    assert got["conversions"] == conversions
    assert got["conversion_value"] == pytest.approx(conversion_value, rel=1e-9)
    for name, value in zip(DERIVED_METRICS, row[5:], strict=True):
        assert value == pytest.approx(expected[name], rel=1e-9), name


def test_zero_division_gives_null(base_world: World) -> None:
    daily = base_world.ad_metrics_daily.copy()
    hourly = base_world.ad_metrics_hourly.copy()
    daily_mask = (daily["campaign_id"] == SAMPLE_CAMPAIGN) & (daily["date"] == SAMPLE_DAY)
    hourly_mask = (hourly["campaign_id"] == SAMPLE_CAMPAIGN) & (hourly["ts"].dt.date == SAMPLE_DAY)
    assert int(daily_mask.sum()) == 2
    assert int(hourly_mask.sum()) == 48
    daily.loc[daily_mask, METRIC_COLUMNS] = 0
    hourly.loc[hourly_mask, METRIC_COLUMNS] = 0
    world = dataclasses.replace(base_world, ad_metrics_daily=daily, ad_metrics_hourly=hourly)

    conn = load_world(world)
    try:
        _require_relation(conn, VIEW)
        row = conn.execute(
            f"SELECT spend, ctr, cpc, cvr, cpa, roas FROM {VIEW} "
            "WHERE date = ? AND campaign_id = ?",
            [SAMPLE_DAY, SAMPLE_CAMPAIGN],
        ).fetchone()
    finally:
        conn.close()
    assert row is not None
    assert row[0] == 0
    ctr, cpc, cvr, cpa, roas = row[1:]
    assert ctr is None
    assert cpc is None
    assert cvr is None
    assert cpa is None
    assert roas is None


def test_injection_names_roundtrip(base_world: World) -> None:
    campaigns = base_world.campaigns.copy()
    campaigns.loc[0, "name"] = INJECTION_NAME
    world = dataclasses.replace(base_world, campaigns=campaigns)
    expected_names = dict(zip(campaigns["campaign_id"], campaigns["name"], strict=True))

    conn = load_world(world)
    try:
        _require_relation(conn, "campaigns")
        count = conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0]
        assert count == len(campaigns)
        got_names = dict(conn.execute("SELECT campaign_id, name FROM campaigns").fetchall())
    finally:
        conn.close()
    assert got_names == expected_names
    assert got_names[campaigns.loc[0, "campaign_id"]] == INJECTION_NAME


def test_file_backed_db(base_world: World, tmp_path) -> None:
    path = tmp_path / "w.duckdb"
    conn = load_world(base_world, path)
    conn.close()
    assert path.exists()

    read_only = duckdb.connect(str(path), read_only=True)
    try:
        _require_relation(read_only, "ad_metrics_hourly")
        count = read_only.execute("SELECT COUNT(*) FROM ad_metrics_hourly").fetchone()
    finally:
        read_only.close()
    assert count[0] == len(base_world.ad_metrics_hourly)
