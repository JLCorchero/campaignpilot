"""Runner reproducible de evaluación para los sistemas A, B y C."""

import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from campaignpilot.agent.loop import AgentConfig
from campaignpilot.detector import DetectorConfig
from campaignpilot.scenarios import ScenarioSpec


class EvalSetError(ValueError):
    """Error al cargar o verificar la integridad de un set de evaluación."""


class RunMismatchError(ValueError):
    """La configuración actual no coincide con `run_meta.json` al reanudar."""


class EvalSet(BaseModel):
    """Conjunto de escenarios verificado con su hash combinado."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    specs: list[ScenarioSpec]
    sha256: str
    subset: str | None = None


class BenchProfile(BaseModel):
    """Metadatos del perfil y proveedor fijados para una ejecución."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    model: str
    provider_name: str
    route: str | None = None
    price_in: float
    price_out: float


class BenchSummary(BaseModel):
    """Resumen persistido en `run_summary.json` al finalizar o detenerse."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    completed: dict[str, int]
    expected: dict[str, int]
    cost_usd: float
    billed_calls: int
    stopped_reason: str | None = None


def load_eval_set(
    manifest_path: Path,
    set_name: str,
    subset: str | None = None,
) -> EvalSet:
    """Stub inicial de carga del set (Entrega 1: rojo)."""
    del manifest_path
    return EvalSet(name=set_name, specs=[], sha256="", subset=subset)


def run_bench(
    eval_set: EvalSet,
    profile: BenchProfile,
    provider: Any,
    out_dir: Path,
    *,
    systems: Sequence[str] = ("A", "B", "C"),
    git_sha: str,
    detector_config: DetectorConfig,
    agent_config: AgentConfig,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    backoff_s: tuple[float, ...] = (5.0, 15.0, 45.0),
) -> BenchSummary:
    """Stub inicial del runner de evaluación (Entrega 1: rojo)."""
    del (
        eval_set,
        profile,
        provider,
        out_dir,
        systems,
        git_sha,
        detector_config,
        agent_config,
        sleep,
        clock,
        backoff_s,
    )
    return BenchSummary(
        completed={},
        expected={},
        cost_usd=0.0,
        billed_calls=0,
        stopped_reason=None,
    )
