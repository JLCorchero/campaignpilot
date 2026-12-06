"""Tests de T1.1: mundo base sintético reproducible."""

import hashlib
import subprocess
import sys
from datetime import date

import numpy as np
import pandas as pd
import pytest

from campaignpilot.generator.world import (
    ANALYZED_WEEK,
    END_DATE,
    HOURLY_START,
    START_DATE,
    World,
    generate_base_world,
)

SEED = 7
PAID_CHANNELS = ("google_search", "meta", "tiktok")
TABLE_NAMES = ("campaigns", "ad_metrics_hourly", "ad_metrics_daily", "shop_orders_daily")
METRIC_COLUMNS = ["spend", "impressions", "clicks", "conversions", "conversion_value"]
NUMERIC_METRIC_COLUMNS = [
    *METRIC_COLUMNS,
    "true_conversions",
    "true_conversion_value",
]
DAYS_IN_PERIOD = 182
LAST_TWO_DAYS = {date(2026, 11, 28), date(2026, 11, 29)}


@pytest.fixture(scope="module")
def base_world() -> World:
    """Mundo base con la semilla de referencia, generado una sola vez por módulo."""
    return generate_base_world(SEED)


def _assert_all_tables_not_empty(world: World) -> None:
    """Comprueba que ninguna tabla del mundo está vacía."""
    for name in TABLE_NAMES:
        assert not getattr(world, name).empty, f"la tabla `{name}` está vacía"


def _daily_with_channel(world: World) -> pd.DataFrame:
    """Une las métricas diarias con el canal de cada campaña."""
    channels = world.campaigns[["campaign_id", "channel"]]
    return world.ad_metrics_daily.merge(channels, on="campaign_id")


def test_same_seed_same_world():
    """Dos generaciones con la misma semilla dan los cuatro DataFrames idénticos."""
    first = generate_base_world(SEED)
    second = generate_base_world(SEED)

    assert first.seed == SEED
    _assert_all_tables_not_empty(first)
    for name in TABLE_NAMES:
        pd.testing.assert_frame_equal(getattr(first, name), getattr(second, name))


def test_same_seed_same_world_across_processes(base_world):
    """El sha256 de las métricas diarias coincide entre un subproceso y este proceso."""
    assert not base_world.ad_metrics_daily.empty
    code = (
        "import hashlib\n"
        "from campaignpilot.generator.world import generate_base_world\n"
        f"world = generate_base_world({SEED})\n"
        "print(hashlib.sha256(world.ad_metrics_daily.to_csv().encode()).hexdigest())\n"
    )

    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    local_hash = hashlib.sha256(base_world.ad_metrics_daily.to_csv().encode()).hexdigest()
    assert result.stdout.strip() == local_hash


def test_different_seed_different_world():
    """Las semillas 7 y 8 producen métricas diarias distintas."""
    seed_seven = generate_base_world(7)
    seed_eight = generate_base_world(8)

    assert not seed_seven.ad_metrics_daily.empty
    assert not seed_seven.ad_metrics_daily.equals(seed_eight.ad_metrics_daily)


def test_shapes_and_calendar(base_world):
    """Fechas fijas, 16 campañas y el número exacto de filas de cada tabla de métricas."""
    assert (
        date(2026, 6, 1),
        date(2026, 11, 29),
        date(2026, 11, 2),
        "2026-W48",
    ) == (START_DATE, END_DATE, HOURLY_START, ANALYZED_WEEK)

    campaigns = base_world.campaigns
    assert len(campaigns) == 16
    assert sorted(campaigns["campaign_id"]) == [f"cmp_{i:02d}" for i in range(1, 17)]
    assert campaigns["channel"].value_counts().to_dict() == {
        "google_search": 5,
        "meta": 5,
        "tiktok": 3,
        "email": 3,
    }

    daily = base_world.ad_metrics_daily
    assert len(daily) == DAYS_IN_PERIOD * 16 * 2
    assert min(daily["date"]) == START_DATE
    assert max(daily["date"]) == END_DATE

    hourly = base_world.ad_metrics_hourly
    assert len(hourly) == 28 * 24 * 16 * 2
    assert pd.Timestamp(hourly["ts"].min()).date() == HOURLY_START


def test_daily_equals_sum_of_hourly(base_world):
    """En las últimas 4 semanas, la suma horaria por día, campaña y dispositivo es la diaria."""
    hourly = base_world.ad_metrics_hourly.assign(date=base_world.ad_metrics_hourly["ts"].dt.date)
    keys = ["date", "campaign_id", "device"]
    summed = hourly.groupby(keys, as_index=False)[METRIC_COLUMNS].sum()

    daily = base_world.ad_metrics_daily[keys + METRIC_COLUMNS]
    daily = daily[daily["date"] >= HOURLY_START]

    merged = summed.merge(
        daily, on=keys, how="outer", suffixes=("_hourly", "_daily"), indicator=True
    )
    assert len(merged) > 0
    assert (merged["_merge"] == "both").all()
    for column in METRIC_COLUMNS:
        assert np.isclose(merged[f"{column}_hourly"], merged[f"{column}_daily"]).all()


def test_funnel_invariants(base_world):
    """Sin NaN ni negativos, con clics ≤ impresiones y conversiones ≤ clics."""
    for table in (base_world.ad_metrics_hourly, base_world.ad_metrics_daily):
        assert not table.empty
        assert table[NUMERIC_METRIC_COLUMNS].notna().all().all()
        assert (table[NUMERIC_METRIC_COLUMNS] >= 0).all().all()
        assert (table["clicks"] <= table["impressions"]).all()
        assert (table["conversions"] <= table["clicks"]).all()

    shop = base_world.shop_orders_daily
    assert not shop.empty
    assert shop[["orders", "revenue"]].notna().all().all()
    assert (shop[["orders", "revenue"]] >= 0).all().all()


def test_budget_never_exhausted_in_base(base_world):
    """El gasto diario de cada campaña (suma de dispositivos) queda por debajo de su presupuesto."""
    spend = base_world.ad_metrics_daily.groupby(["campaign_id", "date"], as_index=False)[
        "spend"
    ].sum()
    spend = spend.merge(base_world.campaigns[["campaign_id", "daily_budget"]], on="campaign_id")

    assert len(spend) == 16 * DAYS_IN_PERIOD
    assert (spend["spend"] < spend["daily_budget"]).all()


def test_shop_orders_track_true_conversions(base_world):
    """La tienda sigue a las conversiones reales: orders / true_conversions ≈ 1 con poco ruido."""
    true_by_day = (
        _daily_with_channel(base_world)
        .groupby(["channel", "date"], as_index=False)["true_conversions"]
        .sum()
    )
    shop = base_world.shop_orders_daily.merge(true_by_day, on=["channel", "date"])

    assert len(base_world.shop_orders_daily) == 4 * DAYS_IN_PERIOD
    assert len(shop) == 4 * DAYS_IN_PERIOD
    ratio = shop["orders"] / shop["true_conversions"]
    assert ratio.between(0.85, 1.15).all()
    assert (ratio.groupby(shop["channel"]).std() < 0.05).all()


def test_attribution_lag_last_two_days(base_world):
    """Los dos últimos días reportan 10-20 % menos conversiones; el resto de días no tiene sesgo."""
    sums = (
        _daily_with_channel(base_world)
        .groupby(["channel", "date"], as_index=False)[["conversions", "true_conversions"]]
        .sum()
    )

    lagged = sums[sums["date"].isin(LAST_TWO_DAYS)]
    lagged_by_channel = lagged.groupby("channel")[["conversions", "true_conversions"]].sum()
    lag_ratio = lagged_by_channel["conversions"] / lagged_by_channel["true_conversions"]
    assert len(lag_ratio) == 4
    assert lag_ratio.between(0.80, 0.90).all()

    normal = sums[~sums["date"].isin(LAST_TWO_DAYS)]
    assert len(normal) == 4 * (DAYS_IN_PERIOD - 2)
    normal_ratio = normal["conversions"] / normal["true_conversions"]
    assert np.isclose(normal_ratio, 1.0, rtol=0, atol=1e-9).all()


def test_email_fixed_cost(base_world):
    """En cada campaña de email, el gasto diario es el mismo todos los días."""
    campaigns = base_world.campaigns
    email_ids = campaigns.loc[campaigns["channel"] == "email", "campaign_id"]
    assert len(email_ids) == 3

    daily = base_world.ad_metrics_daily
    spend = (
        daily[daily["campaign_id"].isin(email_ids)].groupby(["campaign_id", "date"])["spend"].sum()
    )
    for campaign_id, series in spend.groupby(level="campaign_id"):
        assert len(series) == DAYS_IN_PERIOD, f"{campaign_id} sin todos los días"
        assert series.iloc[0] > 0
        assert np.isclose(series.to_numpy(), series.iloc[0]).all(), campaign_id


def test_paid_channels_roas_range(base_world):
    """El ROAS de plataforma del periodo queda entre 2,0 y 6,0 en cada canal de pago."""
    sums = _daily_with_channel(base_world).groupby("channel")[["conversion_value", "spend"]].sum()
    roas = sums["conversion_value"] / sums["spend"]

    assert set(PAID_CHANNELS).issubset(roas.index)
    paid = roas.loc[list(PAID_CHANNELS)]
    assert ((paid >= 2.0) & (paid <= 6.0)).all()


def test_weekly_seasonality_present(base_world):
    """En meta, las impresiones medias del sábado difieren más de un 5 % de las del martes."""
    meta = _daily_with_channel(base_world)
    meta = meta[meta["channel"] == "meta"]
    per_day = meta.groupby("date")["impressions"].sum()

    assert len(per_day) == DAYS_IN_PERIOD
    weekdays = pd.to_datetime(per_day.index).day_of_week
    saturday = per_day[weekdays == 5].mean()
    tuesday = per_day[weekdays == 1].mean()
    assert abs(saturday - tuesday) / tuesday > 0.05
