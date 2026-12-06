"""Tests del catálogo del agente (T3.1, CA-1 a CA-4).

Notación: cada docstring empieza con el número de criterio y de test (p. ej. «CA-2.1»).
"""

from datetime import date

import pytest

from campaignpilot.agent.catalog import (
    ADDITIVE_METRICS,
    AUX_METRICS,
    BASE_METRICS,
    DERIVATIONS,
    EntityRef,
    parse_entity,
    parse_period,
    unit_for,
)
from campaignpilot.generator.labels import METRIC_UNITS

# --- CA-1: vocabulario compartido con el generador -------------------------------------


def test_ca_1_1_base_metrics_es_igual_a_metric_units() -> None:
    """CA-1.1: `BASE_METRICS` coincide exactamente con `labels.METRIC_UNITS`."""
    assert BASE_METRICS == METRIC_UNITS


def test_ca_1_2_aux_metrics_fija_sus_unidades_y_no_se_solapa() -> None:
    """CA-1.2: las auxiliares son exactamente las cinco de la fase y no repiten base."""
    assert AUX_METRICS == {
        "daily_budget": "EUR",
        "avg_daily_spend": "EUR",
        "aov": "EUR",
        "tracking_ratio": "ratio",
        "budget_share": "ratio",
    }
    assert set(AUX_METRICS).isdisjoint(METRIC_UNITS)


@pytest.mark.parametrize(
    ("metric", "unit"),
    [
        ("cpa", "EUR"),
        ("ctr", "ratio"),
        ("budget_exhausted_hour", "hour"),
        ("daily_budget", "EUR"),
        ("tracking_ratio", "ratio"),
        ("budget_share", "ratio"),
    ],
)
def test_ca_1_3_unit_for_devuelve_la_unidad_de_base_y_auxiliares(metric: str, unit: str) -> None:
    """CA-1.3: `unit_for` resuelve métricas base y auxiliares con su unidad."""
    assert unit_for(metric) == unit


@pytest.mark.parametrize("metric", ["foo", "cpa_", "", "CPA", "budget_exhausted_hours"])
def test_ca_1_4_unit_for_rechaza_metricas_desconocidas(metric: str) -> None:
    """CA-1.4 (negativo): una métrica fuera del catálogo lanza `ValueError`."""
    with pytest.raises(ValueError):
        unit_for(metric)


# --- CA-2: derivadas y unidades ---------------------------------------------------------


@pytest.mark.parametrize(
    ("metric", "unit"),
    [
        ("cpa.delta_abs", "EUR"),
        ("ctr.delta_abs", "ratio"),
        ("cpa.delta_pct", "ratio"),
        ("cpa.contrib_cpc", "EUR"),
        ("cpa.contrib_cvr", "EUR"),
        ("roas.contrib_cvr", "ratio"),
        ("roas.contrib_aov", "ratio"),
        ("aov.contrib_aov", "EUR"),
        ("tracking_ratio.delta_pct", "ratio"),
        ("spend.share", "ratio"),
        ("conversions.share", "ratio"),
        ("conversion_value.share", "ratio"),
    ],
)
def test_ca_2_1_derivadas_tienen_la_unidad_de_la_convencion(metric: str, unit: str) -> None:
    """CA-2.1: `delta_abs` usa la unidad de la base; `delta_pct` y `share` son ratio;
    `contrib_*` usa la unidad de la métrica descompuesta (no la del factor)."""
    assert unit_for(metric) == unit


@pytest.mark.parametrize("metric", ["roas.share", "cpa.share", "ctr.share", "cvr.share"])
def test_ca_2_2_share_sobre_ratio_se_rechaza(metric: str) -> None:
    """CA-2.2 (negativo): `share` solo existe para métricas aditivas."""
    with pytest.raises(ValueError):
        unit_for(metric)


@pytest.mark.parametrize(
    "metric",
    [
        "cpa.delta_pct.delta_abs",
        "cpa.delta_abs.delta_pct",
        "spend.share.delta_abs",
        "tracking_ratio.delta_pct.delta_abs",
        "cpa.median",
    ],
)
def test_ca_2_3_derivadas_encadenadas_o_desconocidas_se_rechazan(metric: str) -> None:
    """CA-2.3 (negativo): como mucho una derivada, y solo de las cerradas."""
    with pytest.raises(ValueError):
        unit_for(metric)


def test_ca_2_4_derivadas_y_aditivas_son_las_cerradas_de_la_fase() -> None:
    """CA-2.4: el conjunto de derivadas y de métricas aditivas está fijado."""
    expected_derivations = frozenset(
        {"delta_abs", "delta_pct", "contrib_cpc", "contrib_cvr", "contrib_aov", "share"}
    )
    expected_additive = frozenset(
        {"spend", "impressions", "clicks", "conversions", "conversion_value"}
    )
    assert expected_derivations == DERIVATIONS
    assert expected_additive == ADDITIVE_METRICS


# --- CA-3 (parte de catálogo): entidades canónicas --------------------------------------


@pytest.mark.parametrize(
    ("entity", "expected"),
    [
        ("cmp_07", EntityRef(base="cmp_07", dim=None, value=None)),
        ("meta", EntityRef(base="meta", dim=None, value=None)),
        ("google_search", EntityRef(base="google_search", dim=None, value=None)),
        ("all", EntityRef(base="all", dim=None, value=None)),
        ("meta|hour=14", EntityRef(base="meta", dim="hour", value="14")),
        ("all|hour=00", EntityRef(base="all", dim="hour", value="00")),
        ("all|hour=23", EntityRef(base="all", dim="hour", value="23")),
        ("all|channel=meta", EntityRef(base="all", dim="channel", value="meta")),
        ("all|device=mobile", EntityRef(base="all", dim="device", value="mobile")),
        ("all|weekday=sun", EntityRef(base="all", dim="weekday", value="sun")),
        ("all|campaign=cmp_07", EntityRef(base="all", dim="campaign", value="cmp_07")),
        ("cmp_07|weekday=mon", EntityRef(base="cmp_07", dim="weekday", value="mon")),
    ],
)
def test_ca_3_1_entidades_canonicas_se_aceptan(entity: str, expected: EntityRef) -> None:
    """CA-3.1: entidades planas y con un único corte canónico se parsean sin cambios."""
    assert parse_entity(entity) == expected


@pytest.mark.parametrize(
    "entity",
    [
        "meta|hour=25",
        "meta|hour=4",
        "meta|hour=-1",
        "all|hour=24",
        "cmp_07|color=red",
        "meta|cohort=1",
        "all|device=tablet",
        "all|weekday=Mon",
        "all|channel=",
        "Meta|hour=14",
        "meta|hour=14|device=mobile",
        "|hour=14",
        "meta|",
        "",
    ],
)
def test_ca_3_2_entidades_mal_formadas_se_rechazan(entity: str) -> None:
    """CA-3.2 (negativo y de borde): horas fuera de rango o de un dígito, dimensiones no
    previstas, dos cortes, mayúsculas y cortes vacíos lanzan `ValueError`."""
    with pytest.raises(ValueError):
        parse_entity(entity)


# --- CA-4: periodos y comparaciones -----------------------------------------------------


def test_ca_4_1_comparacion_semanal_devuelve_ambas_semanas_lunes_domingo() -> None:
    """CA-4.1: `2026-W48/2026-W47` da W48 y, como referencia, W47 (lunes a domingo)."""
    ref = parse_period("2026-W48/2026-W47")
    assert ref.reference is not None
    assert ref.kind == "week"
    assert (ref.start, ref.end) == (date(2026, 11, 23), date(2026, 11, 29))
    assert ref.reference.kind == "week"
    assert (ref.reference.start, ref.reference.end) == (date(2026, 11, 16), date(2026, 11, 22))
    assert ref.reference.reference is None


def test_ca_4_2_semana_sola_no_tiene_referencia() -> None:
    """CA-4.2: una semana sin barra se parsea con `reference=None`."""
    ref = parse_period("2026-W48")
    assert ref.reference is None
    assert ref.kind == "week"
    assert (ref.start, ref.end) == (date(2026, 11, 23), date(2026, 11, 29))


def test_ca_4_3_dia_tiene_inicio_y_fin_iguales() -> None:
    """CA-4.3: un día ISO se parsea como periodo de un solo día."""
    ref = parse_period("2026-11-02")
    assert ref.kind == "day"
    assert ref.start == ref.end == date(2026, 11, 2)


def test_ca_4_4_rango_de_fechas_es_inclusivo() -> None:
    """CA-4.4: un rango `YYYY-MM-DD..YYYY-MM-DD` conserva ambos extremos."""
    ref = parse_period("2026-11-02..2026-11-08")
    assert ref.kind == "range"
    assert (ref.start, ref.end) == (date(2026, 11, 2), date(2026, 11, 8))


@pytest.mark.parametrize(
    "period",
    [
        "2026-W48x",
        "2026-W54",
        "2026-13-01",
        "2026-02-30",
        "W48",
        "48",
        "2026-W48/",
        "2026-W48/2026-W48x",
        "2026-W48/2026-W47/2026-W46",
        "2026-11-02..2026-11-01",
    ],
)
def test_ca_4_5_periodos_mal_formados_se_rechazan(period: str) -> None:
    """CA-4.5 (negativo y de borde): semanas y días inválidos, comparaciones de más de
    dos periodos, referencias mal formadas y rangos al revés lanzan `ValueError`."""
    with pytest.raises(ValueError):
        parse_period(period)
