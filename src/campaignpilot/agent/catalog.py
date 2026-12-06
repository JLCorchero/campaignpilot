"""Catálogo de métricas, derivadas y convenciones de entidad y periodo del agente.

STUB de la T3.1: las constantes están vacías y las funciones devuelven valores neutros.
Los tests de `tests/agent/test_catalog.py` deben fallar por aserción hasta la implementación.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

BASE_METRICS: dict[str, str] = {}
"""Métrica base → unidad. Debe ser igual a `generator.labels.METRIC_UNITS` (lo exige un test)."""

AUX_METRICS: dict[str, str] = {}
"""Métricas auxiliares de las herramientas. Nunca forman parte de la igualdad con `labels`."""

DERIVATIONS: frozenset[str] = frozenset()
"""Derivadas cerradas: `delta_abs`, `delta_pct`, `contrib_cpc`, `contrib_cvr`,
`contrib_aov` y `share`."""

ADDITIVE_METRICS: frozenset[str] = frozenset()
"""Métricas sobre las que se permite `share`."""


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
    """Devuelve la unidad de una métrica o derivada del catálogo (stub).

    Lanza `ValueError` si la métrica no pertenece al catálogo.
    """
    return "pendiente"


def parse_entity(entity: str) -> EntityRef:
    """Valida una entidad en forma canónica (stub).

    Lanza `ValueError` si la entidad está mal formada.
    """
    return EntityRef(base="", dim=None, value=None)


def parse_period(period: str) -> PeriodRef:
    """Valida un periodo o una comparación `<actual>/<referencia>` (stub).

    Lanza `ValueError` si el periodo está mal formado.
    """
    return PeriodRef(kind="week", start=date(1900, 1, 1), end=date(1900, 1, 1), reference=None)
