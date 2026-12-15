"""Catálogo de métricas, derivadas y convenciones de entidad y periodo del agente.

El vocabulario se escribe aquí y no se importa de `generator`: `agent/` no puede depender del
generador. Un test en `tests/agent/test_catalog.py` exige que `BASE_METRICS` sea igual a
`generator.labels.METRIC_UNITS`.
"""

import re
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict

from campaignpilot.contracts import Channel

BASE_METRICS: dict[str, str] = {
    "ctr": "ratio",
    "cpc": "EUR",
    "cvr": "ratio",
    "cpa": "EUR",
    "roas": "ratio",
    "spend": "EUR",
    "impressions": "count",
    "clicks": "count",
    "conversions": "count",
    "conversion_value": "EUR",
    "revenue": "EUR",
    "shop_orders": "count",
    "budget_exhausted_hour": "hour",
}
"""Métrica base → unidad. Debe ser igual a `generator.labels.METRIC_UNITS` (lo exige un test)."""

AUX_METRICS: dict[str, str] = {
    "daily_budget": "EUR",
    "avg_daily_spend": "EUR",
    "aov": "EUR",
    "tracking_ratio": "ratio",
    "budget_share": "ratio",
}
"""Métricas auxiliares de las herramientas. Nunca forman parte de la igualdad con `labels`."""

DERIVATIONS: frozenset[str] = frozenset(
    {"delta_abs", "delta_pct", "contrib_cpc", "contrib_cvr", "contrib_aov", "share"}
)
"""Derivadas cerradas del agente."""

ADDITIVE_METRICS: frozenset[str] = frozenset(
    {"spend", "impressions", "clicks", "conversions", "conversion_value"}
)
"""Métricas sobre las que se permite `share`."""

_CAMPAIGN_PATTERN = re.compile(r"cmp_\d{2}")
_WEEK_PATTERN = re.compile(r"(\d{4})-W(\d{2})")
_WEEK_RANGE_PATTERN = re.compile(r"(\d{4})-W(\d{2})\.\.(\d{4})-W(\d{2})", re.ASCII)
_DAY_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
_WEEKDAYS = frozenset({"mon", "tue", "wed", "thu", "fri", "sat", "sun"})
_HOURS = frozenset(f"{hour:02d}" for hour in range(24))
_DEVICES = frozenset({"mobile", "desktop"})
_CHANNELS = frozenset(channel.value for channel in Channel)
_CUT_VALUES: dict[str, frozenset[str]] = {
    "weekday": _WEEKDAYS,
    "hour": _HOURS,
    "device": _DEVICES,
    "channel": _CHANNELS,
}
_CUT_DIMS = frozenset({*_CUT_VALUES, "campaign"})


class EntityRef(BaseModel):
    """Entidad validada: base (campaña, canal o `all`) y corte opcional `dim=value`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    base: str
    dim: str | None
    value: str | None


class PeriodRef(BaseModel):
    """Periodo validado. Las semanas son lunes-domingo; `end` es el domingo (inclusive)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["week", "day", "range"]
    start: date
    end: date
    reference: "PeriodRef | None"


def unit_for(metric: str) -> str:
    """Devuelve la unidad de una métrica o derivada del catálogo.

    Reglas: `delta_abs`, `contrib_*` usan la unidad de la base; `delta_pct` y `share` son
    `ratio`; `share` solo existe para métricas aditivas. Como mucho una derivada.

    Lanza `ValueError` si la métrica, la derivada o la encadenación no son válidas.
    """
    base, *derivations = metric.split(".")
    if base in BASE_METRICS:
        base_unit = BASE_METRICS[base]
    elif base in AUX_METRICS:
        base_unit = AUX_METRICS[base]
    else:
        raise ValueError(f"Métrica desconocida: {metric}")
    if not derivations:
        return base_unit
    if len(derivations) > 1:
        raise ValueError(f"Solo se admite una derivada por métrica: {metric}")
    derivation = derivations[0]
    if derivation not in DERIVATIONS:
        raise ValueError(f"Derivada desconocida: {derivation}")
    if derivation == "delta_pct":
        return "ratio"
    if derivation == "share":
        if base not in ADDITIVE_METRICS:
            raise ValueError(f"`share` solo existe para métricas aditivas, no para {base}")
        return "ratio"
    return base_unit


def _is_valid_base(base: str) -> bool:
    """Indica si la base de una entidad es `all`, un canal o una campaña."""
    return base == "all" or base in _CHANNELS or _CAMPAIGN_PATTERN.fullmatch(base) is not None


def _is_valid_cut_value(dim: str, value: str) -> bool:
    """Indica si el valor de un corte pertenece a la forma canónica de su dimensión."""
    if dim == "campaign":
        return _CAMPAIGN_PATTERN.fullmatch(value) is not None
    return value in _CUT_VALUES[dim]


def parse_entity(entity: str) -> EntityRef:
    """Valida una entidad en forma canónica: `base` o `base|dim=valor` (un único corte).

    Lanza `ValueError` si la entidad está mal formada.
    """
    base, separator, cut = entity.partition("|")
    if not _is_valid_base(base):
        raise ValueError(f"Entidad mal formada: {entity}")
    if not separator:
        return EntityRef(base=base, dim=None, value=None)
    dim, equals, value = cut.partition("=")
    if not equals or dim not in _CUT_DIMS:
        raise ValueError(f"Corte desconocido en la entidad: {entity}")
    if not _is_valid_cut_value(dim, value):
        raise ValueError(f"Valor de corte inválido en la entidad: {entity}")
    return EntityRef(base=base, dim=dim, value=value)


def _parse_day(text: str) -> date:
    """Convierte `YYYY-MM-DD` en fecha y rechaza fechas inexistentes."""
    if _DAY_PATTERN.fullmatch(text) is None:
        raise ValueError(f"Fecha mal formada: {text}")
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise ValueError(f"Fecha inexistente: {text}") from error


def _parse_single_period(text: str) -> PeriodRef:
    """Valida un periodo sin comparación: semana ISO, día o rango de días."""
    week_match = _WEEK_PATTERN.fullmatch(text)
    if week_match is not None:
        year, week = (int(value) for value in week_match.groups())
        try:
            start = date.fromisocalendar(year, week, 1)
        except ValueError as error:
            raise ValueError(f"Semana ISO inválida: {text}") from error
        return PeriodRef(kind="week", start=start, end=start + timedelta(days=6), reference=None)
    if _DAY_PATTERN.fullmatch(text) is not None:
        day = _parse_day(text)
        return PeriodRef(kind="day", start=day, end=day, reference=None)
    if ".." in text:
        first, _, last = text.partition("..")
        start, end = _parse_day(first), _parse_day(last)
        if start > end:
            raise ValueError(f"El rango termina antes de empezar: {text}")
        return PeriodRef(kind="range", start=start, end=end, reference=None)
    raise ValueError(f"Periodo mal formado: {text}")


def parse_period(period: str) -> PeriodRef:
    """Valida un periodo `YYYY-Www`, `YYYY-MM-DD`, `A..B` o una comparación `actual/referencia`.

    La comparación exige que ambos lados tengan el mismo tipo. Lanza `ValueError` si el periodo
    está mal formado.
    """
    parts = period.split("/")
    if len(parts) > 2:
        raise ValueError(f"Una comparación admite solo un periodo de referencia: {period}")
    actual = _parse_single_period(parts[0])
    if len(parts) == 1:
        return actual
    reference = _parse_single_period(parts[1])
    if reference.kind != actual.kind:
        raise ValueError(f"Las dos partes de la comparación deben ser del mismo tipo: {period}")
    return PeriodRef(kind=actual.kind, start=actual.start, end=actual.end, reference=reference)


def parse_week_range(text: str) -> tuple[str, ...]:
    """Valida un rango `YYYY-Www..YYYY-Www` de 2 a 8 semanas y devuelve sus semanas ISO en orden."""
    match = _WEEK_RANGE_PATTERN.fullmatch(text)
    if match is None:
        raise ValueError(f"Rango de semanas mal formado: {text}")
    start_year, start_week, end_year, end_week = (int(group) for group in match.groups())
    try:
        start_date = date.fromisocalendar(start_year, start_week, 1)
        end_date = date.fromisocalendar(end_year, end_week, 1)
    except ValueError as error:
        raise ValueError(f"Semana ISO inválida en rango: {text}") from error
    if end_date <= start_date:
        raise ValueError(f"El rango debe incluir al menos 2 semanas en orden creciente: {text}")
    weeks_count = ((end_date - start_date).days // 7) + 1
    if not 2 <= weeks_count <= 8:
        raise ValueError(f"El rango debe cubrir entre 2 y 8 semanas: {text}")
    result: list[str] = []
    current = start_date
    for _ in range(weeks_count):
        iso = current.isocalendar()
        result.append(f"{iso.year:04d}-W{iso.week:02d}")
        current += timedelta(days=7)
    return tuple(result)
