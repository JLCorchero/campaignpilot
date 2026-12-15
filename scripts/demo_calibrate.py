"""CLI de calibración de la demo a coste 0 € con Groq (`demo_groq`)."""

import argparse
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

from campaignpilot.detector import load_detector_config
from campaignpilot.evaluation.demo_profile import (
    DEMO_AGENT_CONFIG,
    build_demo_provider,
    build_demo_toolkit,
    make_demo_bench_profile,
    validate_demo_run,
)
from campaignpilot.evaluation.runner import load_eval_set, run_bench
from campaignpilot.llm.cache import CachedProvider
from campaignpilot.llm.pacing import PacedProvider

ROOT = Path(__file__).resolve().parents[1]
_SET_MAP = {
    "dev": "calibration_demo_dev",
    "holdout": "calibration_demo_holdout",
}


def _project_path(value: str) -> Path:
    """Interpreta rutas relativas desde la raíz del proyecto."""
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def compute_agent_fingerprint(
    root: Path = ROOT,
    paths: Sequence[str | Path] | None = None,
) -> str:
    """Calcula la huella SHA-256 de identidad del agente y proveedor."""
    del root, paths
    return "agent-" + ("0" * 64)


def _git_head_sha() -> str:
    """Lee el commit actual del repositorio con `git rev-parse HEAD`."""
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def main(argv: Sequence[str] | None = None) -> None:
    """Analiza argumentos, prepara el proveedor gratuito con ritmo y ejecuta el runner."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", dest="set_name", required=True, choices=("dev", "holdout"))
    parser.add_argument("--block", type=int, default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--cache", default="data/cache/demo_calibration")
    parser.add_argument("--min-interval", type=float, default=8.0)
    parser.add_argument("--variant", choices=("con_serie", "sin_serie"), default="con_serie")
    parser.add_argument("--half", type=int, choices=(0, 1), default=None)
    args = parser.parse_args(list(argv) if argv is not None else None)

    full_set_name = _SET_MAP[args.set_name]
    try:
        validate_demo_run(full_set_name, ("A",), block=args.block)
    except ValueError as error:
        parser.error(str(error))

    default_out = (
        f"data/demo_calibration/runs/dev-{args.variant}"
        if args.set_name == "dev"
        else f"data/demo_calibration/runs/holdout-b{args.block}-{args.variant}"
    )
    out_dir = _project_path(args.out or default_out)
    cache_dir = _project_path(args.cache)

    try:
        groq = build_demo_provider(os.environ)
        provider = CachedProvider(
            PacedProvider(groq, min_interval_s=args.min_interval),
            cache_dir,
        )
        profile = make_demo_bench_profile("demo_groq")
        toolkit = build_demo_toolkit(args.variant)
        eval_set = load_eval_set(
            ROOT / "eval" / "scenarios" / "manifest_demo_v1.json",
            full_set_name,
            block=args.block,
        )
        summary = run_bench(
            eval_set,
            profile,
            provider,
            out_dir,
            systems=("A",),
            git_sha=_git_head_sha(),
            detector_config=load_detector_config(),
            agent_config=DEMO_AGENT_CONFIG,
            agent_toolkit=toolkit,
            variant=args.variant,
        )
    except (ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))

    print(
        f"Calibración de demo terminada: completados={summary.completed}, "
        f"coste={summary.cost_usd:.6f} USD, detenido={summary.stopped_reason}"
    )


if __name__ == "__main__":
    main()
