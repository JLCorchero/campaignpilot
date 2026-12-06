"""Punto de entrada para calibrar τ y escribir los informes de detección (T2.3)."""

import argparse
import json
import re
from collections import defaultdict
from dataclasses import asdict, replace
from pathlib import Path

from campaignpilot.detector import detect, load_detector_config
from campaignpilot.evaluation.detection import (
    CalibrationRow,
    CauseRecall,
    DetectionScore,
    calibrate_tau,
    evaluate_pipeline,
    recall_by_cause,
    score_detection,
)
from campaignpilot.scenarios import (
    ScenarioSpec,
    Stratum,
    affected_entities_by_cause,
    load_scenarios,
    materialize,
)
from campaignpilot.store import load_world

SUBTLE_TRACKING_MAX = 0.20
"""Límite superior del rango sutil de tracking_loss del diseño de Fase 1."""


def _micro_score(scores: list[DetectionScore]) -> DetectionScore:
    """Suma los contadores de varios escenarios y calcula métricas micro."""
    tp = sum(score.tp for score in scores)
    fp = sum(score.fp for score in scores)
    fn = sum(score.fn for score in scores)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0
    return DetectionScore(tp, fp, fn, precision, recall, f1)


def _metrics_by_group(
    scenarios: list[ScenarioSpec],
    predictions: dict[str, set[str]],
    truths: dict[str, set[str]],
    key_for_scenario,
) -> dict[str, DetectionScore]:
    """Calcula métricas micro agregadas por estrato o causa raíz."""
    grouped_scores: dict[str, list[DetectionScore]] = defaultdict(list)
    for spec in scenarios:
        keys = key_for_scenario(spec)
        for key in keys:
            grouped_scores[key].append(
                score_detection(predictions[spec.scenario_id], truths[spec.scenario_id])
            )
    return {key: _micro_score(grouped_scores[key]) for key in sorted(grouped_scores)}


def _selected_results(
    scenarios: list[ScenarioSpec], config, tau: float
) -> tuple[
    dict[str, set[str]],
    dict[str, set[str]],
    dict[str, dict[str, set[str]]],
    dict[str, int],
    dict[str, int],
]:
    """Materializa escenarios para medir desglose y recall sutil al τ elegido."""
    selected_config = replace(config, tau=tau)
    predictions: dict[str, set[str]] = {}
    truths: dict[str, set[str]] = {}
    truths_by_cause: dict[str, dict[str, set[str]]] = {}
    subtle_tp = subtle_fn = subtle_scenarios = 0
    for spec in scenarios:
        world, ground_truth = materialize(spec)
        truth = set(ground_truth.affected_entities)
        conn = load_world(world)
        try:
            predicted = {item.campaign_id for item in detect(conn, selected_config)}
        finally:
            conn.close()
        predictions[spec.scenario_id] = predicted
        truths[spec.scenario_id] = truth
        truths_by_cause[spec.scenario_id] = affected_entities_by_cause(spec, world)

        subtle_refs = [
            anomaly
            for anomaly in spec.anomalies
            if anomaly.root_cause.value == "tracking_loss"
            and 0.10 <= anomaly.magnitude <= SUBTLE_TRACKING_MAX
        ]
        if subtle_refs:
            subtle_scenarios += 1
            channels = dict(
                zip(world.campaigns["campaign_id"], world.campaigns["channel"], strict=True)
            )
            channel_campaigns = {
                campaign_id
                for campaign_id, channel in channels.items()
                if channel == channels[subtle_refs[0].campaign_id]
            }
            subtle_tp += len(predicted & channel_campaigns)
            subtle_fn += len(channel_campaigns - predicted)

    return (
        predictions,
        truths,
        truths_by_cause,
        {"tp": subtle_tp, "fn": subtle_fn},
        {"scenarios": subtle_scenarios},
    )


def _format_score(score: DetectionScore) -> str:
    """Representa P/R/F1 de forma concisa y determinista."""
    return f"{score.precision:.3f} / {score.recall:.3f} / {score.f1:.3f}"


def _render_markdown(
    rows: list[CalibrationRow],
    selected_tau: float,
    by_stratum: dict[str, DetectionScore],
    cause_recall: dict[str, CauseRecall],
    subtle: dict[str, int],
    subtle_meta: dict[str, int],
    scenario_count: int,
    included_strata: list[str],
    excluded_strata: list[str],
    excluded_scenario_count: int,
    pipeline_by_stratum: dict[str, dict[str, float]],
) -> str:
    """Genera el informe legible con política, cobertura y métricas de calibración."""
    lines = [
        "# Detección baseline y calibración",
        "",
        f"Escenarios de calibración evaluados: **{scenario_count}**.",
        "",
        "## Regla y umbral seleccionado",
        "",
        "Se maximiza el F1 medio por escenario anómalo, sujeto a una media de falsos "
        "positivos por escenario sano ≤ 0,5. En empate se elige el τ más alto. Si ningún "
        "τ cumple, se minimizan los falsos positivos sanos y después se maximiza F1 y τ.",
        "",
        f"**τ seleccionado: {selected_tau:g}.**",
        "",
        "## Rejilla de calibración",
        "",
        "| τ | Precisión micro | Recall micro | F1 micro | F1 medio/escenario | "
        "FP sanos/escenario |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row.tau:g} | {row.micro_score.precision:.3f} | "
            f"{row.micro_score.recall:.3f} | {row.micro_score.f1:.3f} | "
            f"{row.scenario_f1:.3f} | {row.healthy_fp_rate:.3f} |"
        )

    lines.extend(
        ["", "## Métricas por estrato", "", "| Estrato | P / R / F1 micro |", "|---|---:|"]
    )
    lines.extend(f"| {key} | {_format_score(score)} |" for key, score in by_stratum.items())
    lines.extend(
        [
            "",
            "## Recall por causa (entidades propias)",
            "",
            "Cada causa se puntúa solo con las campañas afectadas por sus propias anomalías. "
            "No se reporta precisión por causa porque los falsos positivos no se atribuyen.",
            "",
            "| Causa | TP/total | Recall |",
            "|---|---:|---:|",
        ]
    )
    lines.extend(
        f"| {key} | {value.tp}/{value.total} | {value.recall:.3f} |"
        for key, value in cause_recall.items()
    )

    subtle_denominator = subtle["tp"] + subtle["fn"]
    subtle_recall = subtle["tp"] / subtle_denominator if subtle_denominator else 0.0
    lines.extend(
        [
            "",
            "## `tracking_loss` sutil",
            "",
            f"Recall de entidades afectadas: **{subtle_recall:.3f}** "
            f"({subtle['tp']}/{subtle_denominator}); escenarios sutiles: "
            f"{subtle_meta['scenarios']}. Se considera sutil el rango de magnitud "
            "entre 0,10 y 0,20.",
            "",
            "## Cobertura",
            "",
            "Cobertura parcial: solo se evalúan estratos diagnosticables "
            f"({', '.join(f'`{stratum}`' for stratum in included_strata)}). "
            f"Se excluyen {excluded_scenario_count} escenarios no aplicables "
            "de estos estratos: "
            f"{', '.join(f'`{stratum}`' for stratum in excluded_strata) or 'ninguno'}. "
            "Los estratos `open` e `insufficient_or_out_of_scope` se incorporarán en la Fase 5.",
            "",
        ]
    )
    lines.extend(
        [
            "## Pipeline C · diagnóstico (calibración)",
            "",
            "Evaluación determinista de C con el τ seleccionado; cada escenario pesa lo mismo "
            "dentro de su estrato. La causa principal se compara con el orden de impacto de "
            "la verdad materializada; el F1 de causas vale 1 si ambos conjuntos están vacíos.",
            "",
            "| Estrato | Acierto causa principal | F1 de causas | Acierto de estado |",
            "|---|---:|---:|---:|",
        ]
    )
    for stratum, metrics in pipeline_by_stratum.items():
        lines.append(
            f"| {stratum} | {metrics['primary_cause_accuracy']:.3f} | "
            f"{metrics['cause_f1']:.3f} | {metrics['status_accuracy']:.3f} |"
        )
    lines.append("")
    return "\n".join(lines)


def _write_tau(config_path: Path, tau: float) -> None:
    """Sustituye exclusivamente el valor de `tau`, conservando el resto del YAML."""
    source = config_path.read_text(encoding="utf-8")
    updated, replacements = re.subn(r"(?m)^(\s*tau:\s*)[^\r\n]+$", rf"\g<1>{tau:g}", source)
    if replacements != 1:
        raise ValueError(f"Se esperaba una única línea `tau:` en {config_path}")
    config_path.write_text(updated, encoding="utf-8")


def _json_score(score: DetectionScore) -> dict[str, int | float]:
    """Convierte un resultado a un objeto JSON simple."""
    return asdict(score)


def main() -> None:
    """Acepta rutas explícitas para permitir ejecuciones reproducibles."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--scenarios", type=Path, required=True)
    parser.add_argument("--reports", type=Path, required=True)
    args = parser.parse_args()

    scenarios = load_scenarios(args.scenarios)
    diagnostic_strata = {Stratum.simple, Stratum.confounded, Stratum.healthy}
    eligible_scenarios = [spec for spec in scenarios if spec.stratum in diagnostic_strata]
    if not eligible_scenarios:
        raise ValueError("No hay escenarios diagnosticables para calibrar según ADR-004")
    included_strata = sorted({spec.stratum.value for spec in eligible_scenarios})
    excluded_strata = sorted({spec.stratum.value for spec in scenarios} - set(included_strata))
    config = load_detector_config(args.config)
    selected_tau, rows = calibrate_tau(eligible_scenarios, config, list(config.tau_grid))
    _write_tau(args.config, selected_tau)

    predictions, truths, truths_by_cause, subtle, subtle_meta = _selected_results(
        eligible_scenarios, config, selected_tau
    )
    by_stratum = _metrics_by_group(
        eligible_scenarios,
        predictions,
        truths,
        lambda spec: [spec.stratum.value],
    )
    cause_recall = recall_by_cause(
        [
            (predictions[spec.scenario_id], truths_by_cause[spec.scenario_id])
            for spec in eligible_scenarios
        ]
    )
    pipeline_by_stratum = evaluate_pipeline(eligible_scenarios, replace(config, tau=selected_tau))
    args.reports.mkdir(parents=True, exist_ok=True)
    markdown = _render_markdown(
        rows,
        selected_tau,
        by_stratum,
        cause_recall,
        subtle,
        subtle_meta,
        len(eligible_scenarios),
        included_strata,
        excluded_strata,
        len(scenarios) - len(eligible_scenarios),
        pipeline_by_stratum,
    )
    (args.reports / "DETECTION.md").write_text(markdown, encoding="utf-8")

    payload = {
        "scenario_count": len(eligible_scenarios),
        "excluded_scenario_count": len(scenarios) - len(eligible_scenarios),
        "coverage": {
            "partial": True,
            "included_strata": included_strata,
            "excluded_strata": excluded_strata,
        },
        "selection": {
            "rule": "max_mean_scenario_f1_with_healthy_fp_at_most_0.5_then_highest_tau",
            "selected_tau": selected_tau,
        },
        "thresholds": [
            {
                "tau": row.tau,
                "micro_score": _json_score(row.micro_score),
                "scenario_f1": row.scenario_f1,
                "healthy_fp_rate": row.healthy_fp_rate,
            }
            for row in rows
        ],
        "by_stratum": {key: _json_score(score) for key, score in by_stratum.items()},
        "recall_by_cause": {
            key: {"tp": value.tp, "total": value.total, "recall": value.recall}
            for key, value in cause_recall.items()
        },
        "pipeline_c_by_stratum": pipeline_by_stratum,
        "tracking_loss_subtle_recall": {
            "magnitude_range": [0.10, SUBTLE_TRACKING_MAX],
            "tp": subtle["tp"],
            "fn": subtle["fn"],
            "recall": subtle["tp"] / (subtle["tp"] + subtle["fn"])
            if subtle["tp"] + subtle["fn"]
            else 0.0,
            "scenario_count": subtle_meta["scenarios"],
        },
    }
    (args.reports / "detection_calibration.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
