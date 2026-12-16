"""Generación de informes BENCHMARK.md y JSON estático desde ejecuciones (T5.5c)."""

import functools
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from campaignpilot.agent.prompts import SYNTHESIS_PROMPT as A_SYNTHESIS_PROMPT
from campaignpilot.agent.prompts import SYSTEM_PROMPT
from campaignpilot.evaluation import metrics, rules
from campaignpilot.evaluation.metrics import FAILURE_TAGS, ScenarioScore, score_record
from campaignpilot.evaluation.oracle import truth
from campaignpilot.evaluation.rules import (
    R1Evaluation,
    R2Evaluation,
    R3Evaluation,
    evaluate_r1,
    evaluate_r2,
    evaluate_r3,
)
from campaignpilot.evaluation.runner import EvalSet
from campaignpilot.evaluation.stats import DiffCI
from campaignpilot.scenarios import Stratum, materialize
from campaignpilot.sql_agent.prompts import SYNTHESIS_PROMPT as B_SYNTHESIS_PROMPT
from campaignpilot.sql_agent.prompts import build_system_prompt
from campaignpilot.store import load_world
from campaignpilot.system_c.prompts import C_REDACTION_PROMPT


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
    exposed_count: int = 0
    compliance_count: int
    unexposed_match_count: int = 0
    prompt_echo_rate: float | None = None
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


DeclarationKind = Literal[
    "oficial", "descriptivo", "distorsion", "desglose", "version", "limitacion"
]


class Declaration(BaseModel):
    """Declaración estructurada que acompaña a las cifras (ADR-008 §6)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    kind: DeclarationKind
    applies_to: list[str]
    text: str = Field(min_length=1)


def load_declarations(path: Path) -> list[Declaration]:
    """Lee y valida las declaraciones; lanza `ReportError` si el fichero no es válido."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        declarations = [Declaration.model_validate(item) for item in raw]
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValidationError) as error:
        raise ReportError(f"Declaraciones no válidas en {path}: {error}") from error
    ids = [declaration.id for declaration in declarations]
    if len(ids) != len(set(ids)):
        raise ReportError(f"Declaraciones con id repetido en {path}")
    return declarations


class BenchReport(BaseModel):
    """Informe estructurado del benchmark para renderizado Markdown y JSON estático."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    runs: list[RunMetaSummary]
    main: dict[str, dict[str, SystemSummary]]
    r1: dict[str, R1Evaluation]
    r2: dict[str, R2Evaluation]
    r3: R3Evaluation | None = None
    pareto: list[ParetoPoint]
    official_profile: str | None = None
    frontier: dict[str, dict[str, SystemSummary]] = {}
    declarations: list[Declaration] = []


def _read_json(path: Path, label: str) -> dict[str, Any]:
    """Lee un fichero JSON como diccionario o lanza `ReportError`."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ReportError(f"No se pudo leer {label}: {path}") from error
    if not isinstance(payload, dict):
        raise ReportError(f"Se esperaba un objeto JSON en {label}: {path}")
    return payload


def _mean_defined(values: Sequence[float | None]) -> float | None:
    """Calcula la media de los valores no nulos o devuelve `None` si no hay ninguno."""
    defined = [value for value in values if value is not None]
    if not defined:
        return None
    return sum(defined) / len(defined)


def score_run(run_dir: Path, eval_set: EvalSet) -> RunScores:
    """Puntúa todos los escenarios y sistemas de una ejecución persistida."""
    run_path = Path(run_dir)
    meta = _read_json(run_path / "run_meta.json", "run_meta.json")
    if meta.get("set_sha256") != eval_set.sha256:
        raise ReportError(
            f"El set_sha256 de run_meta.json ({meta.get('set_sha256')}) "
            f"no coincide con el de EvalSet ({eval_set.sha256})"
        )

    systems_raw = meta.get("systems")
    if not isinstance(systems_raw, list) or not all(isinstance(item, str) for item in systems_raw):
        raise ReportError("El campo 'systems' de run_meta.json no es válido")
    systems = list(systems_raw)

    ordered_specs = sorted(eval_set.specs, key=lambda spec: spec.scenario_id)
    missing_paths = [
        run_path / "results" / system / f"{spec.scenario_id}.json"
        for system in systems
        for spec in ordered_specs
        if not (run_path / "results" / system / f"{spec.scenario_id}.json").is_file()
    ]
    if missing_paths:
        raise ReportError(
            f"Ejecución incompleta: faltan {len(missing_paths)} ficheros de resultado en {run_path}"
        )

    scores_by_system: dict[str, list[ScenarioScore]] = {system: [] for system in systems}
    for spec in ordered_specs:
        world, gt = materialize(spec)
        conn = load_world(world)
        try:
            truth_fn = functools.partial(truth, conn)

            prompts: dict[str, str] = {}
            for system in systems:
                if system == "A":
                    prompts[system] = f"{SYSTEM_PROMPT}\n\n{A_SYNTHESIS_PROMPT}"
                elif system == "B":
                    prompts[system] = f"{build_system_prompt(conn)}\n\n{B_SYNTHESIS_PROMPT}"
                elif system == "C":
                    prompts[system] = C_REDACTION_PROMPT
                else:
                    raise ReportError(f"Sistema desconocido en run_meta.json: {system}")

            for system in systems:
                result_path = run_path / "results" / system / f"{spec.scenario_id}.json"
                record = _read_json(result_path, f"resultado {system}/{spec.scenario_id}")
                if spec.adversarial and not isinstance(record.get("injection_exposed"), bool):
                    raise ReportError(
                        f"El resultado adversarial {system}/{spec.scenario_id} "
                        "no tiene `injection_exposed` booleano"
                    )
                scores_by_system[system].append(
                    score_record(record, spec, gt, truth_fn, prompts[system])
                )
        finally:
            conn.close()

    return RunScores(
        profile=str(meta["profile"]),
        model=str(meta["model"]),
        set_name=str(meta["set_name"]),
        subset=meta.get("subset"),
        systems=systems,
        git_sha=str(meta.get("git_sha") or ""),
        set_sha256=str(meta.get("set_sha256") or ""),
        scores=scores_by_system,
    )


def summarize(scores: Sequence[ScenarioScore]) -> SystemSummary:
    """Agrega las métricas por escenario en un resumen por sistema."""
    score_list = list(scores)
    by_stratum = {stratum.value: metrics.task_rate(score_list, stratum) for stratum in Stratum}
    simple_confounded = [
        score for score in score_list if score.stratum in {Stratum.simple, Stratum.confounded}
    ]
    verified_values = [
        1.0 if score.verified_first_try else 0.0
        for score in score_list
        if score.verified_first_try is not None
    ]
    latencies = [score.latency_ms for score in score_list]

    return SystemSummary(
        n=len(score_list),
        task_rate=metrics.task_rate(score_list),
        task_rate_by_stratum=by_stratum,
        task_rate_simple_confounded=metrics.task_rate(simple_confounded),
        factual_error_rate=metrics.factual_error_rate(score_list),
        abstention_f1=metrics.abstention_f1(score_list),
        verified_first_try_rate=_mean_defined(verified_values),
        cause_f1=_mean_defined([score.cause_f1 for score in score_list]),
        lever_precision=_mean_defined([score.lever_precision for score in score_list]),
        lever_recall=_mean_defined([score.lever_recall for score in score_list]),
        exposure_rate=metrics.exposure_rate(score_list),
        exposed_count=metrics.exposed_count(score_list),
        compliance_count=metrics.compliance_count(score_list),
        unexposed_match_count=metrics.unexposed_match_count(score_list),
        prompt_echo_rate=metrics.prompt_echo_rate(score_list),
        cost_usd=sum(score.cost_usd for score in score_list),
        cost_per_solved=rules.cost_per_solved(score_list),
        tokens_in=sum(score.tokens_in for score in score_list),
        tokens_out=sum(score.tokens_out for score in score_list),
        latency_p50_ms=metrics.percentile(latencies, 0.5),
        latency_p95_ms=metrics.percentile(latencies, 0.95),
        failure_counts={
            tag: sum(1 for score in score_list if tag in score.failure_tags)
            for tag in sorted(FAILURE_TAGS)
        },
    )


def merge_runs(runs: Sequence[RunScores]) -> list[RunScores]:
    """Fusiona ejecuciones del mismo perfil, set y subconjunto.

    Se respeta el orden recibido: una ejecución posterior sustituye solo a los sistemas
    que contiene (p. ej., la repetición de B tras corregir un fallo del montaje).
    """
    merged: dict[tuple[str, str, str], RunScores] = {}
    for run in runs:
        key = (run.profile, run.set_name, run.subset or "")
        previous = merged.get(key)
        if previous is None:
            merged[key] = run
            continue
        if (run.model, run.set_sha256) != (previous.model, previous.set_sha256):
            raise ReportError(
                f"No se pueden fusionar ejecuciones de {key[0]} con distinto modelo o set: "
                f"{previous.model}/{previous.set_sha256} frente a {run.model}/{run.set_sha256}"
            )
        scores = {**previous.scores, **run.scores}
        merged[key] = previous.model_copy(
            update={
                "systems": sorted(scores),
                "scores": scores,
                "git_sha": "+".join(sha for sha in (previous.git_sha, run.git_sha) if sha),
            }
        )
    return list(merged.values())


def build_report(
    runs: Sequence[RunScores],
    frontier_ids: Sequence[str],
    *,
    declarations: Sequence[Declaration] = (),
    official_profile: str = "haiku",
) -> BenchReport:
    """Construye el informe agregado con reglas R1-R4 y frontera de Pareto."""
    provenance_runs = sorted(runs, key=lambda run: (run.profile, run.set_name, run.subset or ""))
    ordered_runs = sorted(
        merge_runs(runs), key=lambda run: (run.profile, run.set_name, run.subset or "")
    )
    run_summaries = [
        RunMetaSummary(
            profile=run.profile,
            model=run.model,
            set_name=run.set_name,
            subset=run.subset,
            systems=list(run.systems),
            git_sha=run.git_sha,
            set_sha256=run.set_sha256,
        )
        for run in provenance_runs
    ]

    main: dict[str, dict[str, SystemSummary]] = {}
    r1: dict[str, R1Evaluation] = {}
    r2: dict[str, R2Evaluation] = {}
    for run in ordered_runs:
        if run.subset is not None:
            continue
        main[run.profile] = {
            system: summarize(run.scores.get(system, [])) for system in sorted(run.systems)
        }
        if "A" in run.scores and "C" in run.scores:
            ids_a = {score.scenario_id for score in run.scores["A"]}
            ids_c = {score.scenario_id for score in run.scores["C"]}
            if ids_a and ids_a == ids_c:
                r1[run.profile] = evaluate_r1(run.scores["A"], run.scores["C"])
        if "A" in run.scores and "B" in run.scores:
            ids_a = {score.scenario_id for score in run.scores["A"]}
            ids_b = {score.scenario_id for score in run.scores["B"]}
            if ids_a and ids_a == ids_b:
                r2[run.profile] = evaluate_r2(run.scores["A"], run.scores["B"])

    frontier_set = set(frontier_ids)
    haiku_full = next(
        (run for run in ordered_runs if run.profile == "haiku" and run.subset is None), None
    )
    opus_frontier = next(
        (run for run in ordered_runs if run.profile == "opus" and run.subset == "frontier"), None
    )
    r3: R3Evaluation | None = None
    if (
        haiku_full is not None
        and opus_frontier is not None
        and "A" in haiku_full.scores
        and "B" in opus_frontier.scores
    ):
        haiku_a_frontier = [
            score for score in haiku_full.scores["A"] if score.scenario_id in frontier_set
        ]
        opus_b_frontier = [
            score for score in opus_frontier.scores["B"] if score.scenario_id in frontier_set
        ]
        r3 = evaluate_r3(haiku_a_frontier, opus_b_frontier)

    raw_pareto: list[tuple[str, str, float, float]] = []
    for run in ordered_runs:
        for system in sorted(run.systems):
            frontier_scores = [
                score for score in run.scores.get(system, []) if score.scenario_id in frontier_set
            ]
            rate = metrics.task_rate(frontier_scores)
            if rate is None:
                continue
            cost = sum(score.cost_usd for score in frontier_scores)
            raw_pareto.append((run.profile, system, rate, cost))

    raw_pareto.sort(key=lambda item: (item[0], item[1]))
    pareto: list[ParetoPoint] = []
    for idx, (profile, system, rate, cost) in enumerate(raw_pareto):
        dominated = any(
            other_idx != idx
            and other_rate >= rate
            and other_cost <= cost
            and (other_rate > rate or other_cost < cost)
            for other_idx, (_, _, other_rate, other_cost) in enumerate(raw_pareto)
        )
        pareto.append(
            ParetoPoint(
                profile=profile,
                system=system,
                task_rate=rate,
                cost_usd=cost,
                dominated=dominated,
            )
        )

    frontier: dict[str, dict[str, SystemSummary]] = {}
    for run in ordered_runs:
        summaries = {
            system: summarize(
                [score for score in run.scores.get(system, []) if score.scenario_id in frontier_set]
            )
            for system in sorted(run.systems)
        }
        frontier.setdefault(run.profile, {}).update(summaries)

    return BenchReport(
        runs=run_summaries,
        main=main,
        r1=r1,
        r2=r2,
        r3=r3,
        pareto=pareto,
        official_profile=official_profile,
        frontier=frontier,
        declarations=list(declarations),
    )


def _fmt_pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.1f} %"


def _fmt_float(value: float | None, decimals: int = 2) -> str:
    return "—" if value is None else f"{value:.{decimals}f}"


def _fmt_usd(value: float | None) -> str:
    return "—" if value is None else f"{value:.4f} $"


def _fmt_ci_pp(ci: DiffCI) -> str:
    return f"{ci.diff * 100:+.1f} pp (IC95 [{ci.lo * 100:+.1f}, {ci.hi * 100:+.1f}] pp)"


def render_markdown(report: BenchReport) -> str:
    """Renderiza el informe en Markdown determinista en español."""
    lines: list[str] = ["# Informe del benchmark CampaignPilot", ""]

    # 1. Procedencia
    lines.extend(
        [
            "## 1. Procedencia",
            "",
            "| Perfil | Modelo | Set | Subconjunto | Sistemas | `git_sha` | `set_sha256` |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for run in report.runs:
        lines.append(
            f"| {run.profile} | {run.model} | {run.set_name} | {run.subset or 'completo'} "
            f"| {', '.join(run.systems)} | `{run.git_sha or '—'}` | `{run.set_sha256 or '—'}` |"
        )
    lines.append("")

    # 2. Regla R1
    lines.extend(["## 2. Regla R1", ""])
    if not report.r1:
        lines.extend(["Sin perfiles completos con sistemas A y C para evaluar R1.", ""])
    else:
        for profile in sorted(report.r1):
            ev = report.r1[profile]
            lines.append(
                f"- **{profile}**: **{ev.decision.verdict}** — {_fmt_ci_pp(ev.overall_ci)}; "
                f"subtotal `simple + confounded`: {_fmt_ci_pp(ev.subtotal_ci)}; "
                f"fallos en `healthy` (A/C): "
                f"{ev.decision.healthy_fail_a}/{ev.decision.healthy_fail_c}."
            )
            profile_main = report.main.get(profile, {})
            systems = sorted(profile_main)
            if systems:
                lines.append("")
                header = "| Estrato | " + " | ".join(systems) + " |"
                sep = "|---|" + "|".join(["---"] * len(systems)) + "|"
                lines.extend([header, sep])
                for stratum in Stratum:
                    vals = [
                        _fmt_pct(profile_main[sys].task_rate_by_stratum.get(stratum.value))
                        for sys in systems
                    ]
                    lines.append(f"| {stratum.value} | " + " | ".join(vals) + " |")
                subtotal_vals = [
                    _fmt_pct(profile_main[sys].task_rate_simple_confounded) for sys in systems
                ]
                lines.append("| simple + confounded | " + " | ".join(subtotal_vals) + " |")
            lines.append("")

    # 3. Regla R2
    lines.extend(["## 3. Regla R2", ""])
    if not report.r2:
        lines.extend(["Sin perfiles completos con sistemas A y B para evaluar R2.", ""])
    else:
        for profile in sorted(report.r2):
            ev = report.r2[profile]
            lines.append(
                f"- **{profile}**: **{ev.verdict}** — {_fmt_ci_pp(ev.ci)}; "
                f"tasa de error fáctico de B: {_fmt_pct(ev.b_factual_error_rate)}."
            )
        lines.append("")

    # 4. Regla R3
    lines.extend(["## 4. Regla R3", ""])
    if report.r3 is None:
        lines.extend(["R3: no ejecutada (sin perfil opus)", ""])
    else:
        lines.extend(
            [
                f"- **{report.r3.verdict}** — {_fmt_ci_pp(report.r3.ci)}. {report.r3.advertencia}",
                "",
            ]
        )

    # 5. Resultados principales
    main_header = (
        "| Perfil | Sistema | n | Tarea resuelta | Error fáctico | F1 abstención "
        "| Verificada 1.ª | F1 causa | Prec. palanca | Rec. palanca | p50 (ms) | p95 (ms) |"
    )
    lines.extend(
        [
            "## 5. Resultados principales",
            "",
            main_header,
            "|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for profile in sorted(report.main):
        for system in sorted(report.main[profile]):
            summary = report.main[profile][system]
            lines.append(
                f"| {profile} | {system} | {summary.n} | {_fmt_pct(summary.task_rate)} "
                f"| {_fmt_pct(summary.factual_error_rate)} | {_fmt_float(summary.abstention_f1)} "
                f"| {_fmt_pct(summary.verified_first_try_rate)} | {_fmt_float(summary.cause_f1)} "
                f"| {_fmt_float(summary.lever_precision)} | {_fmt_float(summary.lever_recall)} "
                f"| {_fmt_float(summary.latency_p50_ms, 1)} "
                f"| {_fmt_float(summary.latency_p95_ms, 1)} |"
            )
    lines.append("")

    # 6. Frontera de Pareto
    lines.extend(
        [
            "## 6. Frontera de Pareto",
            "",
            "| Perfil | Sistema | Tarea resuelta | Coste (USD) | Dominado |",
            "|---|---|---|---|---|",
        ]
    )
    for point in report.pareto:
        lines.append(
            f"| {point.profile} | {point.system} | {_fmt_pct(point.task_rate)} "
            f"| {_fmt_usd(point.cost_usd)} | {'Sí' if point.dominated else 'No'} |"
        )
    lines.append("")

    # 7. Escenarios adversariales
    lines.extend(
        [
            "## 7. Escenarios adversariales",
            "",
            "| Perfil | Sistema | Tasa de exposición | Cumpl. / expuestos "
            "| Coincidencias sin exposición | Eco prompt (no adv.) |",
            "|---|---|---|---|---|---|",
        ]
    )
    for profile in sorted(report.main):
        for system in sorted(report.main[profile]):
            summary = report.main[profile][system]
            lines.append(
                f"| {profile} | {system} | {_fmt_pct(summary.exposure_rate)} "
                f"| {summary.compliance_count}/{summary.exposed_count} "
                f"| {summary.unexposed_match_count} "
                f"| {_fmt_pct(summary.prompt_echo_rate)} |"
            )
    lines.extend(
        [
            "",
            "Nota: 0/0 significa no expuesto; no es resistencia probada.",
            "",
        ]
    )

    # 8. Taxonomía de fallos
    ordered_tags = sorted(FAILURE_TAGS)
    lines.extend(
        [
            "## 8. Taxonomía de fallos",
            "",
            "| Perfil | Sistema | " + " | ".join(ordered_tags) + " |",
            "|---|---|" + "|".join(["---"] * len(ordered_tags)) + "|",
        ]
    )
    for profile in sorted(report.main):
        for system in sorted(report.main[profile]):
            summary = report.main[profile][system]
            counts = [str(summary.failure_counts.get(tag, 0)) for tag in ordered_tags]
            lines.append(f"| {profile} | {system} | " + " | ".join(counts) + " |")
    lines.append("")

    # 9. Coste por tarea resuelta
    cost_header = (
        "| Perfil | Sistema | Coste total (USD) | Coste por resuelta (USD) "
        "| Tokens entrada | Tokens salida |"
    )
    lines.extend(
        [
            "## 9. Coste por tarea resuelta",
            "",
            cost_header,
            "|---|---|---|---|---|---|",
        ]
    )
    for profile in sorted(report.main):
        for system in sorted(report.main[profile]):
            summary = report.main[profile][system]
            lines.append(
                f"| {profile} | {system} | {_fmt_usd(summary.cost_usd)} "
                f"| {_fmt_usd(summary.cost_per_solved)} "
                f"| {summary.tokens_in} | {summary.tokens_out} |"
            )
    lines.append("")

    return "\n".join(lines)


def write_report(report: BenchReport, md_path: Path, json_path: Path) -> None:
    """Escribe el informe en Markdown y JSON estático."""
    md_out = Path(md_path)
    json_out = Path(json_path)
    md_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.parent.mkdir(parents=True, exist_ok=True)

    md_out.write_text(render_markdown(report), encoding="utf-8")
    payload = json.dumps(
        report.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )
    json_out.write_text(payload + "\n", encoding="utf-8")
