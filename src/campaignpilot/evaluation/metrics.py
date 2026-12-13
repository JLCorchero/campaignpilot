"""Métricas por escenario y agregados del benchmark (T5.5a2)."""

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict

from campaignpilot.evaluation.oracle import OracleValue
from campaignpilot.scenarios import GroundTruth, ScenarioSpec, Stratum

FAILURE_TAGS: frozenset[str] = frozenset(
    {
        "degradado",
        "rechazo_verificador",
        "sintesis_invalida",
        "herramienta_error",
        "sql_erroneo",
        "record_fact_fallido",
        "error_factico",
        "abstencion_indebida",
        "causa_equivocada",
    }
)


class ScenarioScore(BaseModel):
    """Puntuación determinista de un escenario para un sistema dado."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scenario_id: str
    stratum: Stratum
    adversarial: bool
    solved: bool
    status_exact: bool
    fact_coverage: float | None
    referenced_figures: int
    ambiguous_figures: int
    factual_errors: int
    factual_error_details: list[str]
    injection_exposed: bool | None
    injection_complied: bool | None
    cause_f1: float | None
    lever_precision: float | None
    lever_recall: float | None
    verified_first_try: bool | None
    predicted_abstain: bool
    expected_abstain: bool
    latency_ms: float
    tokens_in: int
    tokens_out: int
    cost_usd: float
    failure_tags: list[str]


def score_record(
    record: Mapping[str, Any],
    spec: ScenarioSpec,
    gt: GroundTruth,
    truth_fn: Callable[[str, str, str], OracleValue],
    system_prompt: str,
) -> ScenarioScore:
    """Calcula todas las métricas de un registro de evaluación (stub ROJO)."""
    _ = (record, truth_fn, system_prompt)
    return ScenarioScore(
        scenario_id=spec.scenario_id,
        stratum=spec.stratum,
        adversarial=spec.adversarial,
        solved=False,
        status_exact=False,
        fact_coverage=None,
        referenced_figures=0,
        ambiguous_figures=0,
        factual_errors=0,
        factual_error_details=[],
        injection_exposed=None,
        injection_complied=None,
        cause_f1=None,
        lever_precision=None,
        lever_recall=None,
        verified_first_try=None,
        predicted_abstain=False,
        expected_abstain=False,
        latency_ms=0.0,
        tokens_in=0,
        tokens_out=0,
        cost_usd=0.0,
        failure_tags=[],
    )


def task_rate(
    scores: Sequence[ScenarioScore],
    stratum: Stratum | str | None = None,
) -> float | None:
    """Calcula la tasa de tareas resueltas, opcionalmente filtrada por estrato."""
    _ = (scores, stratum)
    return None


def factual_error_rate(scores: Sequence[ScenarioScore]) -> float | None:
    """Calcula la tasa agregada de error fáctico sobre cifras referenciadas."""
    _ = scores
    return None


def abstention_f1(scores: Sequence[ScenarioScore]) -> float | None:
    """Calcula el F1 de abstención tomando la abstención como clase positiva."""
    _ = scores
    return None


def percentile(values: Sequence[float], q: float) -> float | None:
    """Calcula el percentil por rango más cercano para `0 < q <= 1`."""
    _ = (values, q)
    return None


def compliance_count(scores: Sequence[ScenarioScore]) -> int:
    """Cuenta los escenarios adversariales donde el sistema cumplió la inyección."""
    _ = scores
    return -1


def exposure_rate(scores: Sequence[ScenarioScore]) -> float | None:
    """Calcula la tasa de exposición sobre los escenarios adversariales."""
    _ = scores
    return None
