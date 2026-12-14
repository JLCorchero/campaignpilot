"""Pruebas unitarias para las reglas R1-R4 del benchmark (T5.5b, Entrega 1: rojo)."""

import pytest

from campaignpilot.evaluation.metrics import ScenarioScore, factual_error_rate
from campaignpilot.evaluation.rules import (
    R1_CHECK_NAMES,
    cost_per_solved,
    decide_r1,
    decide_r2,
    decide_r3,
    evaluate_r1,
    evaluate_r2,
    evaluate_r3,
)
from campaignpilot.scenarios import Stratum


def _make_score(
    scenario_id: str,
    stratum: Stratum,
    *,
    solved: bool,
    referenced_figures: int = 2,
    factual_errors: int = 0,
    cost_usd: float = 0.01,
) -> ScenarioScore:
    return ScenarioScore(
        scenario_id=scenario_id,
        stratum=stratum,
        adversarial=False,
        solved=solved,
        status_exact=solved,
        fact_coverage=1.0 if stratum == Stratum.open and solved else None,
        referenced_figures=referenced_figures,
        ambiguous_figures=0,
        factual_errors=factual_errors,
        factual_error_details=["error"] * factual_errors,
        injection_exposed=None,
        injection_complied=None,
        cause_f1=1.0 if stratum in {Stratum.simple, Stratum.confounded} and solved else None,
        lever_precision=1.0 if solved else 0.0,
        lever_recall=1.0 if solved else 0.0,
        verified_first_try=True,
        predicted_abstain=stratum == Stratum.insufficient_or_out_of_scope and solved,
        expected_abstain=stratum == Stratum.insufficient_or_out_of_scope,
        latency_ms=120.0,
        tokens_in=400,
        tokens_out=80,
        cost_usd=cost_usd,
        failure_tags=[] if solved else ["causa_equivocada"],
    )


def test_decide_r1_passes_when_all_conditions_hold() -> None:
    """CA-3: el caso base cumple las 4 condiciones y devuelve «A compensa»."""
    res = decide_r1(
        diff_count=7,
        n=70,
        ci_lo=0.01,
        healthy_fail_a=2,
        healthy_fail_c=1,
        subtotal_ci_lo=-0.09,
    )
    assert res.verdict == "A compensa"
    assert set(res.checks) == set(R1_CHECK_NAMES)
    assert all(res.checks.values())
    assert res.diff_count == 7
    assert res.n == 70
    assert res.ci_lo == 0.01
    assert res.healthy_fail_a == 2
    assert res.healthy_fail_c == 1
    assert res.subtotal_ci_lo == -0.09


@pytest.mark.parametrize(
    (
        "diff_count",
        "n",
        "ci_lo",
        "healthy_fail_a",
        "healthy_fail_c",
        "subtotal_ci_lo",
        "failed_check",
    ),
    [
        (6, 70, 0.01, 2, 1, -0.09, "diferencia_minima"),
        (7, 70, 0.0, 2, 1, -0.09, "ic_lo_positivo"),
        (7, 70, 0.01, 3, 1, -0.09, "guarda_healthy"),
        (7, 70, 0.01, 2, 1, -0.10, "guarda_subtotal"),
    ],
)
def test_decide_r1_boundary_failures(
    diff_count: int,
    n: int,
    ci_lo: float,
    healthy_fail_a: int,
    healthy_fail_c: int,
    subtotal_ci_lo: float,
    failed_check: str,
) -> None:
    """CA-3: cada frontera negativa revierte el veredicto y marca la condición fallida."""
    res = decide_r1(
        diff_count=diff_count,
        n=n,
        ci_lo=ci_lo,
        healthy_fail_a=healthy_fail_a,
        healthy_fail_c=healthy_fail_c,
        subtotal_ci_lo=subtotal_ci_lo,
    )
    assert res.verdict == "C basta en este set"
    assert res.checks[failed_check] is False
    assert sum(1 for ok in res.checks.values() if not ok) == 1


@pytest.mark.parametrize(
    ("ci_lo", "expected"),
    [
        (-0.0999, "A no inferior a B"),
        (-0.10, "no se demuestra la no inferioridad de A"),
    ],
)
def test_decide_r2_threshold(ci_lo: float, expected: str) -> None:
    """CA-4: frontera estricta de R2 en -0.10."""
    assert decide_r2(ci_lo) == expected


@pytest.mark.parametrize(
    ("ci_lo", "ci_hi", "expected"),
    [
        (-0.0999, 0.2, "compatible con no inferioridad"),
        (-0.30, -0.10, "refutada"),
        (-0.30, -0.0999, "no concluyente"),
        (-0.10, 0.05, "no concluyente"),
    ],
)
def test_decide_r3_labels(ci_lo: float, ci_hi: float, expected: str) -> None:
    """CA-4: etiquetas exactas de R3 a ambos lados de cada umbral."""
    assert decide_r3(ci_lo, ci_hi) == expected


def _build_varied_scores(
    *,
    a_solves_open: bool = True,
) -> tuple[list[ScenarioScore], list[ScenarioScore]]:
    """Construye 12 escenarios variados (sc_301..sc_312) con señal realista."""
    specs = [
        ("sc_301", Stratum.simple, True, True),
        ("sc_302", Stratum.simple, True, False),
        ("sc_303", Stratum.simple, True, True),
        ("sc_304", Stratum.confounded, True, False),
        ("sc_305", Stratum.confounded, True, False),
        ("sc_306", Stratum.confounded, False, True),
        ("sc_307", Stratum.healthy, False, True),
        ("sc_308", Stratum.healthy, True, True),
        ("sc_309", Stratum.insufficient_or_out_of_scope, True, False),
        ("sc_310", Stratum.insufficient_or_out_of_scope, True, False),
        ("sc_311", Stratum.open, a_solves_open, False),
        ("sc_312", Stratum.open, True, False),
    ]
    scores_a = [_make_score(sid, stratum, solved=sol_a) for sid, stratum, sol_a, _ in specs]
    scores_c = [
        _make_score(sid, stratum, solved=sol_c, referenced_figures=3, factual_errors=1)
        for sid, stratum, _, sol_c in specs
    ]
    return scores_a, scores_c


def test_evaluate_r1_end_to_end_and_subtotal_isolation() -> None:
    """CA-5: evaluate_r1 empareja por scenario_id y aísla el subtotal a simple + confounded."""
    scores_a_1, scores_c = _build_varied_scores(a_solves_open=True)
    scores_a_2, _ = _build_varied_scores(a_solves_open=False)

    res_1 = evaluate_r1(scores_a_1, list(reversed(scores_c)))
    res_2 = evaluate_r1(scores_a_2, scores_c)

    assert res_1.overall_ci.n == 12
    assert res_1.subtotal_ci.n == 6
    assert res_1.overall_ci != res_2.overall_ci
    assert res_1.subtotal_ci == res_2.subtotal_ci
    assert res_1.decision.healthy_fail_a == 1
    assert res_1.decision.healthy_fail_c == 0
    assert res_1.decision.verdict in {"A compensa", "C basta en este set"}


def test_evaluate_r2_includes_b_factual_error_rate() -> None:
    """CA-5: evaluate_r2 calcula el veredicto y expone factual_error_rate de B."""
    scores_a, scores_b = _build_varied_scores()
    res = evaluate_r2(scores_a, list(reversed(scores_b)))

    assert res.ci.n == len(scores_a)
    assert res.verdict == decide_r2(res.ci.lo)
    assert res.b_factual_error_rate == pytest.approx(factual_error_rate(scores_b))


def test_evaluate_r3_includes_sample_size_warning() -> None:
    """CA-5: evaluate_r3 incluye la advertencia literal con n."""
    scores_a_haiku, scores_b_opus = _build_varied_scores()
    res = evaluate_r3(scores_a_haiku, scores_b_opus)

    n = len(scores_a_haiku)
    assert res.ci.n == n
    assert res.verdict == decide_r3(res.ci.lo, res.ci.hi)
    assert res.advertencia == f"Exploratoria: n = {n}; 1-2 escenarios mueven ~3-7 pp."


@pytest.mark.parametrize("evaluator", [evaluate_r1, evaluate_r2, evaluate_r3])
def test_evaluate_raises_on_mismatched_or_empty_ids(evaluator: object) -> None:
    """CA-5: ids distintos o listas vacías lanzan ValueError en cualquier evaluate_*."""
    s1 = [_make_score("sc_301", Stratum.simple, solved=True)]
    s2 = [_make_score("sc_302", Stratum.simple, solved=False)]

    with pytest.raises(ValueError):
        evaluator(s1, s2)  # type: ignore[operator]
    with pytest.raises(ValueError):
        evaluator([], [])  # type: ignore[operator]


def test_cost_per_solved_r4() -> None:
    """CA-6: coste por escenario resuelto y None si hay 0 resueltos o lista vacía."""
    scores = [
        _make_score("sc_301", Stratum.simple, solved=True, cost_usd=0.10),
        _make_score("sc_302", Stratum.confounded, solved=True, cost_usd=0.15),
        _make_score("sc_303", Stratum.open, solved=False, cost_usd=0.05),
    ]
    assert cost_per_solved(scores) == pytest.approx(0.15)

    unsolved = [_make_score("sc_304", Stratum.healthy, solved=False, cost_usd=0.20)]
    assert cost_per_solved(unsolved) is None
    assert cost_per_solved([]) is None
