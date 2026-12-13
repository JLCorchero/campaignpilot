"""Estadística pareada por bootstrap de percentiles para el benchmark (T5.5b)."""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict


class DiffCI(BaseModel):
    """Resultado de una comparación pareada con intervalo de confianza al 95 %."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    diff: float
    lo: float
    hi: float
    n: int
    n_resamples: int
    seed: int
    diff_count: int


def quantile_linear(sorted_values: Sequence[float], q: float) -> float:
    """Calcula el cuantil por interpolación lineal sobre una secuencia ordenada."""
    return -1.0


def paired_bootstrap(
    a: Mapping[str, bool],
    b: Mapping[str, bool],
    *,
    n_resamples: int = 10_000,
    seed: int = 20261212,
) -> DiffCI:
    """Calcula la diferencia de medias pareada y su IC95 por bootstrap de percentiles."""
    return DiffCI(
        diff=-1.0,
        lo=-1.0,
        hi=-1.0,
        n=0,
        n_resamples=0,
        seed=0,
        diff_count=0,
    )
