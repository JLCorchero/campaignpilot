"""API HTTP de la demo (T4.3): salud, lista de escenarios y preguntas precalculadas o en vivo."""

import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, StringConstraints

from campaignpilot.agent.loop import AgentRun, run_agent
from campaignpilot.agent.render import render_segments
from campaignpilot.api.limits import LiveLimiter, client_ip
from campaignpilot.contracts import AnswerStatus
from campaignpilot.llm.providers import Provider
from campaignpilot.scenarios import ScenarioSpec, load_scenarios, materialize
from campaignpilot.store import load_world

_LIMIT_MESSAGE = (
    "Se ha alcanzado el límite de preguntas en vivo de hoy. Prueba el modo precalculado."
)
_DAILY_QUOTA_MESSAGE = (
    "El modelo gratuito ha agotado su cupo de hoy y el respaldo no está disponible. "
    "Prueba el modo precalculado."
)
_BUSY_MESSAGE = (
    "El modelo está saturado en este momento. Vuelve a intentarlo en un minuto "
    "o prueba el modo precalculado."
)
_CLOSED_LIST_MESSAGE = "El escenario solicitado no existe."
_MISSING_PRECOMPUTED_MESSAGE = "No hay respuesta precalculada para este escenario."
_NO_LIVE_MESSAGE = "El modo en vivo no está disponible en este despliegue."


class ApiConfig(BaseModel):
    """Configuración inmutable de la API; sin secretos."""

    model_config = ConfigDict(frozen=True)

    allowed_origin: str = "http://localhost:5173"
    trusted_proxies: frozenset[str] = frozenset()
    scenarios_path: Path
    precomputed_dir: Path
    counter_path: Path
    daily_limit: int = 15
    per_ip_limit: int = 3


class AskRequest(BaseModel):
    """Cuerpo de una pregunta: escenario de la lista cerrada, texto y modo."""

    scenario_id: str
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    mode: Literal["precomputed", "live"]


class AskResponse(BaseModel):
    """Respuesta pública: solo texto renderizado, evidencias citadas y traza saneada."""

    scenario_id: str
    mode: Literal["precomputed", "live"]
    status: AnswerStatus
    text_lines: list[str]
    segments: list[list[dict[str, str | None]]] = []
    actions: list[str]
    evidences: list[dict[str, Any]]
    trace: list[dict[str, Any]]
    degraded_reason: str | None


def _cited_evidence_ids(answer: Any) -> list[str]:
    """IDs citados en claims y acciones, sin duplicados y en orden de primera aparición."""
    ordered: list[str] = []
    candidates = [ref.evidence_id for claim in answer.claims for ref in claim.refs]
    candidates += [eid for action in answer.actions for eid in action.evidence_ids]
    for evidence_id in candidates:
        if evidence_id not in ordered:
            ordered.append(evidence_id)
    return ordered


def response_from_run(scenario_id: str, mode: str, run: Any) -> AskResponse:
    """Construye la respuesta pública a partir de una ejecución del agente."""
    evidences = [
        run.ledger.get(evidence_id).model_dump(mode="json")
        for evidence_id in _cited_evidence_ids(run.answer)
    ]
    return AskResponse(
        scenario_id=scenario_id,
        mode=mode,
        status=run.answer.status,
        text_lines=list(run.rendered.text_lines),
        segments=[
            [
                {"text": segment.text, "evidence_id": segment.evidence_id}
                for segment in render_segments(claim, run.ledger)
            ]
            for claim in run.answer.claims
        ],
        actions=list(run.rendered.actions),
        evidences=evidences,
        trace=[step.model_dump(mode="json") for step in run.trace],
        degraded_reason=run.degraded_reason,
    )


def _provider_limit_message(run: AgentRun) -> str | None:
    """Mensaje 429 si la ejecución se degradó tras un 429 de algún proveedor de la cadena.

    Distingue la cuota diaria agotada de la saturación temporal (límite por minuto), aunque
    el último error sea del respaldo (p. ej. 402 o 404 de OpenRouter). Sin 429, `None`.
    """
    if not any(step.kind == "degrade" for step in run.trace):
        return None
    limited = [
        step
        for step in run.trace
        if step.kind in ("degrade", "fallback") and step.http_status == 429
    ]
    if not limited:
        return None
    if any(step.error_type == "cuota_diaria" for step in limited):
        return _DAILY_QUOTA_MESSAGE
    return _BUSY_MESSAGE


def create_app(
    config: ApiConfig,
    provider_factory: Callable[[], Provider] | None,
    today: Callable[[], date] = date.today,
) -> FastAPI:
    """Crea la aplicación FastAPI con la lista cerrada de escenarios cargada una sola vez."""
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[config.allowed_origin],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    scenarios: dict[str, ScenarioSpec] = {
        spec.scenario_id: spec for spec in load_scenarios(config.scenarios_path)
    }
    limiter = LiveLimiter(
        config.counter_path,
        daily_limit=config.daily_limit,
        per_ip_limit=config.per_ip_limit,
        today=today,
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/scenarios")
    def list_scenarios() -> list[dict[str, str]]:
        return [
            {
                "scenario_id": spec.scenario_id,
                "question": spec.question,
                "stratum": spec.stratum.value,
            }
            for spec in scenarios.values()
        ]

    @app.post("/api/ask", response_model=AskResponse)
    def ask(body: AskRequest, request: Request) -> AskResponse:
        if body.scenario_id not in scenarios:
            raise HTTPException(status_code=404, detail=_CLOSED_LIST_MESSAGE)
        if body.mode == "precomputed":
            return _precomputed(body)
        return _live(body, request)

    def _precomputed(body: AskRequest) -> AskResponse:
        path = config.precomputed_dir / f"{body.scenario_id}.json"
        if not path.is_file():
            raise HTTPException(status_code=404, detail=_MISSING_PRECOMPUTED_MESSAGE)
        return AskResponse.model_validate(json.loads(path.read_text(encoding="utf-8")))

    def _live(body: AskRequest, request: Request) -> AskResponse:
        if provider_factory is None:
            raise HTTPException(status_code=503, detail=_NO_LIVE_MESSAGE)
        ip = client_ip(request, config.trusted_proxies)
        if not limiter.try_acquire(ip):
            raise HTTPException(status_code=429, detail=_LIMIT_MESSAGE)
        world, _ = materialize(scenarios[body.scenario_id])
        conn = load_world(world)
        try:
            channels = dict(conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall())
            run = run_agent(body.question, conn, channels, provider_factory())
        finally:
            conn.close()
        limit_message = _provider_limit_message(run)
        if limit_message is not None:
            raise HTTPException(status_code=429, detail=limit_message)
        return response_from_run(body.scenario_id, "live", run)

    return app
