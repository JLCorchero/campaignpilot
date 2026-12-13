"""Generación de informes BENCHMARK.md y JSON estático desde ejecuciones (T5.5c)."""

from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from campaignpilot.evaluation.metrics import ScenarioScore
from campaignpilot.evaluation.rules import R1Evaluation, R2Evaluation, R3Evaluation
from campaignpilot.evaluation.runner import EvalSet


class ReportError(ValueError):
    """Error al puntuar una ejecución o construir el informe del benchmark."""


class RunScores(BaseModel):
    """Puntuaciones de una ejecución completa o parcial para un perfil y conjunto de sistemas."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    profile: str
    model: str
    set_name: str
    subset: str | None = None
    systems: list[str]
    git_sha: str = ""
    set_sha256: str = ""
    scores: dict[str, list[ScenarioScore]]


class SystemSummary(BaseModel):
    """Resumen agregado de métricas para un sistema en una ejecución."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    n: int
    task_rate: float | None
    task_rate_by_stratum: dict[str, float | None]
    task_rate_simple_confounded: float | None
    factual_error_rate: float | None
    abstention_f1: float | None
    verified_first_try_rate: float | None
    cause_f1: float | None
    lever_precision: float | None
    lever_recall: float | None
    exposure_rate: float | None
    compliance_count: int
    cost_usd: float
    cost_per_solved: float | None
    tokens_in: int
    tokens_out: int
    latency_p50_ms: float | None
    latency_p95_ms: float | None
    failure_counts: dict[str, int]


class ParetoPoint(BaseModel):
    """Punto en la frontera de Pareto sobre el subconjunto común de 30 escenarios."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    profile: str
    system: str
    task_rate: float
    cost_usd: float
    dominated: bool


class RunMetaSummary(BaseModel):
    """Metadatos mínimos de procedencia de una ejecución en el informe."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    profile: str
    model: str
    set_name: str
    subset: str | None = None
    systems: list[str]
    git_sha: str = ""
    set_sha256: str = ""


class BenchReport(BaseModel):
    """Informe estructurado del benchmark para renderizado Markdown y JSON estático."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    runs: list[RunMetaSummary]
    main: dict[str, dict[str, SystemSummary]]
    r1: dict[str, R1Evaluation]
    r2: dict[str, R2Evaluation]
    r3: R3Evaluation | None = None
    pareto: list[ParetoPoint]


def score_run(run_dir: Path, eval_set: EvalSet) -> RunScores:
    """Puntúa todos los escenarios y sistemas de una ejecución persistida."""
    del run_dir
    return RunScores(
        profile="",
        model="",
        set_name=eval_set.name,
        subset=eval_set.subset,
        systems=[],
        scores={},
    )


def summarize(scores: Sequence[ScenarioScore]) -> SystemSummary:
    """Agrega las métricas por escenario en un resumen por sistema."""
    del scores
    return SystemSummary(
        n=0,
        task_rate=None,
        task_rate_by_stratum={},
        task_rate_simple_confounded=None,
        factual_error_rate=None,
        abstention_f1=None,
        verified_first_try_rate=None,
        cause_f1=None,
        lever_precision=None,
        lever_recall=None,
        exposure_rate=None,
        compliance_count=0,
        cost_usd=0.0,
        cost_per_solved=None,
        tokens_in=0,
        tokens_out=0,
        latency_p50_ms=None,
        latency_p95_ms=None,
        failure_counts={},
    )


def build_report(runs: Sequence[RunScores], frontier_ids: Sequence[str]) -> BenchReport:
    """Construye el informe agregado con reglas R1-R4 y frontera de Pareto."""
    del runs, frontier_ids
    return BenchReport(
        runs=[],
        main={},
        r1={},
        r2={},
        r3=None,
        pareto=[],
    )


def render_markdown(report: BenchReport) -> str:
    """Renderiza el informe en Markdown determinista en español."""
    del report
    return ""


def write_report(report: BenchReport, md_path: Path, json_path: Path) -> None:
    """Escribe el informe en Markdown y JSON estático."""
    del report, md_path, json_path
