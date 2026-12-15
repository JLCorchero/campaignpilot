"""CLI de calibración de la demo a coste 0 € con Groq (`demo_groq`)."""

import argparse
import hashlib
import json
import os
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from campaignpilot.detector import load_detector_config
from campaignpilot.evaluation.demo_profile import (
    DEMO_AGENT_CONFIG,
    build_demo_paid_provider,
    build_demo_provider,
    build_demo_toolkit,
    make_demo_bench_profile,
    validate_demo_run,
)
from campaignpilot.evaluation.runner import EvalSet, load_eval_set, run_bench
from campaignpilot.llm.cache import CachedProvider
from campaignpilot.llm.pacing import PacedProvider
from campaignpilot.llm.providers import ChatRequest, ChatResponse

_REPO_ROOT = Path(__file__).resolve().parents[1]
ROOT = _REPO_ROOT
_SET_MAP = {
    "dev": "calibration_demo_dev",
    "holdout": "calibration_demo_holdout",
}
_AGENT_FINGERPRINT_PATHS = (
    "src/campaignpilot/agent/catalog.py",
    "src/campaignpilot/agent/loop.py",
    "src/campaignpilot/agent/prompts.py",
    "src/campaignpilot/agent/tools.py",
    "src/campaignpilot/agent/verifier.py",
    "src/campaignpilot/agent/evidence.py",
    "src/campaignpilot/agent/render.py",
    "src/campaignpilot/llm/providers.py",
    "src/campaignpilot/llm/pacing.py",
    "src/campaignpilot/llm/cache.py",
    "src/campaignpilot/evaluation/demo_profile.py",
)


class _CallCounter:
    """Cuenta invocaciones delegando `inner` para separar aciertos de caché y red."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.calls = 0

    @property
    def cache_extra(self) -> Any:
        """Propaga `cache_extra` del proveedor envuelto."""
        return getattr(self.inner, "cache_extra", None)

    def chat(self, req: ChatRequest) -> ChatResponse:
        """Registra la llamada y delega en `inner.chat`."""
        self.calls += 1
        return self.inner.chat(req)


def _project_path(value: str) -> Path:
    """Interpreta rutas relativas desde la raíz del proyecto."""
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def compute_agent_fingerprint(
    root: Path = ROOT,
    paths: Sequence[str | Path] | None = None,
) -> str:
    """Calcula la huella SHA-256 de identidad del agente y proveedor."""
    hasher = hashlib.sha256()
    target_paths = _AGENT_FINGERPRINT_PATHS if paths is None else paths
    for rel in target_paths:
        rel_path = Path(rel)
        full_path = rel_path if rel_path.is_absolute() else root / rel_path
        if not full_path.is_file() and paths is None:
            full_path = _REPO_ROOT / rel_path
        hasher.update(rel_path.as_posix().encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(full_path.read_bytes())
        hasher.update(b"\0")
    return f"agent-{hasher.hexdigest()}"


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
    parser.add_argument(
        "--provider",
        choices=("groq_free", "openrouter_groq"),
        default="groq_free",
    )
    parser.add_argument("--canary", type=int, default=None)
    args = parser.parse_args(list(argv) if argv is not None else None)

    full_set_name = _SET_MAP[args.set_name]
    if args.half is not None and (args.set_name != "holdout" or args.block is None):
        parser.error("--half solo es válido con --set holdout y --block")
    try:
        validate_demo_run(full_set_name, ("A",), block=args.block)
    except ValueError as error:
        parser.error(str(error))

    suffix = "-orq" if args.provider == "openrouter_groq" else ""
    if args.canary is not None and args.set_name == "dev":
        default_out = f"data/demo_calibration/runs/dev-{args.variant}{suffix}-canary"
    elif args.set_name == "dev":
        default_out = f"data/demo_calibration/runs/dev-{args.variant}{suffix}"
    else:
        default_out = f"data/demo_calibration/runs/holdout-b{args.block}-{args.variant}{suffix}"
    out_dir = _project_path(args.out or default_out)
    cache_dir = _project_path(args.cache)

    try:
        if args.provider == "openrouter_groq":
            raw = build_demo_paid_provider(os.environ)
            profile = make_demo_bench_profile("demo_openrouter_groq")
        else:
            raw = build_demo_provider(os.environ)
            profile = make_demo_bench_profile("demo_groq")
        paced = PacedProvider(raw, min_interval_s=args.min_interval)
        miss_counter = _CallCounter(paced)
        provider = _CallCounter(CachedProvider(miss_counter, cache_dir))
        toolkit = build_demo_toolkit(args.variant)
        eval_set = load_eval_set(
            ROOT / "eval" / "scenarios" / "manifest_demo_v1.json",
            full_set_name,
            block=args.block,
        )
        if args.half is not None:
            start = args.half * 5
            eval_set = EvalSet(
                name=eval_set.name,
                specs=eval_set.specs[start : start + 5],
                sha256=eval_set.sha256,
                subset=eval_set.subset,
            )
        git_head = _git_head_sha()
        agent_fingerprint = compute_agent_fingerprint(root=ROOT)
        started_at_utc = datetime.now(UTC).isoformat()
        summary = run_bench(
            eval_set,
            profile,
            provider,
            out_dir,
            systems=("A",),
            git_sha=agent_fingerprint,
            detector_config=load_detector_config(),
            agent_config=DEMO_AGENT_CONFIG,
            agent_toolkit=toolkit,
            variant=args.variant,
        )
        finished_at_utc = datetime.now(UTC).isoformat()
    except (ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))

    session_entry = {
        "started_at_utc": started_at_utc,
        "finished_at_utc": finished_at_utc,
        "git_head": git_head,
        "agent_fingerprint": agent_fingerprint,
        "variant": args.variant,
        "set": args.set_name,
        "block": args.block,
        "half": args.half,
        "stopped_reason": summary.stopped_reason,
        "completed": summary.completed,
        "http_calls": paced.http_calls,
        "cache_hits": max(0, provider.calls - miss_counter.calls),
        "models_seen": sorted(getattr(raw, "models_seen", set())),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "sessions.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(session_entry, ensure_ascii=False) + "\n")

    if summary.stopped_reason == "cuota_diaria":
        retry_s = paced.last_retry_after_s
        if retry_s is not None:
            print(
                f"Cupo diario de Groq agotado: reanuda cuando se recargue "
                f"(retry-after ≈ {retry_s:.0f} s); el progreso está en la caché"
            )
        else:
            print(
                "Cupo diario de Groq agotado: reanuda cuando se recargue; "
                "el progreso está en la caché"
            )
        return

    print(
        f"Calibración de demo terminada: completados={summary.completed}, "
        f"coste={summary.cost_usd:.6f} USD, detenido={summary.stopped_reason}"
    )


if __name__ == "__main__":
    main()
