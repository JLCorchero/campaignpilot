"""CLI para ejecutar evaluaciones (`calibration` y `test`) desde el manifiesto."""

import argparse
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

from campaignpilot.detector import load_detector_config
from campaignpilot.evaluation.canary import (
    BENCH_AGENT_CONFIG,
    CANARY_CAPS_USD,
    CANARY_GLOBAL_CAP_USD,
    build_profile,
)
from campaignpilot.evaluation.cost import CostLedger
from campaignpilot.evaluation.metered import MeteredProvider
from campaignpilot.evaluation.runner import BenchProfile, load_eval_set, run_bench
from campaignpilot.llm.cache import CachedProvider

ROOT = Path(__file__).resolve().parents[1]
_VALID_PROFILES = ("haiku", "gpt_oss", "opus")
_VALID_SETS = ("calibration", "test")
_VALID_SYSTEMS = {"A", "B", "C"}


def _project_path(value: str) -> Path:
    """Interpreta rutas relativas desde la raíz del proyecto."""
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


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
    """Analiza argumentos, prepara proveedor con caché/coste y ejecuta el runner."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, choices=_VALID_PROFILES)
    parser.add_argument("--set", dest="set_name", required=True, choices=_VALID_SETS)
    parser.add_argument("--subset", choices=("frontier",), default=None)
    parser.add_argument("--systems", default="A,B,C")
    parser.add_argument("--out", default=None)
    parser.add_argument("--cost", default="data/bench/cost.json")
    parser.add_argument("--cache", default="data/cache/bench")
    args = parser.parse_args(list(argv) if argv is not None else None)

    systems = tuple(item.strip() for item in args.systems.split(",") if item.strip())
    if not systems or not set(systems).issubset(_VALID_SYSTEMS):
        parser.error(f"Sistemas inválidos: {args.systems}")
    if len(systems) != len(set(systems)):
        parser.error(f"Sistemas repetidos: {args.systems}")
    if args.set_name == "calibration" and args.subset is not None:
        parser.error("--subset solo está permitido con --set test")
    if args.profile == "opus" and (
        args.subset != "frontier" or not set(systems).issubset({"A", "B"})
    ):
        parser.error("El perfil 'opus' exige --subset frontier y --systems dentro de A,B")

    default_out = f"data/bench/runs/{args.profile}-{args.set_name}" + (
        "-frontier" if args.subset == "frontier" else ""
    )
    out_dir = _project_path(args.out or default_out)
    cost_path = _project_path(args.cost)
    cache_dir = _project_path(args.cache)

    try:
        raw_provider = build_profile(args.profile, os.environ)
        ledger = CostLedger(cost_path, CANARY_CAPS_USD, CANARY_GLOBAL_CAP_USD)
        provider = CachedProvider(MeteredProvider(raw_provider, ledger), cache_dir)
        profile = BenchProfile(
            name=args.profile,
            model=raw_provider.model,
            provider_name=raw_provider.name,
            route=getattr(raw_provider, "route", None),
            price_in=raw_provider.price_in_usd_per_mtok,
            price_out=raw_provider.price_out_usd_per_mtok,
        )
        eval_set = load_eval_set(
            ROOT / "eval" / "scenarios" / "manifest_v1.json",
            args.set_name,
            subset=args.subset,
        )
        summary = run_bench(
            eval_set,
            profile,
            provider,
            out_dir,
            systems=systems,
            git_sha=_git_head_sha(),
            detector_config=load_detector_config(),
            agent_config=BENCH_AGENT_CONFIG,
        )
    except (ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))

    print(
        f"Benchmark terminado: completados={summary.completed}, "
        f"coste={summary.cost_usd:.6f} USD, llamadas={summary.billed_calls}, "
        f"detenido={summary.stopped_reason}"
    )


if __name__ == "__main__":
    main()
