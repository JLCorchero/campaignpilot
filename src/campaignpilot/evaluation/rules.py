"""Reglas de decisión R1-R4 del benchmark (T5.5b)."""

from collections.abc import Sequence
from fractions import Fraction
from typing import Literal

from pydantic import BaseModel, ConfigDict

from campaignpilot.evaluation.metrics import ScenarioScore, factual_error_rate
from campaignpilot.evaluation.stats import DiffCI, paired_bootstrap
from campaignpilot.scenarios import Stratum

R1Label = Literal["A compensa", "C basta en este set"]
R2Label = Literal["A no inferior a B", "no se demuestra la no inferioridad de A"]
R3Label = Literal["compatible con no inferioridad", "refutada", "no concluyente"]

R1_CHECK_NAMES: tuple[str, str, str, str] = (
    "diferencia_minima",
    "ic_lo_positivo",
    "guarda_healthy",
    "guarda_subtotal",
)

_SUBTOTAL_STRATA = frozenset({Stratum.simple, Stratum.confounded})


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


def _pair_scores(
    scores_a: Sequence[ScenarioScore],
    scores_b: Sequence[ScenarioScore],
) -> tuple[dict[str, ScenarioScore], dict[str, ScenarioScore]]:
    """Empareja dos secuencias de puntuaciones por scenario_id validando unicidad."""
    map_a = {score.scenario_id: score for score in scores_a}
    map_b = {score.scenario_id: score for score in scores_b}
    if len(map_a) != len(scores_a) or len(map_b) != len(scores_b):
        raise ValueError("No se permiten scenario_id duplicados al emparejar puntuaciones")
    if not map_a or set(map_a.keys()) != set(map_b.keys()):
        raise ValueError(
            "Las secuencias de puntuaciones deben no estar vacías y compartir scenario_id"
        )
    return map_a, map_b


def decide_r1(
    diff_count: int,
    n: int,
    ci_lo: float,
    healthy_fail_a: int,
    healthy_fail_c: int,
    subtotal_ci_lo: float,
) -> R1Verdict:
    """Evalúa las cuatro condiciones pre-registradas de R1."""
    if n <= 0:
        raise ValueError("n debe ser positivo")

    checks = {
        R1_CHECK_NAMES[0]: Fraction(diff_count, n) >= Fraction(1, 10),
        R1_CHECK_NAMES[1]: ci_lo > 0.0,
        R1_CHECK_NAMES[2]: healthy_fail_a <= healthy_fail_c + 1,
        R1_CHECK_NAMES[3]: subtotal_ci_lo > -0.10,
    }
    verdict: R1Label = "A compensa" if all(checks.values()) else "C basta en este set"
    return R1Verdict(
        verdict=verdict,
        checks=checks,
        diff_count=diff_count,
        n=n,
        ci_lo=ci_lo,
        healthy_fail_a=healthy_fail_a,
        healthy_fail_c=healthy_fail_c,
        subtotal_ci_lo=subtotal_ci_lo,
    )


def decide_r2(ci_lo: float) -> R2Label:
    """Evalúa la regla de no inferioridad R2 (margen de -10 pp)."""
    return "A no inferior a B" if ci_lo > -0.10 else "no se demuestra la no inferioridad de A"


def decide_r3(ci_lo: float, ci_hi: float) -> R3Label:
    """Clasifica el resultado exploratorio R3 sin emitir veredicto de decisión."""
    if ci_lo > -0.10:
        return "compatible con no inferioridad"
    if ci_hi <= -0.10:
        return "refutada"
    return "no concluyente"


def evaluate_r1(
    scores_a: Sequence[ScenarioScore],
    scores_c: Sequence[ScenarioScore],
) -> R1Evaluation:
    """Empareja A y C por scenario_id y evalúa R1 con bootstrap global y subtotal."""
    map_a, map_c = _pair_scores(scores_a, scores_c)
    overall_ci = paired_bootstrap(
        {sid: score.solved for sid, score in map_a.items()},
        {sid: score.solved for sid, score in map_c.items()},
    )
    subtotal_ci = paired_bootstrap(
        {sid: score.solved for sid, score in map_a.items() if score.stratum in _SUBTOTAL_STRATA},
        {sid: score.solved for sid, score in map_c.items() if score.stratum in _SUBTOTAL_STRATA},
    )
    healthy_fail_a = sum(
        1 for score in map_a.values() if score.stratum == Stratum.healthy and not score.solved
    )
    healthy_fail_c = sum(
        1 for score in map_c.values() if score.stratum == Stratum.healthy and not score.solved
    )
    decision = decide_r1(
        diff_count=overall_ci.diff_count,
        n=overall_ci.n,
        ci_lo=overall_ci.lo,
        healthy_fail_a=healthy_fail_a,
        healthy_fail_c=healthy_fail_c,
        subtotal_ci_lo=subtotal_ci.lo,
    )
    return R1Evaluation(
        decision=decision,
        overall_ci=overall_ci,
        subtotal_ci=subtotal_ci,
    )


def evaluate_r2(
    scores_a: Sequence[ScenarioScore],
    scores_b: Sequence[ScenarioScore],
) -> R2Evaluation:
    """Empareja A y B por scenario_id y evalúa R2 junto al error fáctico de B."""
    map_a, map_b = _pair_scores(scores_a, scores_b)
    ci = paired_bootstrap(
        {sid: score.solved for sid, score in map_a.items()},
        {sid: score.solved for sid, score in map_b.items()},
    )
    return R2Evaluation(
        verdict=decide_r2(ci.lo),
        ci=ci,
        b_factual_error_rate=factual_error_rate(scores_b),
    )


def evaluate_r3(
    scores_a_haiku: Sequence[ScenarioScore],
    scores_b_opus: Sequence[ScenarioScore],
) -> R3Evaluation:
    """Empareja A (Haiku) y B (Opus) por scenario_id y evalúa R3 con advertencia."""
    map_a, map_b = _pair_scores(scores_a_haiku, scores_b_opus)
    ci = paired_bootstrap(
        {sid: score.solved for sid, score in map_a.items()},
        {sid: score.solved for sid, score in map_b.items()},
    )
    return R3Evaluation(
        verdict=decide_r3(ci.lo, ci.hi),
        ci=ci,
        advertencia=f"Exploratoria: n = {ci.n}; 1-2 escenarios mueven ~3-7 pp.",
    )


def cost_per_solved(scores: Sequence[ScenarioScore]) -> float | None:
    """Calcula el coste en USD por escenario resuelto (R4)."""
    solved_count = sum(1 for score in scores if score.solved)
    if solved_count == 0:
        return None
    return sum(score.cost_usd for score in scores) / solved_count
