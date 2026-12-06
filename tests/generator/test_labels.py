"""Tests de T1.4: cálculo de hechos y orden de causas."""

from datetime import date

import pytest
from pydantic import ValidationError

from campaignpilot.contracts import Channel, RootCause
from campaignpilot.generator.anomalies import AnomalySpec, inject
from campaignpilot.generator.labels import (
    DEFAULT_LEVERS,
    FACT_METRICS,
    ExpectedFact,
    compute_expected_facts,
    rank_by_impact,
)
from campaignpilot.generator.world import CHANNEL_PARAMS, generate_base_world
from campaignpilot.store import load_world

SEED = 7
WINDOW_START = date(2026, 11, 23)
WINDOW_DAYS = 7
ANALYZED_START = date(2026, 11, 23)
PREVIOUS_START = date(2026, 11, 16)
ANALYZED_PERIOD = "2026-W48"


def _anomaly(
    root_cause: RootCause,
    campaign_id: str,
    magnitude: float,
    *,
    cap_hour: int | None = None,
) -> AnomalySpec:
    """Crea una anomalía de la semana analizada completa."""
    return AnomalySpec(
        root_cause=root_cause,
        campaign_id=campaign_id,
        magnitude=magnitude,
        start_day=WINDOW_START,
        duration_days=WINDOW_DAYS,
        cap_hour=cap_hour,
    )


def _fact_for(facts, metric: str, period: str = ANALYZED_PERIOD):
    """Obtiene el único hecho de una métrica y periodo y falla con una aserción clara."""
    selected = [fact for fact in facts if fact.metric == metric and fact.period == period]
    assert len(selected) == 1, (metric, period, selected)
    return selected[0]


def _sql_weekly_metric(world, metric: str, campaign_id: str, period: str) -> float:
    """Calcula en DuckDB una métrica semanal a partir de las filas diarias publicadas."""
    start = ANALYZED_START if period == "2026-W48" else PREVIOUS_START
    conn = load_world(world)
    try:
        row = conn.execute(
            "SELECT SUM(spend) / SUM(clicks) "
            "FROM ad_metrics_daily_by_campaign "
            "WHERE campaign_id = ? AND date >= ? AND date < ?",
            [campaign_id, start, date.fromordinal(start.toordinal() + 7)],
        ).fetchone()
    finally:
        conn.close()
    assert row is not None and row[0] is not None
    return float(row[0])


def test_facts_computed_from_data_not_params():
    """El CPC etiquetado coincide con SQL, no con el parámetro teórico del efecto."""
    base = generate_base_world(SEED)
    spec = _anomaly(RootCause.cpc_increase, "cmp_06", 0.08)
    world = inject(base, [spec])
    facts = compute_expected_facts(world, [spec])
    fact = _fact_for(facts, "cpc")

    actual = _sql_weekly_metric(world, "cpc", "cmp_06", ANALYZED_PERIOD)
    nominal = CHANNEL_PARAMS[Channel.meta].cpc * 1.08
    assert fact.value == pytest.approx(actual, rel=1e-9, abs=1e-9)
    # El parámetro teórico (CPC nominal del canal x 1,08) no coincide con el dato ruidoso.
    assert abs(fact.value - nominal) > 1e-6


def test_fact_metrics_cover_all_causes():
    assert set(FACT_METRICS) == set(RootCause)
    assert set(DEFAULT_LEVERS) == set(RootCause)


def test_shop_orders_fact_uses_channel_entity():
    base = generate_base_world(SEED)
    spec = _anomaly(RootCause.tracking_loss, "cmp_06", 0.6)
    facts = compute_expected_facts(inject(base, [spec]), [spec])
    fact = _fact_for(facts, "shop_orders")

    assert fact.entity == "meta"


def test_facts_carry_units_as_fractions():
    base = generate_base_world(SEED)
    spec = _anomaly(RootCause.cvr_drop, "cmp_06", 0.5)
    fact = _fact_for(compute_expected_facts(inject(base, [spec]), [spec]), "cvr")

    assert fact.unit == "ratio"
    assert 0 < fact.value < 1
    with pytest.raises(ValidationError):
        ExpectedFact(
            metric="cvr",
            entity="cmp_06",
            period=ANALYZED_PERIOD,
            value=0.04,
            unit="EUR",
        )


def test_rank_by_impact_orders_primary_first():
    base = generate_base_world(SEED)
    specs = [
        _anomaly(RootCause.budget_cap, "cmp_06", 0.0, cap_hour=10),
        _anomaly(RootCause.creative_fatigue, "cmp_06", 0.08),
    ]

    assert rank_by_impact(base, specs) == [RootCause.budget_cap, RootCause.creative_fatigue]


def test_rank_by_impact_counts_cpc_cost():
    base = generate_base_world(SEED)
    specs = [
        _anomaly(RootCause.cpc_increase, "cmp_06", 0.8),
        _anomaly(RootCause.cvr_drop, "cmp_07", 0.08),
    ]

    assert rank_by_impact(base, specs) == [RootCause.cpc_increase, RootCause.cvr_drop]


def test_budget_exhausted_hour_ignores_night_zeros():
    """Las horas nocturnas sin clics no cuentan: el tope de las 14:00 se detecta como 14."""
    base = generate_base_world(3)
    spec = AnomalySpec(
        root_cause=RootCause.budget_cap,
        campaign_id="cmp_07",
        magnitude=0.0,
        start_day=WINDOW_START,
        duration_days=WINDOW_DAYS,
        cap_hour=14,
    )
    facts = compute_expected_facts(inject(base, [spec]), [spec])
    fact = _fact_for(facts, "budget_exhausted_hour")

    assert fact.value == 14.0
