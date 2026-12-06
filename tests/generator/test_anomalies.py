"""Tests de T1.2: catálogo e inyección de anomalías.

Todos usan el mundo base de la semilla 7 y comparan la firma de cada causa con ese mundo base.
La ventana analizada es la semana ISO 2026-W48; la anterior, la 2026-W47.
"""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from campaignpilot.contracts import Channel, RootCause
from campaignpilot.generator.anomalies import AnomalySpec, inject, load_ranges, sample_anomaly
from campaignpilot.generator.world import World, generate_base_world

SEED = 7
TARGET = "cmp_06"
"""Campaña de Meta usada en los tests de firma."""
META_IDS = [f"cmp_{i:02d}" for i in range(6, 11)]
WINDOW_START = date(2026, 11, 23)
WINDOW_END = date(2026, 11, 30)
WINDOW_DAYS = 7
PREVIOUS_START = date(2026, 11, 16)
PREVIOUS_END = date(2026, 11, 23)
FRAME_NAMES = ("campaigns", "ad_metrics_hourly", "ad_metrics_daily", "shop_orders_daily")


@pytest.fixture(scope="module")
def base_world() -> World:
    """Mundo base de la semilla de referencia, generado una sola vez por módulo."""
    return generate_base_world(SEED)


def _window_spec(
    root_cause: RootCause,
    campaign_id: str,
    magnitude: float,
    cap_hour: int | None = None,
) -> AnomalySpec:
    """Spec que cubre la semana analizada completa."""
    return AnomalySpec(
        root_cause=root_cause,
        campaign_id=campaign_id,
        magnitude=magnitude,
        start_day=WINDOW_START,
        duration_days=WINDOW_DAYS,
        cap_hour=cap_hour,
    )


def _daily_sum(world: World, column: str, campaign_ids: list[str], start: date, end: date) -> float:
    """Suma diaria de una columna de `ad_metrics_daily` en [start, end) para las campañas dadas."""
    frame = world.ad_metrics_daily
    mask = (
        frame["campaign_id"].isin(campaign_ids) & (frame["date"] >= start) & (frame["date"] < end)
    )
    return float(frame.loc[mask, column].sum())


def _shop_sum(world: World, start: date, end: date, channel: str = "meta") -> float:
    """Pedidos de tienda de un canal en [start, end)."""
    frame = world.shop_orders_daily
    mask = (frame["channel"] == channel) & (frame["date"] >= start) & (frame["date"] < end)
    return float(frame.loc[mask, "orders"].sum())


def _cpc(world: World, campaign_ids: list[str], start: date, end: date) -> float:
    """CPC del periodo como razón de sumas: gasto entre clics."""
    spend = _daily_sum(world, "spend", campaign_ids, start, end)
    clicks = _daily_sum(world, "clicks", campaign_ids, start, end)
    return spend / clicks


def _cvr(world: World, campaign_ids: list[str], start: date, end: date) -> float:
    """CVR de plataforma del periodo como razón de sumas: conversiones entre clics."""
    conversions = _daily_sum(world, "conversions", campaign_ids, start, end)
    clicks = _daily_sum(world, "clicks", campaign_ids, start, end)
    return conversions / clicks


def _assert_worlds_equal(actual: World, expected: World) -> None:
    """Compara semilla y las cuatro tablas de dos mundos."""
    assert actual.seed == expected.seed
    for name in FRAME_NAMES:
        pd.testing.assert_frame_equal(getattr(actual, name), getattr(expected, name))


def _assert_unaffected_rows_unchanged(
    injected: World, base: World, affected_ids: list[str]
) -> None:
    """Las filas de métricas de campañas no afectadas son idénticas a las del mundo base."""
    for name in ("ad_metrics_hourly", "ad_metrics_daily"):
        new = getattr(injected, name)
        old = getattr(base, name)
        new_rows = new.loc[~new["campaign_id"].isin(affected_ids)].reset_index(drop=True)
        old_rows = old.loc[~old["campaign_id"].isin(affected_ids)].reset_index(drop=True)
        pd.testing.assert_frame_equal(new_rows, old_rows)


def test_cpc_increase_signature(base_world):
    """`cpc_increase` multiplica por 1,5 el CPC de la ventana frente al base y deja el CVR igual."""
    injected = inject(base_world, [_window_spec(RootCause.cpc_increase, TARGET, 0.5)])

    cpc_ratio = _cpc(injected, [TARGET], WINDOW_START, WINDOW_END) / _cpc(
        base_world, [TARGET], WINDOW_START, WINDOW_END
    )
    assert np.isclose(cpc_ratio, 1.5, rtol=1e-6)

    assert np.isclose(
        _cvr(injected, [TARGET], WINDOW_START, WINDOW_END),
        _cvr(base_world, [TARGET], WINDOW_START, WINDOW_END),
    )

    _assert_unaffected_rows_unchanged(injected, base_world, [TARGET])


def test_cvr_drop_signature(base_world):
    """`cvr_drop` reduce las conversiones de la campaña y también los pedidos de tienda."""
    injected = inject(base_world, [_window_spec(RootCause.cvr_drop, TARGET, 0.5)])

    conversions_ratio = _daily_sum(
        injected, "conversions", [TARGET], WINDOW_START, WINDOW_END
    ) / _daily_sum(base_world, "conversions", [TARGET], WINDOW_START, WINDOW_END)
    assert 0.40 <= conversions_ratio <= 0.60

    assert _shop_sum(injected, WINDOW_START, WINDOW_END) < _shop_sum(
        base_world, WINDOW_START, WINDOW_END
    )

    _assert_unaffected_rows_unchanged(injected, base_world, [TARGET])


def test_tracking_loss_signature(base_world):
    """`tracking_loss` baja las conversiones de plataforma de todo el canal y no toca la tienda."""
    injected = inject(base_world, [_window_spec(RootCause.tracking_loss, TARGET, 0.6)])

    pd.testing.assert_frame_equal(injected.shop_orders_daily, base_world.shop_orders_daily)

    for campaign_id in META_IDS:
        assert _daily_sum(
            injected, "conversions", [campaign_id], WINDOW_START, WINDOW_END
        ) < _daily_sum(base_world, "conversions", [campaign_id], WINDOW_START, WINDOW_END)

    conversions_ratio = _daily_sum(
        injected, "conversions", META_IDS, WINDOW_START, WINDOW_END
    ) / _daily_sum(base_world, "conversions", META_IDS, WINDOW_START, WINDOW_END)
    assert 0.35 <= conversions_ratio <= 0.45

    _assert_unaffected_rows_unchanged(injected, base_world, META_IDS)


def test_creative_fatigue_signature(base_world):
    """`creative_fatigue` hace caer el CTR a lo largo de la ventana y baja la tienda."""
    injected = inject(base_world, [_window_spec(RootCause.creative_fatigue, TARGET, 0.5)])

    def ctr_on(day: date) -> float:
        next_day = day + timedelta(days=1)
        clicks = _daily_sum(injected, "clicks", [TARGET], day, next_day)
        impressions = _daily_sum(injected, "impressions", [TARGET], day, next_day)
        return clicks / impressions

    assert ctr_on(date(2026, 11, 29)) < ctr_on(WINDOW_START)
    assert _shop_sum(injected, WINDOW_START, WINDOW_END) < _shop_sum(
        base_world, WINDOW_START, WINDOW_END
    )

    _assert_unaffected_rows_unchanged(injected, base_world, [TARGET])


def test_cvr_drop_vs_tracking_loss_distinguishable(base_world):
    """Con la misma m en Meta, `cvr_drop` deja pedidos/conversiones ~1 y `tracking_loss` > 1,5."""

    def shop_per_platform_conversions(world: World) -> float:
        return _shop_sum(world, WINDOW_START, WINDOW_END) / _daily_sum(
            world, "conversions", META_IDS, WINDOW_START, WINDOW_END
        )

    cvr_world = inject(base_world, [_window_spec(RootCause.cvr_drop, TARGET, 0.5)])
    loss_world = inject(base_world, [_window_spec(RootCause.tracking_loss, TARGET, 0.5)])

    assert 0.85 <= shop_per_platform_conversions(cvr_world) <= 1.20
    assert shop_per_platform_conversions(loss_world) > 1.5


def test_inject_empty_is_identity(base_world):
    """`inject(world, [])` devuelve un mundo igual al de entrada."""
    _assert_worlds_equal(inject(base_world, []), base_world)


def test_inject_rejects_duplicate_causes(base_world):
    """Dos specs con la misma causa lanzan `ValueError`."""
    specs = [
        _window_spec(RootCause.cvr_drop, "cmp_06", 0.5),
        _window_spec(RootCause.cvr_drop, "cmp_07", 0.3),
    ]
    with pytest.raises(ValueError):
        inject(base_world, specs)


def test_budget_cap_signature(base_world):
    """`budget_cap` a las 12:00: gasto 0 desde esa hora y gasto diario igual al nuevo tope."""
    injected = inject(base_world, [_window_spec(RootCause.budget_cap, TARGET, 0.0, cap_hour=12)])

    hourly = injected.ad_metrics_hourly
    window = hourly[
        (hourly["campaign_id"] == TARGET)
        & (hourly["ts"].dt.date >= WINDOW_START)
        & (hourly["ts"].dt.date < WINDOW_END)
    ]
    hour = window["ts"].dt.hour
    assert (
        (window.loc[hour >= 12, ["spend", "impressions", "clicks", "conversions"]] == 0).all().all()
    )
    assert window.loc[hour < 12, "spend"].sum() > 0

    new_budget = float(
        injected.campaigns.loc[injected.campaigns["campaign_id"] == TARGET, "daily_budget"].iloc[0]
    )
    base_budget = float(
        base_world.campaigns.loc[
            base_world.campaigns["campaign_id"] == TARGET, "daily_budget"
        ].iloc[0]
    )
    assert new_budget < base_budget

    daily = injected.ad_metrics_daily
    daily_spend = (
        daily[
            (daily["campaign_id"] == TARGET)
            & (daily["date"] >= WINDOW_START)
            & (daily["date"] < WINDOW_END)
        ]
        .groupby("date")["spend"]
        .sum()
    )
    # T1.5: el presupuesto es el máximo gasto diario previo al tope; ningún día lo supera.
    assert (daily_spend <= new_budget + 1e-9).all()
    assert np.isclose(daily_spend.max(), new_budget)


def test_incompatible_channel_never_sampled(base_world):
    """Con `budget_cap` y `cpc_increase`, ninguna muestra cae en `email`."""
    channels = base_world.campaigns.set_index("campaign_id")["channel"]
    rng = np.random.default_rng(0)
    for root_cause in (RootCause.budget_cap, RootCause.cpc_increase):
        for _ in range(500):
            spec = sample_anomaly(root_cause, rng, base_world)
            assert channels[spec.campaign_id] != Channel.email

    with pytest.raises(ValueError):
        sample_anomaly(RootCause.budget_cap, rng, base_world, campaign_id="cmp_14")


def test_magnitudes_within_ranges_and_subtle_share(base_world):
    """Las magnitudes de `cvr_drop` caen en el rango normal o sutil del YAML; ~20 % son sutiles."""
    ranges = load_ranges()
    assert "cvr_drop" in ranges
    normal_low, normal_high = ranges["cvr_drop"]["normal"]
    subtle_low, subtle_high = ranges["cvr_drop"]["subtle"]

    rng = np.random.default_rng(0)
    subtle_count = 0
    for _ in range(1000):
        magnitude = sample_anomaly(RootCause.cvr_drop, rng, base_world).magnitude
        in_subtle = subtle_low <= magnitude <= subtle_high
        assert in_subtle or normal_low <= magnitude <= normal_high
        subtle_count += in_subtle

    assert 0.15 <= subtle_count / 1000 <= 0.25


def test_two_anomalies_same_campaign(base_world):
    """`tracking_loss` y `cpc_increase` sobre `cmp_06` dejan las dos firmas presentes."""
    injected = inject(
        base_world,
        [
            _window_spec(RootCause.tracking_loss, TARGET, 0.6),
            _window_spec(RootCause.cpc_increase, TARGET, 0.5),
        ],
    )

    cpc_ratio = _cpc(injected, [TARGET], WINDOW_START, WINDOW_END) / _cpc(
        injected, [TARGET], PREVIOUS_START, PREVIOUS_END
    )
    assert 1.35 <= cpc_ratio <= 1.65

    conversions_ratio = _daily_sum(
        injected, "conversions", META_IDS, WINDOW_START, WINDOW_END
    ) / _daily_sum(base_world, "conversions", META_IDS, WINDOW_START, WINDOW_END)
    assert 0.35 <= conversions_ratio <= 0.45


def test_inject_rejects_more_than_two(base_world):
    """Tres specs con causas distintas lanzan `ValueError`."""
    specs = [
        _window_spec(RootCause.cvr_drop, "cmp_06", 0.5),
        _window_spec(RootCause.cpc_increase, "cmp_07", 0.5),
        _window_spec(RootCause.creative_fatigue, "cmp_08", 0.5),
    ]
    with pytest.raises(ValueError):
        inject(base_world, specs)


def test_inject_does_not_mutate_input():
    """`inject` no modifica el mundo de entrada."""
    world = generate_base_world(SEED)
    reference = generate_base_world(SEED)
    inject(world, [_window_spec(RootCause.cvr_drop, TARGET, 0.5)])
    _assert_worlds_equal(world, reference)


def test_injection_is_deterministic(base_world):
    """Misma semilla y mismos specs dan el mismo mundo, y la inyección cambia algo de verdad."""
    specs = [_window_spec(RootCause.cvr_drop, TARGET, 0.5)]
    first = inject(base_world, specs)
    second = inject(base_world, specs)
    _assert_worlds_equal(first, second)
    # Sin esta comprobación, un `inject` que no hiciera nada también pasaría el test.
    assert not first.ad_metrics_daily["conversions"].equals(
        base_world.ad_metrics_daily["conversions"]
    )


def test_creative_fatigue_keeps_email_fixed_cost():
    """En email el gasto es coste fijo: `creative_fatigue` baja clics pero no el gasto diario."""
    base = generate_base_world(7)
    email_id = "cmp_14"
    injected = inject(base, [_window_spec(RootCause.creative_fatigue, email_id, 0.4)])

    base_spend = base.ad_metrics_daily.loc[
        base.ad_metrics_daily["campaign_id"] == email_id, ["date", "spend"]
    ].reset_index(drop=True)
    new_spend = injected.ad_metrics_daily.loc[
        injected.ad_metrics_daily["campaign_id"] == email_id, ["date", "spend"]
    ].reset_index(drop=True)
    pd.testing.assert_frame_equal(new_spend, base_spend)

    assert _daily_sum(injected, "clicks", [email_id], WINDOW_START, WINDOW_END) < _daily_sum(
        base, "clicks", [email_id], WINDOW_START, WINDOW_END
    )


def test_budget_cap_rejects_cap_hour_out_of_range(base_world):
    """`cap_hour` fuera de 1-23 (0 o 24) lanza `ValueError`."""
    for cap_hour in (0, 24):
        spec = _window_spec(RootCause.budget_cap, TARGET, 0.0, cap_hour=cap_hour)
        with pytest.raises(ValueError):
            inject(base_world, [spec])


def test_budget_cap_only_zeroes_after_cap(base_world):
    """Antes del tope las filas no cambian; desde el tope todo vale 0 y el presupuesto es el
    gasto previo al tope de cada día."""
    cap_hour = 14
    injected = inject(
        base_world, [_window_spec(RootCause.budget_cap, TARGET, 0.0, cap_hour=cap_hour)]
    )

    def window_rows(world: World) -> pd.DataFrame:
        hourly = world.ad_metrics_hourly
        mask = (
            (hourly["campaign_id"] == TARGET)
            & (hourly["ts"].dt.date >= WINDOW_START)
            & (hourly["ts"].dt.date < WINDOW_END)
        )
        return hourly.loc[mask].sort_values(["ts", "device"]).reset_index(drop=True)

    new_rows = window_rows(injected)
    old_rows = window_rows(base_world)
    hour = new_rows["ts"].dt.hour
    before = hour < cap_hour
    metric_columns = ["spend", "impressions", "clicks", "conversions", "conversion_value"]

    pd.testing.assert_frame_equal(
        new_rows.loc[before].reset_index(drop=True),
        old_rows.loc[before].reset_index(drop=True),
    )
    assert (new_rows.loc[~before, metric_columns] == 0).all().all()

    new_budget = float(
        injected.campaigns.loc[injected.campaigns["campaign_id"] == TARGET, "daily_budget"].iloc[0]
    )
    # El gasto previo al tope de cada día (en el mundo inyectado) es el nuevo presupuesto.
    pre_cap = new_rows.loc[before].copy()
    pre_cap["date"] = pre_cap["ts"].dt.date
    daily_pre_cap_spend = pre_cap.groupby("date")["spend"].sum()
    # Un solo presupuesto diario: el máximo gasto previo al tope de la ventana (nunca se supera).
    assert np.isclose(new_budget, daily_pre_cap_spend.max())
    assert (daily_pre_cap_spend <= new_budget + 1e-9).all()

    # El ingreso de tienda del canal sale de las ventas reales por el multiplicador.
    shop = injected.shop_orders_daily
    meta_shop = shop[
        (shop["channel"] == "meta") & (shop["date"] >= WINDOW_START) & (shop["date"] < WINDOW_END)
    ].set_index("date")
    campaign_channel = base_world.campaigns.set_index("campaign_id")["channel"]
    daily = injected.ad_metrics_daily.assign(
        channel=lambda frame: frame["campaign_id"].map(campaign_channel)
    )
    meta_daily = daily[
        (daily["channel"] == "meta")
        & (daily["date"] >= WINDOW_START)
        & (daily["date"] < WINDOW_END)
    ]
    true_value = meta_daily.groupby("date")["true_conversion_value"].sum()
    expected_revenue = true_value * meta_shop["shop_multiplier"]
    assert (meta_shop["revenue"] - expected_revenue).abs().max() <= 1.0
