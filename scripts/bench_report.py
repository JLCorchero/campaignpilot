"""CLI para puntuar ejecuciones y generar el anexo BENCHMARK_ANEXO.md y benchmark.json."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from campaignpilot.evaluation.report import (
    ReportError,
    RunScores,
    build_report,
    load_declarations,
    score_run,
    write_report,
)
from campaignpilot.evaluation.runner import EvalSetError, load_eval_set

ROOT = Path(__file__).resolve().parents[1]


def _project_path(value: str) -> Path:
    """Interpreta rutas relativas desde la raíz del proyecto."""
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


DEFAULT_MD_PATH = "eval/reports/BENCHMARK_ANEXO.md"
"""Anexo generado; la narrativa de `BENCHMARK.md` se escribe a mano y nunca se sobrescribe."""


def main(argv: Sequence[str] | None = None) -> None:
    """Punto de entrada de la CLI de generación de informes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", nargs="+", required=True)
    parser.add_argument("--manifest", default="eval/scenarios/manifest_v1.json")
    parser.add_argument("--md", default=DEFAULT_MD_PATH)
    parser.add_argument("--json", dest="json_path", default="eval/reports/benchmark.json")
    parser.add_argument("--declarations", default="eval/reports/benchmark_declarations.json")
    args = parser.parse_args(list(argv) if argv is not None else None)

    manifest_path = _project_path(args.manifest)
    md_path = _project_path(args.md)
    json_path = _project_path(args.json_path)

    try:
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        frontier_ids = list(manifest_data.get("frontier_ids", []))

        scored_runs: list[RunScores] = []
        for raw_run in args.runs:
            run_dir = _project_path(raw_run)
            meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
            eval_set = load_eval_set(
                manifest_path,
                str(meta["set_name"]),
                subset=meta.get("subset"),
            )
            scored_runs.append(score_run(run_dir, eval_set))

        declarations = load_declarations(_project_path(args.declarations))
        report = build_report(scored_runs, frontier_ids, declarations=declarations)
        write_report(report, md_path, json_path)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, EvalSetError, ReportError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
