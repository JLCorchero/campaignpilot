"""Reglas de decisión R1-R4 del benchmark (T5.5b)."""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from campaignpilot.evaluation.metrics import ScenarioScore
from campaignpilot.evaluation.stats import DiffCI

R1Label = Literal["A compensa", "C basta en este set"]
R2Label = Literal["A no inferior a B", "no se demuestra la no inferioridad de A"]
R3Label = Literal["compatible con no inferioridad", "refutada", "no concluyente"]

R1_CHECK_NAMES: tuple[str, str, str, str] = (
    "diferencia_minima",
    "ic_lo_positivo",
    "guarda_healthy",
    "guarda_subtotal",
)


class R1Verdict(BaseModel):
    """Veredicto y comprobaciones individuales de la regla R1."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    verdict: R1Label
    checks: dict[str, bool]
    diff_count: int
    n: int
    ci_lo: float
    healthy_fail_a: int
    healthy_fail_c: int
    subtotal_ci_lo: float


class R1Evaluation(BaseModel):
    """Evaluación completa de R1 sobre puntuaciones pareadas de A y C."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decision: R1Verdict
    overall_ci: DiffCI
    subtotal_ci: DiffCI


class R2Evaluation(BaseModel):
    """Evaluación completa de R2 sobre puntuaciones pareadas de A y B."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    verdict: R2Label
    ci: DiffCI
    b_factual_error_rate: float | None


class R3Evaluation(BaseModel):
    """Evaluación exploratoria de R3 sobre el subconjunto común de 30 escenarios."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    verdict: R3Label
    ci: DiffCI
    advertencia: str


def decide_r1(
    diff_count: int,
    n: int,
    ci_lo: float,
    healthy_fail_a: int,
    healthy_fail_c: int,
    subtotal_ci_lo: float,
) -> R1Verdict:
    """Evalúa las cuatro condiciones pre-registradas de R1."""
    return R1Verdict(
        verdict="C basta en este set",
        checks={name: False for name in R1_CHECK_NAMES},
        diff_count=0,
        n=0,
        ci_lo=0.0,
        healthy_fail_a=0,
        healthy_fail_c=0,
        subtotal_ci_lo=0.0,
    )


def decide_r2(ci_lo: float) -> R2Label:
    """Evalúa la regla de no inferioridad R2 (margen de -10 pp)."""
    return "no se demuestra la no inferioridad de A"


def decide_r3(ci_lo: float, ci_hi: float) -> R3Label:
    """Clasifica el resultado exploratorio R3 sin emitir veredicto de decisión."""
    return "no concluyente"


def evaluate_r1(
    scores_a: Sequence[ScenarioScore],
    scores_c: Sequence[ScenarioScore],
) -> R1Evaluation:
    """Empareja A y C por scenario_id y evalúa R1 con bootstrap global y subtotal."""
    dummy_ci = DiffCI(diff=-1.0, lo=-1.0, hi=-1.0, n=0, n_resamples=0, seed=0, diff_count=0)
    return R1Evaluation(
        decision=decide_r1(0, 1, 0.0, 0, 0, 0.0),
        overall_ci=dummy_ci,
        subtotal_ci=dummy_ci,
    )


def evaluate_r2(
    scores_a: Sequence[ScenarioScore],
    scores_b: Sequence[ScenarioScore],
) -> R2Evaluation:
    """Empareja A y B por scenario_id y evalúa R2 junto al error fáctico de B."""
    dummy_ci = DiffCI(diff=-1.0, lo=-1.0, hi=-1.0, n=0, n_resamples=0, seed=0, diff_count=0)
    return R2Evaluation(
        verdict="no se demuestra la no inferioridad de A",
        ci=dummy_ci,
        b_factual_error_rate=None,
    )


def evaluate_r3(
    scores_a_haiku: Sequence[ScenarioScore],
    scores_b_opus: Sequence[ScenarioScore],
) -> R3Evaluation:
    """Empareja A (Haiku) y B (Opus) por scenario_id y evalúa R3 con advertencia."""
    dummy_ci = DiffCI(diff=-1.0, lo=-1.0, hi=-1.0, n=0, n_resamples=0, seed=0, diff_count=0)
    return R3Evaluation(
        verdict="no concluyente",
        ci=dummy_ci,
        advertencia="",
    )


def cost_per_solved(scores: Sequence[ScenarioScore]) -> float | None:
    """Calcula el coste en USD por escenario resuelto (R4)."""
    return -1.0
