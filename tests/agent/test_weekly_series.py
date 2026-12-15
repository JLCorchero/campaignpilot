"""Tests de `get_weekly_series` y `catalog.parse_week_range` (T6.3)."""

import re

import pytest
from pydantic import ValidationError

from campaignpilot.agent.catalog import (
    AUX_METRICS,
    DERIVATIONS,
    parse_period,
    parse_week_range,
)
from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.tools import (
    GetMetricsArgs,
    GetWeeklySeriesArgs,
    ToolError,
    get_metrics,
    get_weekly_series,
)
from campaignpilot.generator.world import generate_base_world
from campaignpilot.store import load_world

SEED = 7
_SIMPLE_WEEK_RE = re.compile(r"^\d{4}-W\d{2}$", re.ASCII)


@pytest.fixture(scope="module")
def base_world():
    """Mundo determinista compartido para pruebas de serie semanal."""
    return generate_base_world(SEED)


@pytest.fixture
def loaded_conn(base_world):
    """Conexión DuckDB en memoria con las tablas públicas, cerrada tras cada test."""
    conn = load_world(base_world)
    try:
        yield conn
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("weeks", "expected_weeks"),
    [
        ("2026-W47..2026-W48", ("2026-W47", "2026-W48")),
        (
            "2026-W41..2026-W48",
            (
                "2026-W41",
                "2026-W42",
                "2026-W43",
                "2026-W44",
                "2026-W45",
                "2026-W46",
                "2026-W47",
                "2026-W48",
            ),
        ),
    ],
)
def test_ca1_numero_de_semanas_validas_con_variacion_real(
    loaded_conn, weeks: str, expected_weeks: tuple[str, ...]
) -> None:
    """CA-1: 2 y 8 semanas se aceptan y producen valores reales coherentes con `get_metrics`."""
    ledger = EvidenceLedger()
    result = get_weekly_series(
        loaded_conn,
        ledger,
        GetWeeklySeriesArgs(entity="all", metrics=["spend"], weeks=weeks),
    )
    assert [point.week for point in result.series] == list(expected_weeks)
    values = [point.value.value for point in result.series]
    assert len(set(values)) > 1, "Los datos semanales deben tener variación real"

    ref_ledger = EvidenceLedger()
    for point in result.series:
        single = get_metrics(
            loaded_conn,
            ref_ledger,
            GetMetricsArgs(entity="all", period=point.week, metrics=["spend"]),
        )
        assert point.value.value == pytest.approx(single.metrics[0].value.value, rel=1e-9, abs=1e-9)


@pytest.mark.parametrize(
    "bad_weeks",
    [
        "2026-W48..2026-W48",
        "2026-W40..2026-W48",
        "2026-W48..2026-W47",
        "2026-W48",
        "2026-W47/2026-W48",
        "2026-11-16..2026-11-29",
    ],
)
def test_ca1_numero_de_semanas_invalidas_da_tool_error(loaded_conn, bad_weeks: str) -> None:
    """CA-1 (frontera negativa): 1 semana, 9 semanas, rango invertido o formato inválido fallan."""
    ledger = EvidenceLedger()
    with pytest.raises(ToolError):
        get_weekly_series(
            loaded_conn,
            ledger,
            GetWeeklySeriesArgs(entity="all", metrics=["spend"], weeks=bad_weeks),
        )
    assert ledger.entries() == ()


@pytest.mark.parametrize(
    ("week_range", "expected"),
    [
        ("2025-W52..2026-W02", ("2025-W52", "2026-W01", "2026-W02")),
        (
            "2025-W51..2026-W03",
            ("2025-W51", "2025-W52", "2026-W01", "2026-W02", "2026-W03"),
        ),
        ("2026-W52..2027-W01", ("2026-W52", "2026-W53", "2027-W01")),
        ("2026-W52..2026-W53", ("2026-W52", "2026-W53")),
    ],
)
def test_ca2_calendario_iso_cruce_de_ano_y_53_semanas(
    week_range: str, expected: tuple[str, ...]
) -> None:
    """CA-2: `parse_week_range` resuelve cruces de año y años ISO de 53 semanas sin datos."""
    assert parse_week_range(week_range) == expected


@pytest.mark.parametrize(
    "bad_range",
    [
        "2025-W52..2025-W53",
        "2025-W53..2026-W01",
        "\u0662\u0660\u0662\u0666-W\u0664\u0667..\u0662\u0660\u0662\u0666-W\u0664\u0668",
        "2026-W48..2026-W48",
        "2026-W40..2026-W48",
        "2026-W48..2026-W47",
        "2026-w47..2026-w48",
    ],
)
def test_ca2_calendario_iso_rechaza_semanas_inexistentes_y_no_ascii(bad_range: str) -> None:
    """CA-2 (negativos): semana 53 inexistente, dígitos no ASCII y rangos fuera de 2..8."""
    with pytest.raises(ValueError):
        parse_week_range(bad_range)


def test_ca2_parse_period_no_acepta_rangos_de_semanas() -> None:
    """CA-2: `parse_period` permanece intacto y sigue rechazando rangos de semanas."""
    with pytest.raises(ValueError):
        parse_period("2026-W47..2026-W48")


def test_ca3_atomicidad_rango_parcialmente_fuera_de_datos(loaded_conn) -> None:
    """CA-3: un rango con la última semana sin datos da `ToolError` y 0 evidencias nuevas."""
    ledger = EvidenceLedger()
    get_metrics(
        loaded_conn, ledger, GetMetricsArgs(entity="all", period="2026-W48", metrics=["spend"])
    )
    before = ledger.entries()
    with pytest.raises(ToolError):
        get_weekly_series(
            loaded_conn,
            ledger,
            GetWeeklySeriesArgs(
                entity="all", metrics=["spend", "clicks"], weeks="2026-W47..2026-W49"
            ),
        )
    assert ledger.entries() == before


def test_ca3_atomicidad_fallo_en_semana_posterior_por_denominador_cero(loaded_conn) -> None:
    """CA-3: si una semana o métrica posterior falla por denominador cero, no registra nada."""
    loaded_conn.execute(
        "UPDATE ad_metrics_daily SET clicks = 0 WHERE date >= ? AND date < ?",
        ["2026-11-23", "2026-11-30"],
    )
    ledger = EvidenceLedger()
    with pytest.raises(ToolError):
        get_weekly_series(
            loaded_conn,
            ledger,
            GetWeeklySeriesArgs(entity="all", metrics=["spend", "cpc"], weeks="2026-W47..2026-W48"),
        )
    assert ledger.entries() == ()


@pytest.mark.parametrize(
    "bad_metrics",
    [
        [],
        ["spend", "clicks", "impressions", "ctr", "cpc"],
        ["spend", "spend"],
        ["budget_exhausted_hour"],
        *([metric] for metric in sorted(AUX_METRICS)),
        *([f"spend.{deriv}"] for deriv in ("delta_abs", "delta_pct", "share")),
        *([f"cpa.{deriv}"] for deriv in sorted(DERIVATIONS - {"share"})),
        ["desconocida"],
    ],
)
def test_ca4_metricas_invalidas_rechazadas(loaded_conn, bad_metrics: list[str]) -> None:
    """CA-4: vacías, >4, duplicadas, AUX_METRICS, derivadas y `budget_exhausted_hour` fallan."""
    ledger = EvidenceLedger()
    with pytest.raises((ValidationError, ToolError)):
        args = GetWeeklySeriesArgs(entity="all", metrics=bad_metrics, weeks="2026-W47..2026-W48")
        get_weekly_series(loaded_conn, ledger, args)
    assert ledger.entries() == ()


@pytest.mark.parametrize(
    ("entity", "metrics", "weeks"),
    [
        ("all|channel=meta", ["spend", "cpc"], "2026-W47..2026-W48"),
        ("meta|device=mobile", ["ctr", "cvr"], "2026-W47..2026-W48"),
        ("all|weekday=mon", ["conversions"], "2026-W47..2026-W48"),
        ("meta|campaign=cmp_06", ["clicks"], "2026-W47..2026-W48"),
        ("all|hour=10", ["spend"], "2026-W45..2026-W48"),
    ],
)
def test_ca5_cortes_validos_funcionan(
    loaded_conn, entity: str, metrics: list[str], weeks: str
) -> None:
    """CA-5: los cortes canónicos funcionan como en `get_metrics`, incluido `|hour=HH` reciente."""
    ledger = EvidenceLedger()
    result = get_weekly_series(
        loaded_conn,
        ledger,
        GetWeeklySeriesArgs(entity=entity, metrics=metrics, weeks=weeks),
    )
    expected_weeks = parse_week_range(weeks)
    assert len(expected_weeks) >= 2
    assert len(result.series) == len(expected_weeks) * len(metrics)
    for point in result.series:
        ev = ledger.get(point.value.evidence_id)
        assert ev.entity == entity


@pytest.mark.parametrize(
    ("entity", "metrics", "weeks"),
    [
        ("all|hour=10", ["spend"], "2026-W44..2026-W45"),
        ("cmp_06", ["revenue"], "2026-W47..2026-W48"),
        ("meta|device=mobile", ["shop_orders"], "2026-W47..2026-W48"),
        ("entidad_invalida", ["spend"], "2026-W47..2026-W48"),
    ],
)
def test_ca5_cortes_invalidos_o_fuera_de_rango_horario_dan_tool_error(
    loaded_conn, entity: str, metrics: list[str], weeks: str
) -> None:
    """CA-5 (negativos): `|hour=HH` previo a las 4 últimas semanas o corte inválido falla."""
    ledger = EvidenceLedger()
    with pytest.raises(ToolError):
        get_weekly_series(
            loaded_conn,
            ledger,
            GetWeeklySeriesArgs(entity=entity, metrics=metrics, weeks=weeks),
        )
    assert ledger.entries() == ()


def test_ca6_evidencias_simples_exactas_y_tope_32(loaded_conn) -> None:
    """CA-6: `semanas x métricas` evidencias (hasta 32), con periodo simple `YYYY-Www`."""
    ledger = EvidenceLedger()
    metrics = ["spend", "clicks", "ctr", "cpa"]
    weeks = "2026-W41..2026-W48"
    result = get_weekly_series(
        loaded_conn,
        ledger,
        GetWeeklySeriesArgs(entity="meta", metrics=metrics, weeks=weeks),
    )
    assert len(result.series) == 32
    entries = ledger.entries()
    assert len(entries) == 32
    seen_ids: set[str] = set()
    for point in result.series:
        assert ".." not in point.week
        assert _SIMPLE_WEEK_RE.fullmatch(point.week) is not None
        assert point.value.evidence_id not in seen_ids
        seen_ids.add(point.value.evidence_id)
        ev = ledger.get(point.value.evidence_id)
        assert ".." not in ev.period
        assert _SIMPLE_WEEK_RE.fullmatch(ev.period) is not None
        assert (ev.metric, ev.entity, ev.period) == (point.metric, "meta", point.week)
        assert ev.value == pytest.approx(point.value.value, rel=1e-9, abs=1e-9)
