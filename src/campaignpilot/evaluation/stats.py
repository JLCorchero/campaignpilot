"""Estadística pareada por bootstrap de percentiles para el benchmark (T5.5b)."""

import math
import random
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
    if not sorted_values:
        raise ValueError("sorted_values no puede estar vacío")
    if math.isnan(q) or not (0.0 <= q <= 1.0):
        raise ValueError("q debe estar en el intervalo [0, 1]")

    n = len(sorted_values)
    pos = q * (n - 1)
    i = math.floor(pos)
    if i >= n - 1:
        return float(sorted_values[-1])
    frac = pos - i
    return float(sorted_values[i] + (sorted_values[i + 1] - sorted_values[i]) * frac)


def paired_bootstrap(
    a: Mapping[str, bool],
    b: Mapping[str, bool],
    *,
    n_resamples: int = 10_000,
    seed: int = 20261212,
) -> DiffCI:
    """Calcula la diferencia de medias pareada y su IC95 por bootstrap de percentiles."""
    if n_resamples <= 0:
        raise ValueError("n_resamples debe ser positivo")
    if not a or set(a.keys()) != set(b.keys()):
        raise ValueError("a y b deben no estar vacíos y tener exactamente las mismas claves")

    keys = sorted(a.keys())
    n = len(keys)
    deltas = [int(a[key]) - int(b[key]) for key in keys]
    diff_count = sum(deltas)
    diff = diff_count / n

    rng = random.Random(seed)
    resample_diffs = [
        sum(deltas[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_resamples)
    ]
    resample_diffs.sort()

    lo = quantile_linear(resample_diffs, 0.025)
    hi = quantile_linear(resample_diffs, 0.975)
    return DiffCI(
        diff=diff,
        lo=lo,
        hi=hi,
        n=n,
        n_resamples=n_resamples,
        seed=seed,
        diff_count=diff_count,
    )
