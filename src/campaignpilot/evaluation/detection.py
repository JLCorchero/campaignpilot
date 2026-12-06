"""Métricas de detección y calibración del umbral τ (T2.3)."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from campaignpilot.detector import DetectorConfig, detect
from campaignpilot.scenarios import ScenarioSpec, Stratum, materialize
from campaignpilot.store import load_world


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
    tp = len(predicted & truth)
    fp = len(predicted - truth)
    fn = len(truth - predicted)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return DetectionScore(tp, fp, fn, precision, recall, f1)


def _from_counts(tp: int, fp: int, fn: int) -> DetectionScore:
    """Construye las métricas micro a partir de contadores acumulados."""
    return DetectionScore(
        tp=tp,
        fp=fp,
        fn=fn,
        precision=tp / (tp + fp) if tp + fp else 0.0,
        recall=tp / (tp + fn) if tp + fn else 0.0,
        f1=(2 * tp / (2 * tp + fp + fn)) if 2 * tp + fp + fn else 0.0,
    )


def _score_one(spec: ScenarioSpec, config: DetectorConfig) -> DetectionScore:
    """Materializa, detecta y puntúa un escenario cerrando la conexión al terminar."""
    world, truth = materialize(spec)
    conn = load_world(world)
    try:
        predicted = {detection.campaign_id for detection in detect(conn, config)}
        return score_detection(predicted, set(truth.affected_entities))
    finally:
        conn.close()


def _micro_score(scores: list[DetectionScore]) -> DetectionScore:
    """Agrega contadores de varios escenarios antes de calcular las métricas micro."""
    return _from_counts(
        sum(score.tp for score in scores),
        sum(score.fp for score in scores),
        sum(score.fn for score in scores),
    )


def evaluate_detector(specs: list[ScenarioSpec], config: DetectorConfig) -> DetectionScore:
    """Evalúa las predicciones sobre todos los escenarios recibidos."""
    return _micro_score([_score_one(spec, config) for spec in specs])


def scenario_f1(spec_scores: list[DetectionScore]) -> float:
    """Calcula el F1 medio por escenario con anomalía."""
    return sum(score.f1 for score in spec_scores) / len(spec_scores) if spec_scores else 0.0


def healthy_fp_rate(spec_scores: list[DetectionScore]) -> float:
    """Calcula la media de falsos positivos por escenario sano."""
    return sum(score.fp for score in spec_scores) / len(spec_scores) if spec_scores else 0.0


def evaluate_pipeline(
    specs: list[ScenarioSpec], config: DetectorConfig
) -> dict[str, dict[str, float]]:
    """Evalúa causa principal, F1 de causas y estado, con macro-promedio por estrato.

    Una predicción y una verdad ambas sin causas obtienen F1 de 1: la abstención de C
    coincide en ese caso con la ausencia de anomalía esperada.
    """
    from campaignpilot.pipeline import run_pipeline

    scores: dict[str, list[tuple[float, float, float]]] = {}
    for spec in specs:
        world, truth = materialize(spec)
        conn = load_world(world)
        try:
            diagnosis = run_pipeline(conn, config)
        finally:
            conn.close()

        predicted_causes = set(diagnosis.root_causes)
        expected_causes = set(truth.root_causes)
        true_positive = len(predicted_causes & expected_causes)
        false_positive = len(predicted_causes - expected_causes)
        false_negative = len(expected_causes - predicted_causes)
        denominator = 2 * true_positive + false_positive + false_negative
        cause_f1 = 2 * true_positive / denominator if denominator else 1.0
        primary_correct = (
            diagnosis.root_causes[0] == truth.root_causes[0]
            if diagnosis.root_causes and truth.root_causes
            else not diagnosis.root_causes and not truth.root_causes
        )
        status_correct = diagnosis.status == truth.expected_status
        scores.setdefault(spec.stratum.value, []).append(
            (float(primary_correct), cause_f1, float(status_correct))
        )

    names = ("primary_cause_accuracy", "cause_f1", "status_accuracy")
    return {
        stratum: {
            name: sum(values[index] for values in rows) / len(rows)
            for index, name in enumerate(names)
        }
        for stratum, rows in sorted(scores.items())
    }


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
    if not grid:
        raise ValueError("La rejilla de calibración no puede estar vacía")

    if evaluator is None:
        scores_by_tau = [[] for _ in grid]
        for spec in specs:
            world, truth = materialize(spec)
            conn = load_world(world)
            try:
                expected = set(truth.affected_entities)
                for index, tau in enumerate(grid):
                    config = replace(base_config, tau=float(tau))
                    predicted = {detection.campaign_id for detection in detect(conn, config)}
                    scores_by_tau[index].append(score_detection(predicted, expected))
            finally:
                conn.close()

        rows = []
        for tau, scores in zip(grid, scores_by_tau, strict=True):
            anomalous = [
                score
                for spec, score in zip(specs, scores, strict=True)
                if spec.stratum in {Stratum.simple, Stratum.confounded}
            ]
            healthy = [
                score
                for spec, score in zip(specs, scores, strict=True)
                if spec.stratum == Stratum.healthy
            ]
            rows.append(
                CalibrationRow(
                    tau=float(tau),
                    micro_score=_micro_score(scores),
                    scenario_f1=scenario_f1(anomalous),
                    healthy_fp_rate=healthy_fp_rate(healthy),
                )
            )
    else:
        rows = []
        for tau in grid:
            micro, mean_f1, mean_healthy_fp = evaluator(specs, replace(base_config, tau=float(tau)))
            rows.append(
                CalibrationRow(
                    tau=float(tau),
                    micro_score=micro,
                    scenario_f1=mean_f1,
                    healthy_fp_rate=mean_healthy_fp,
                )
            )

    feasible = [row for row in rows if row.healthy_fp_rate <= base_config.healthy_fp_max]
    if feasible:
        selected = max(feasible, key=lambda row: (row.scenario_f1, row.tau))
    else:
        selected = min(
            rows,
            key=lambda row: (row.healthy_fp_rate, -row.scenario_f1, -row.tau),
        )
    return selected.tau, rows


@dataclass(frozen=True)
class CauseRecall:
    """Recall por causa en formato TP/total, sin atribución de falsos positivos."""

    tp: int = 0
    total: int = 0

    @property
    def recall(self) -> float:
        """Fracción de entidades afectadas por la causa que se detectaron."""
        return self.tp / self.total if self.total else 0.0


def recall_by_cause(
    cases: list[tuple[set[str], dict[str, set[str]]]],
) -> dict[str, CauseRecall]:
    """Calcula el recall por causa usando solo las entidades afectadas por esa causa.

    Cada caso recibe las campañas predichas y la verdad desglosada por causa. Para una
    causa C, TP = predichas ∩ verdad_C y total = |verdad_C|. Los falsos positivos no se
    atribuyen a ninguna causa, así que este desglose no reporta precisión.
    """
    tp_by_cause: dict[str, int] = {}
    total_by_cause: dict[str, int] = {}
    for predicted, truth_by_cause in cases:
        for cause, entities in truth_by_cause.items():
            tp_by_cause[cause] = tp_by_cause.get(cause, 0) + len(predicted & entities)
            total_by_cause[cause] = total_by_cause.get(cause, 0) + len(entities)
    return {
        cause: CauseRecall(tp=tp_by_cause[cause], total=total_by_cause[cause])
        for cause in sorted(total_by_cause)
    }
