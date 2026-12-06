"""Tests de T2.3: métricas de detección y calibración de τ (ADR-004)."""

import json
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from campaignpilot.detector import DetectorConfig, load_detector_config
from campaignpilot.evaluation.detection import (
    DetectionScore,
    calibrate_tau,
    evaluate_detector,
    recall_by_cause,
    score_detection,
)
from campaignpilot.scenarios import ScenarioSpec, load_scenarios

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS_PATH = ROOT / "eval" / "scenarios" / "scenarios_v0.yaml"
CONFIG_PATH = ROOT / "eval" / "config" / "detector.yaml"
SCRIPT_PATH = ROOT / "scripts" / "calibrate_detector.py"
ADR_TAU_GRID = [2.0 + 0.25 * index for index in range(13)]


def _v0_subset(*scenario_ids: str) -> list[ScenarioSpec]:
    """Carga los escenarios solicitados del set v0."""
    scenarios = load_scenarios(SCENARIOS_PATH)
    return [scenario for scenario in scenarios if scenario.scenario_id in scenario_ids]


def test_score_detection_cases():
    """Cuenta aciertos y errores, y define F1=0 cuando ambos conjuntos están vacíos."""
    score = score_detection({"a", "b"}, {"b", "c"})
    assert (score.tp, score.fp, score.fn) == (1, 1, 1)
    assert score.precision == 0.5
    assert score.recall == 0.5
    assert score.f1 == 0.5

    empty = score_detection(set(), set())
    assert (empty.tp, empty.fp, empty.fn) == (0, 0, 0)
    assert empty.f1 == 0.0


def test_evaluate_detector_healthy_counts_fp():
    """La evaluación de semanas sanas cuenta campañas marcadas como falsos positivos."""
    specs = _v0_subset("sc_006")
    config = replace(load_detector_config(), tau=0.5)

    score = evaluate_detector(specs, config)

    assert score.fp > 0
    assert score.tp == 0

    evaluation_files = (ROOT / "src" / "campaignpilot" / "evaluation").glob("*.py")
    assert all(
        "campaignpilot.generator" not in path.read_text(encoding="utf-8")
        for path in evaluation_files
    ), "evaluation/ no debe importar campaignpilot.generator"


def test_recall_by_cause_no_cross_attribution():
    """Cada causa se puntúa solo con sus entidades afectadas, sin contaminarse con la otra."""
    predicted = {"cmp_01", "cmp_03"}
    truth_by_cause = {
        "cvr_drop": {"cmp_01"},
        "budget_cap": {"cmp_02"},
    }

    result = recall_by_cause([(predicted, truth_by_cause)])

    assert set(result) == {"cvr_drop", "budget_cap"}
    assert (result["cvr_drop"].tp, result["cvr_drop"].total) == (1, 1)
    assert result["cvr_drop"].recall == 1.0
    assert (result["budget_cap"].tp, result["budget_cap"].total) == (0, 1)
    assert result["budget_cap"].recall == 0.0


def test_calibrate_tau_tie_breaks_high():
    """Ante F1 idéntico y factibilidad igual, la calibración elige el τ más alto."""
    specs = _v0_subset("sc_001")

    def evaluator(
        _: list[ScenarioSpec], config: DetectorConfig
    ) -> tuple[DetectionScore, float, float]:
        return DetectionScore(1, 0, 0, 1.0, 1.0, 1.0), 0.75, 0.0

    selected, rows = calibrate_tau(specs, load_detector_config(), [3.0, 3.5], evaluator=evaluator)

    assert selected == 3.5
    assert [row.tau for row in rows] == [3.0, 3.5]


def test_calibrate_tau_respects_healthy_fp():
    """La restricción de FP sanos prevalece sobre un F1 mayor que no la cumple."""
    specs = _v0_subset("sc_001", "sc_006")
    metrics = {3.0: (0.9, 0.8), 3.5: (0.8, 0.3)}

    def evaluator(
        _: list[ScenarioSpec], config: DetectorConfig
    ) -> tuple[DetectionScore, float, float]:
        scenario_f1, healthy_fp_rate = metrics[config.tau]
        return (
            DetectionScore(1, 0, 0, 1.0, 1.0, scenario_f1),
            scenario_f1,
            healthy_fp_rate,
        )

    selected, rows = calibrate_tau(
        specs,
        load_detector_config(),
        [3.0, 3.5],
        evaluator=evaluator,
    )

    assert selected == 3.5
    assert next(row for row in rows if row.tau == 3.5).healthy_fp_rate == 0.3


def test_calibrate_tau_on_v0_subset():
    """La calibración del subconjunto canónico produce una fila útil en la rejilla ADR-004."""
    specs = _v0_subset("sc_001", "sc_002", "sc_003", "sc_004", "sc_005", "sc_006")

    selected, rows = calibrate_tau(specs, load_detector_config(), ADR_TAU_GRID)

    assert selected in ADR_TAU_GRID
    assert len(rows) == len(ADR_TAU_GRID)
    assert any(row.tau == selected and row.scenario_f1 > 0 for row in rows)


def test_calibration_script_deterministic(tmp_path):
    """Dos ejecuciones con la misma copia temporal generan el mismo JSON no vacío."""
    config_copy = tmp_path / "detector.yaml"
    shutil.copyfile(CONFIG_PATH, config_copy)
    reports_dir = tmp_path / "reports"
    command = [
        sys.executable,
        str(SCRIPT_PATH),
        "--config",
        str(config_copy),
        "--scenarios",
        str(SCENARIOS_PATH),
        "--reports",
        str(reports_dir),
    ]

    first_run = subprocess.run(command, capture_output=True, text=True, check=False)
    assert first_run.returncode == 0, first_run.stderr
    json_path = reports_dir / "detection_calibration.json"
    assert json_path.is_file(), "El script debe escribir detection_calibration.json"
    first_json = json.loads(json_path.read_text(encoding="utf-8"))

    second_run = subprocess.run(command, capture_output=True, text=True, check=False)
    assert second_run.returncode == 0, second_run.stderr
    second_json = json.loads(json_path.read_text(encoding="utf-8"))

    assert first_json, "El informe JSON no debe estar vacío"
    assert first_json == second_json
