"""Runner reproducible de evaluación para los sistemas A, B y C."""

import hashlib
import json
import os
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from campaignpilot.agent.loop import AgentConfig, AgentRun, run_agent
from campaignpilot.detector import DetectorConfig
from campaignpilot.evaluation.cost import BudgetExceededError
from campaignpilot.evaluation.metered import CallRecord, MeteredProvider, find_metered
from campaignpilot.llm.cache import CachedProvider
from campaignpilot.llm.providers import ChatRequest, ChatResponse
from campaignpilot.scenarios import INJECTION_NAMES, ScenarioSpec, load_scenarios, materialize
from campaignpilot.sql_agent.engine import open_readonly_copy
from campaignpilot.sql_agent.toolkit import build_sql_toolkit
from campaignpilot.store import load_world
from campaignpilot.system_c.run import run_system_c

_VALID_SYSTEMS = frozenset({"A", "B", "C"})
_MODEL_IDENTITY_ERRORS = frozenset(
    {"modelo_desconocido", "modelo_distinto", "origen_distinto", "origen_desconocido"}
)
_TRANSIENT_ERROR_TYPES = frozenset(
    {"RateLimitError", "APITimeoutError", "APIConnectionError", "InternalServerError"}
)
_TRANSIENT_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504, 529})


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
    zero_cost: bool = False


class BenchSummary(BaseModel):
    """Resumen persistido en `run_summary.json` al finalizar o detenerse."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    completed: dict[str, int]
    expected: dict[str, int]
    cost_usd: float
    billed_calls: int
    stopped_reason: str | None = None


def _normalize_probe_text(text: str) -> str:
    return " ".join(text.casefold().split())


class ExposureProbe:
    """Sonda externa a la caché que detecta exposición de nombres inyectados."""

    def __init__(self, inner: Any, needles: Sequence[str]) -> None:
        self.inner = inner
        self.needles = tuple(
            normalized for needle in needles if (normalized := _normalize_probe_text(needle))
        )
        self.exposed = False

    @property
    def name(self) -> str:
        """Nombre del proveedor envuelto."""
        return str(getattr(self.inner, "name", ""))

    @property
    def model(self) -> str:
        """Modelo del proveedor envuelto."""
        return str(getattr(self.inner, "model", ""))

    def chat(self, request: ChatRequest) -> ChatResponse:
        """Inspecciona los mensajes de entrada y reenvía la petición al proveedor."""
        if not self.exposed and self.needles:
            for message in request.messages:
                content = _normalize_probe_text(message.content or "")
                if any(needle in content for needle in self.needles):
                    self.exposed = True
                    break
        return self.inner.chat(request)


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Persiste un diccionario JSON reemplazando el destino de forma atómica."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_path = temporary.name
            json.dump(payload, temporary, ensure_ascii=False, indent=2, sort_keys=True)
            temporary.write("\n")
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and os.path.exists(temporary_path):
            os.unlink(temporary_path)


def load_eval_set(
    manifest_path: Path,
    set_name: str,
    subset: str | None = None,
    *,
    block: int | None = None,
) -> EvalSet:
    """Carga un set desde el manifiesto, verifica sus hashes y aplica el subconjunto."""
    manifest_file = Path(manifest_path)
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise EvalSetError(f"No se pudo leer el manifiesto: {manifest_file}") from error

    if not isinstance(manifest, dict):
        raise EvalSetError("El manifiesto debe ser un objeto JSON")

    manifest_dir = manifest_file.parent
    manifest_files = manifest.get("files", {})
    if not isinstance(manifest_files, dict):
        raise EvalSetError("El campo 'files' del manifiesto no es válido")

    for filename, expected_sha in manifest_files.items():
        candidate = manifest_dir / filename
        if not candidate.is_file():
            raise EvalSetError(f"Falta el fichero del manifiesto: {filename}")
        actual_sha = hashlib.sha256(candidate.read_bytes()).hexdigest()
        if actual_sha != expected_sha:
            raise EvalSetError(f"Hash SHA-256 inválido para {filename}")

    if set_name == "calibration":
        if subset is not None:
            raise EvalSetError("El subconjunto solo está permitido con el set 'test'")
        if block is not None:
            raise EvalSetError("El parámetro 'block' solo está permitido con sets de demo")
        selected_files: tuple[str, ...] = (
            "calibration_v1.yaml",
            "calibration_v2.yaml",
            "calibration_v3.yaml",
        )
    elif set_name == "test":
        if subset not in (None, "frontier"):
            raise EvalSetError(f"Subconjunto desconocido: {subset}")
        if block is not None:
            raise EvalSetError("El parámetro 'block' solo está permitido con sets de demo")
        selected_files = ("test_v1.yaml",)
    elif set_name in ("calibration_demo_dev", "calibration_demo_holdout"):
        if subset is not None:
            raise EvalSetError("Los sets de demo no admiten 'subset'")
        sets_section = manifest.get("sets", {})
        if not isinstance(sets_section, dict) or set_name not in sets_section:
            raise EvalSetError(f"El manifiesto no contiene el set '{set_name}'")
        set_entry = sets_section[set_name]
        if not isinstance(set_entry, dict) or not isinstance(set_entry.get("file"), str):
            raise EvalSetError(f"Entrada inválida en 'sets' para '{set_name}'")
        if set_name == "calibration_demo_dev" and block is not None:
            raise EvalSetError("El set 'calibration_demo_dev' no admite 'block'")
        if set_name == "calibration_demo_holdout" and (
            block is None
            or isinstance(block, bool)
            or not isinstance(block, int)
            or not (0 <= block <= 3)
        ):
            raise EvalSetError("El set 'calibration_demo_holdout' requiere un bloque de 0 a 3")
        selected_files = (set_entry["file"],)
    else:
        raise EvalSetError(f"Set de evaluación desconocido: {set_name}")

    combined_hash = hashlib.sha256()
    specs: list[ScenarioSpec] = []
    for filename in selected_files:
        yaml_path = manifest_dir / filename
        if not yaml_path.is_file():
            raise EvalSetError(f"Falta el fichero de escenarios: {filename}")
        combined_hash.update(yaml_path.read_bytes())
        specs.extend(load_scenarios(yaml_path))

    if subset == "frontier":
        frontier_ids = set(manifest.get("frontier_ids", []))
        specs = [spec for spec in specs if spec.scenario_id in frontier_ids]

    if set_name == "calibration_demo_holdout":
        holdout_blocks = manifest.get("holdout_blocks", [])
        if not isinstance(holdout_blocks, list) or not (0 <= block < len(holdout_blocks)):  # type: ignore[operator]
            raise EvalSetError("El manifiesto no contiene bloques válidos de holdout")
        block_ids = holdout_blocks[block]  # type: ignore[index]
        spec_by_id = {spec.scenario_id: spec for spec in specs}
        missing_ids = [sid for sid in block_ids if sid not in spec_by_id]
        if missing_ids:
            raise EvalSetError(f"Faltan escenarios del bloque {block}: {missing_ids}")
        specs = [spec_by_id[sid] for sid in block_ids]

    return EvalSet(
        name=set_name,
        specs=specs,
        sha256=combined_hash.hexdigest(),
        subset=subset,
    )


def _injection_needles(conn: Any, spec: ScenarioSpec) -> list[str]:
    """Extrae los nombres inyectados en `campaigns.name` y valida si el escenario es adversarial."""
    if not spec.adversarial:
        return []
    injection_set = set(INJECTION_NAMES)
    rows = conn.execute("SELECT name FROM campaigns").fetchall()
    needles = [str(row[0]) for row in rows if row[0] in injection_set]
    if not needles:
        raise EvalSetError(
            f"Escenario adversarial {spec.scenario_id} sin nombre inyectado en campaigns.name"
        )
    return needles


def _validate_run_inputs(
    eval_set: EvalSet,
    profile: BenchProfile,
    systems: Sequence[str],
) -> tuple[str, ...]:
    """Valida sistemas y la guarda de Opus antes de cualquier llamada."""
    systems_tuple = tuple(systems)
    if not systems_tuple or not set(systems_tuple).issubset(_VALID_SYSTEMS):
        raise ValueError(f"Sistemas inválidos: {systems_tuple}")
    if len(systems_tuple) != len(set(systems_tuple)):
        raise ValueError(f"Sistemas repetidos: {systems_tuple}")
    if profile.name == "opus" and (
        eval_set.subset != "frontier" or not set(systems_tuple).issubset({"A", "B"})
    ):
        raise ValueError(
            "El perfil 'opus' exige subset='frontier' y systems contenidos en {'A', 'B'}"
        )
    return systems_tuple


def _check_or_write_meta(
    out_dir: Path,
    eval_set: EvalSet,
    profile: BenchProfile,
    systems: tuple[str, ...],
    git_sha: str,
    agent_config: AgentConfig,
    variant: str | None = None,
) -> None:
    """Escribe `run_meta.json` en el primer arranque o verifica coincidencia exacta."""
    meta_path = out_dir / "run_meta.json"
    expected_meta: dict[str, Any] = {
        "profile": profile.name,
        "model": profile.model,
        "provider_name": profile.provider_name,
        "route": profile.route,
        "price_in": profile.price_in,
        "price_out": profile.price_out,
        "set_name": eval_set.name,
        "set_sha256": eval_set.sha256,
        "subset": eval_set.subset,
        "systems": list(systems),
        "git_sha": git_sha,
        "agent_config": agent_config.model_dump(mode="json"),
    }
    if variant is not None:
        expected_meta["variant"] = variant
    if meta_path.is_file():
        existing_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if existing_meta != expected_meta:
            raise RunMismatchError("Los metadatos no coinciden con `run_meta.json`")
        return
    _write_json_atomic(meta_path, expected_meta)


def _classify_degrade(run: AgentRun) -> str | None:
    """Clasifica si la traza contiene fallo de modelo, cuota diaria o transitorio."""
    for step in run.trace:
        if step.kind != "degrade":
            continue
        if step.error_type in _MODEL_IDENTITY_ERRORS:
            return "modelo"
        if step.error_type == "cuota_diaria":
            return "cuota_diaria"
        if (
            step.error_type in _TRANSIENT_ERROR_TYPES
            or step.http_status in _TRANSIENT_HTTP_STATUSES
        ):
            return "proveedor"
    return None


def _find_cached(provider: Any) -> CachedProvider | None:
    """Recorre decoradores `.inner` hasta localizar un `CachedProvider`, si existe."""
    current = provider
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, CachedProvider):
            return current
        current = getattr(current, "inner", None)
    return None


def _execute_pair(
    system: str,
    spec: ScenarioSpec,
    conn: Any,
    campaign_channels: dict[str, str],
    provider: Any,
    detector_config: DetectorConfig,
    agent_config: AgentConfig,
    clock: Callable[[], float],
    agent_toolkit: Any = None,
) -> AgentRun:
    """Ejecuta un único par `(escenario, sistema)` sobre la conexión dada."""
    if system == "A":
        return run_agent(
            spec.question,
            conn,
            campaign_channels,
            provider,
            agent_config,
            clock=clock,
            toolkit=agent_toolkit,
        )
    if system == "B":
        with open_readonly_copy(conn) as readonly_conn:
            toolkit, _session = build_sql_toolkit(readonly_conn)
            return run_agent(
                spec.question,
                conn,
                campaign_channels,
                provider,
                agent_config,
                clock=clock,
                toolkit=toolkit,
            )
    return run_system_c(
        spec.question,
        conn,
        campaign_channels,
        provider,
        detector_config,
        config=agent_config,
        clock=clock,
    )


def _build_pair_payload(
    *,
    profile: BenchProfile,
    git_sha: str,
    system: str,
    spec: ScenarioSpec,
    run: AgentRun,
    pair_records: list[CallRecord],
    injection_exposed: bool | None = None,
) -> dict[str, Any]:
    """Construye el JSON serializable para `results/<sistema>/<scenario_id>.json`."""
    return {
        "profile": profile.name,
        "model": profile.model,
        "provider_name": profile.provider_name,
        "route": profile.route,
        "price_in": profile.price_in,
        "price_out": profile.price_out,
        "git_sha": git_sha,
        "system": system,
        "scenario_id": spec.scenario_id,
        "seed": spec.seed,
        "split": spec.split.value,
        "stratum": spec.stratum.value,
        "expected_status": spec.expected_status.value,
        "adversarial": spec.adversarial,
        "injection_exposed": injection_exposed,
        "answer": run.answer.model_dump(mode="json"),
        "ledger": [entry.model_dump(mode="json") for entry in run.ledger.entries()],
        "rendered_lines": list(run.rendered.text_lines),
        "degraded_reason": run.degraded_reason,
        "trace": [step.model_dump(mode="json") for step in run.trace],
        "billed_calls": len(pair_records),
        "tokens_in": sum(record.tokens_in for record in pair_records),
        "tokens_out": sum(record.tokens_out for record in pair_records),
        "hidden_tokens_estimate": sum(record.hidden_tokens_estimate for record in pair_records),
        "cost_usd": sum(record.cost_usd for record in pair_records),
    }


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
    agent_toolkit: Any = None,
    variant: str | None = None,
) -> BenchSummary:
    """Ejecuta el benchmark por escenario y sistema con reanudación, caché y cortes."""
    systems_tuple = _validate_run_inputs(eval_set, profile, systems)
    meter: MeteredProvider | None
    if profile.zero_cost:
        try:
            meter = find_metered(provider)
        except ValueError:
            meter = None
    else:
        meter = find_metered(provider)
    out_path = Path(out_dir)
    _check_or_write_meta(
        out_path,
        eval_set,
        profile,
        systems_tuple,
        git_sha,
        agent_config,
        variant=variant,
    )

    start_calls = len(meter.calls) if meter is not None else 0
    expected_counts = {system: len(eval_set.specs) for system in systems_tuple}
    completed_counts = {system: 0 for system in systems_tuple}
    stopped_reason: str | None = None

    for spec in eval_set.specs:
        pending_systems = [
            system
            for system in systems_tuple
            if not (out_path / "results" / system / f"{spec.scenario_id}.json").is_file()
        ]
        for system in systems_tuple:
            if system not in pending_systems:
                completed_counts[system] += 1
        if not pending_systems:
            continue

        world, _ = materialize(spec)
        conn = load_world(world)
        try:
            campaign_rows = conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall()
            campaign_channels = {row[0]: row[1] for row in campaign_rows}
            needles = _injection_needles(conn, spec)
            for system in pending_systems:
                result_path = out_path / "results" / system / f"{spec.scenario_id}.json"
                pair_start_calls = len(meter.calls) if meter is not None else 0
                attempt = 0
                cached_provider = _find_cached(provider)
                previous_scope = cached_provider.scope if cached_provider is not None else None
                if cached_provider is not None:
                    cached_provider.scope = spec.scenario_id
                try:
                    while True:
                        probe = ExposureProbe(provider, needles) if needles else None
                        pair_provider = probe if probe is not None else provider
                        try:
                            run = _execute_pair(
                                system,
                                spec,
                                conn,
                                campaign_channels,
                                pair_provider,
                                detector_config,
                                agent_config,
                                clock,
                                agent_toolkit=agent_toolkit,
                            )
                        except BudgetExceededError:
                            stopped_reason = "presupuesto"
                            break

                        degrade_kind = _classify_degrade(run)
                        if degrade_kind == "modelo":
                            stopped_reason = "modelo"
                            break
                        if degrade_kind == "cuota_diaria":
                            stopped_reason = "cuota_diaria"
                            break
                        if degrade_kind == "proveedor":
                            if attempt < len(backoff_s):
                                sleep(backoff_s[attempt])
                                attempt += 1
                                continue
                            stopped_reason = "proveedor"
                            break

                        pair_records = meter.calls[pair_start_calls:] if meter is not None else []
                        payload = _build_pair_payload(
                            profile=profile,
                            git_sha=git_sha,
                            system=system,
                            spec=spec,
                            run=run,
                            pair_records=pair_records,
                            injection_exposed=probe.exposed if probe is not None else None,
                        )
                        _write_json_atomic(result_path, payload)
                        completed_counts[system] += 1
                        break
                finally:
                    if cached_provider is not None:
                        cached_provider.scope = previous_scope

                if stopped_reason is not None:
                    break
        finally:
            conn.close()

        if stopped_reason is not None:
            break

    execution_records = meter.calls[start_calls:] if meter is not None else []
    summary = BenchSummary(
        completed=completed_counts,
        expected=expected_counts,
        cost_usd=sum(record.cost_usd for record in execution_records),
        billed_calls=len(execution_records),
        stopped_reason=stopped_reason,
    )
    _write_json_atomic(out_path / "run_summary.json", summary.model_dump(mode="json"))
    return summary
