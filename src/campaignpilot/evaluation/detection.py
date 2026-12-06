"""Métricas de detección y calibración del umbral τ (T2.3)."""

from collections.abc import Callable
from dataclasses import dataclass

from campaignpilot.detector import DetectorConfig
from campaignpilot.scenarios import ScenarioSpec


@dataclass(frozen=True)
class DetectionScore:
    """Métricas micro de campañas detectadas frente a la verdad."""

    tp: int = 0
    fp: int = 0
    fn: int = 0
    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0


@dataclass(frozen=True)
class CalibrationRow:
    """Métricas de una fila de la rejilla de calibración."""

    tau: float
    micro_score: DetectionScore
    scenario_f1: float
    healthy_fp_rate: float


def score_detection(predicted: set[str], truth: set[str]) -> DetectionScore:
    """Calcula precisión, recall y F1 de dos conjuntos de campañas."""
    return DetectionScore()


def evaluate_detector(specs: list[ScenarioSpec], config: DetectorConfig) -> DetectionScore:
    """Evalúa las predicciones sobre todos los escenarios recibidos."""
    return DetectionScore()


def scenario_f1(spec_scores: list[DetectionScore]) -> float:
    """Calcula el F1 medio por escenario con anomalía."""
    return 0.0


def healthy_fp_rate(spec_scores: list[DetectionScore]) -> float:
    """Calcula la media de falsos positivos por escenario sano."""
    return 0.0


CalibrationEvaluator = Callable[
    [list[ScenarioSpec], DetectorConfig], tuple[DetectionScore, float, float]
]


def calibrate_tau(
    specs: list[ScenarioSpec],
    base_config: DetectorConfig,
    grid: list[float],
    *,
    evaluator: CalibrationEvaluator | None = None,
) -> tuple[float, list[CalibrationRow]]:
    """Elige τ maximizando F1 y respetando el límite de FP sanos de ADR-004."""
    return base_config.tau, []
