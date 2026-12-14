"""Pruebas unitarias para el bootstrap pareado y cuantiles lineales (T5.5b, Entrega 1: rojo)."""

import pytest
from pydantic import ValidationError

from campaignpilot.evaluation.stats import DiffCI, paired_bootstrap, quantile_linear


@pytest.mark.parametrize(
    ("values", "q", "expected"),
    [
        ([0.0, 10.0], 0.025, 0.25),
        ([0.0, 10.0], 0.975, 9.75),
        ([3.0], 0.0, 3.0),
        ([3.0], 0.5, 3.0),
        ([3.0], 1.0, 3.0),
        ([1.5, 4.0, 9.25], 0.0, 1.5),
        ([1.5, 4.0, 9.25], 1.0, 9.25),
    ],
)
def test_quantile_linear_valid_cases(values: list[float], q: float, expected: float) -> None:
    """CA-1: interpolación lineal exacta en extremos y cuantiles intermedios."""
    assert quantile_linear(values, q) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("values", "q"),
    [
        ([], 0.5),
        ([1.0, 2.0], -0.01),
        ([1.0, 2.0], 1.01),
    ],
)
def test_quantile_linear_invalid_inputs_raise(values: list[float], q: float) -> None:
    """CA-1: secuencia vacía o cuantil fuera de [0, 1] lanzan ValueError."""
    with pytest.raises(ValueError):
        quantile_linear(values, q)


def test_paired_bootstrap_reproducible_and_sensitive_to_seed() -> None:
    """CA-2: misma semilla da el mismo DiffCI; distinta semilla cambia el IC con datos variables."""
    # Con n pequeño las medias remuestreadas caen en una rejilla de 1/n y dos semillas pueden
    # dar los mismos cuantiles. Con n = 70 y 28 discordantes, la rejilla es fina (1/70).
    a: dict[str, bool] = {}
    b: dict[str, bool] = {}
    for i in range(70):
        key = f"sc_{300 + i}"
        if i < 28:
            a[key], b[key] = True, True
        elif i < 49:
            a[key], b[key] = True, False
        elif i < 56:
            a[key], b[key] = False, True
        else:
            a[key], b[key] = False, False

    res_same_1 = paired_bootstrap(a, b, n_resamples=1_000, seed=20261212)
    res_same_2 = paired_bootstrap(a, b, n_resamples=1_000, seed=20261212)
    res_other = paired_bootstrap(a, b, n_resamples=1_000, seed=99)

    assert res_same_1 == res_same_2
    assert res_same_1.diff == res_other.diff
    assert res_same_1.diff_count == res_other.diff_count
    assert (res_same_1.lo, res_same_1.hi) != (res_other.lo, res_other.hi)


def test_paired_bootstrap_deterministic_extremes() -> None:
    """CA-2: casos deterministas con a == b y con a todo True frente a b todo False."""
    equal_a = {f"sc_{i}": (i % 2 == 0) for i in range(6)}
    equal_b = dict(equal_a)
    res_eq = paired_bootstrap(equal_a, equal_b, n_resamples=500, seed=42)
    assert res_eq.diff == 0.0
    assert res_eq.lo == 0.0
    assert res_eq.hi == 0.0
    assert res_eq.diff_count == 0
    assert res_eq.n == 6
    assert res_eq.n_resamples == 500
    assert res_eq.seed == 42

    all_true = {f"sc_{i}": True for i in range(5)}
    all_false = {f"sc_{i}": False for i in range(5)}
    res_one = paired_bootstrap(all_true, all_false, n_resamples=500, seed=42)
    assert res_one.diff == 1.0
    assert res_one.lo == 1.0
    assert res_one.hi == 1.0
    assert res_one.diff_count == 5


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ({}, {}),
        ({"sc_301": True}, {"sc_301": True, "sc_302": False}),
        ({"sc_301": True, "sc_302": False}, {"sc_301": True}),
        ({"sc_301": True}, {"sc_302": False}),
    ],
)
def test_paired_bootstrap_invalid_keys_raise(a: dict[str, bool], b: dict[str, bool]) -> None:
    """CA-2: diccionarios vacíos o con claves distintas lanzan ValueError."""
    with pytest.raises(ValueError):
        paired_bootstrap(a, b, n_resamples=200, seed=1)


def test_paired_bootstrap_adr_power_with_70_scenarios() -> None:
    """CA-2: con n=70 (49 vs 35, 21 y 7 discordantes), el IC95 refleja la potencia del ADR."""
    a: dict[str, bool] = {}
    b: dict[str, bool] = {}
    for i in range(70):
        key = f"sc_{300 + i}"
        if i < 28:
            a[key], b[key] = True, True
        elif i < 49:
            a[key], b[key] = True, False
        elif i < 56:
            a[key], b[key] = False, True
        else:
            a[key], b[key] = False, False

    res = paired_bootstrap(a, b, n_resamples=10_000, seed=20261212)
    assert res.n == 70
    assert res.n_resamples == 10_000
    assert res.seed == 20261212
    assert res.diff_count == 14
    assert res.diff == pytest.approx(0.2)
    assert res.lo < res.diff < res.hi
    assert 0.12 <= res.hi - res.lo <= 0.32


def test_diff_ci_is_frozen() -> None:
    """DiffCI es inmutable (frozen=True)."""
    ci = DiffCI(
        diff=0.2,
        lo=0.05,
        hi=0.35,
        n=70,
        n_resamples=10_000,
        seed=20261212,
        diff_count=14,
    )
    with pytest.raises(ValidationError):
        ci.diff = 0.0  # type: ignore[misc]
