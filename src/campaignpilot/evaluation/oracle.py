"""Oráculo de verdad independiente sobre DuckDB para la evaluación (T5.5a1)."""

import math
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class OracleValue(BaseModel):
    """Resultado tipado de una consulta al oráculo independiente."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["ok", "no_catalogo", "no_disponible", "ambiguo"]
    value: float | None = None
    detalle: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check_value_consistency(self) -> Self:
        """Exige valor finito solo cuando el estado es `ok`."""
        if self.status == "ok":
            if self.value is None or not math.isfinite(self.value):
                raise ValueError("Con estado `ok`, `value` debe ser un número finito")
        elif self.value is not None:
            raise ValueError("Solo el estado `ok` admite un valor numérico")
        return self


def within_tolerance(value: float, truth_value: float) -> bool:
    """Comprueba si `value` está dentro de la tolerancia respecto a `truth_value`."""
    _ = (value, truth_value)
    return False


def truth(conn: object, metric: str, entity: str, period: str) -> OracleValue:
    """Calcula la verdad independiente de `(metric, entity, period)` sobre DuckDB."""
    _ = (conn, metric, entity, period)
    return OracleValue(status="no_disponible", value=None, detalle="Oráculo aún no implementado")
