"""Ejecuta el canario T5.0b.

Exporta ``EVAL_ANTHROPIC_API_KEY`` y/o ``EVAL_OPENROUTER_API_KEY`` antes de
ejecutar el script. No carga `.env`: las claves se leen únicamente del entorno.
"""

import argparse
import os
from pathlib import Path

from campaignpilot.evaluation.canary import (
    BENCH_AGENT_CONFIG,
    CANARY_CAPS_USD,
    CANARY_GLOBAL_CAP_USD,
    CANARY_PLAN,
    build_profile,
    run_canary,
)
from campaignpilot.evaluation.cost import CostLedger
from campaignpilot.evaluation.metered import MeteredProvider
from campaignpilot.llm.cache import CachedProvider

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROFILES = "haiku,gpt_oss,opus"
_VALID_PROFILES = {"haiku", "gpt_oss", "opus"}


def _project_path(value: str) -> Path:
    """Interpreta rutas relativas desde la raíz del proyecto."""
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def main() -> None:
    """Prepara una única cadena medida y cacheada por perfil y ejecuta el canario."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", default=DEFAULT_PROFILES)
    parser.add_argument("--out", default="data/bench/canary.json")
    parser.add_argument("--cost", default="data/bench/cost.json")
    parser.add_argument("--cache", default="data/cache/bench")
    args = parser.parse_args()

    profiles = [name.strip() for name in args.profiles.split(",") if name.strip()]
    unknown = sorted(set(profiles) - _VALID_PROFILES)
    if not profiles:
        parser.error("--profiles debe incluir al menos un perfil")
    if unknown:
        parser.error(f"Perfiles desconocidos: {', '.join(unknown)}")
    if len(profiles) != len(set(profiles)):
        parser.error("--profiles no puede repetir perfiles")

    cost_path = _project_path(args.cost)
    ledger = CostLedger(cost_path, CANARY_CAPS_USD, CANARY_GLOBAL_CAP_USD)
    cache_dir = _project_path(args.cache)
    providers = {}
    try:
        for profile in profiles:
            raw_provider = build_profile(profile, os.environ)
            metered = MeteredProvider(raw_provider, ledger)
            providers[profile] = CachedProvider(metered, cache_dir)
        plan = tuple(
            (profile, scenario_id) for profile, scenario_id in CANARY_PLAN if profile in profiles
        )
        report = run_canary(
            plan,
            providers,
            ROOT / "eval" / "scenarios" / "scenarios_v0.yaml",
            _project_path(args.out),
            BENCH_AGENT_CONFIG,
        )
    except ValueError as error:
        parser.error(str(error))

    print(
        f"Canario terminado: coste={report['total_cost_usd']:.6f} USD, "
        f"filas={len(report['rows'])}, detenido={report['stopped_reason']}"
    )


if __name__ == "__main__":
    main()
