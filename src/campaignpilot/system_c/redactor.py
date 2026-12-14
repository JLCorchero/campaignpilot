"""Redactor LLM acotado y plantilla determinista del sistema C."""

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.loop import TraceStep, _schema_issues
from campaignpilot.agent.prompts import wrap_tool_output
from campaignpilot.agent.verifier import verify
from campaignpilot.contracts import Action, AgentAnswer, AnswerStatus, Claim, EvidenceRef, RootCause
from campaignpilot.llm.providers import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    Provider,
    ProviderError,
    ProviderOutputValidationError,
)
from campaignpilot.llm.schema import strict_schema
from campaignpilot.system_c.evidence import PlannedCall
from campaignpilot.system_c.prompts import C_REDACTION_PROMPT


class RedactionDraft(BaseModel):
    """Borrador de redacción permitido para el LLM del sistema C."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claims: list[Claim] = Field(min_length=1)


def _claim_from_evidence_ids(
    prefix: str,
    evidence_ids: Sequence[str],
    ledger: EvidenceLedger,
) -> Claim:
    """Construye un claim verificado con hasta 4 marcadores `{ev_N}` del libro."""
    selected = [ledger.get(evidence_id) for evidence_id in evidence_ids[:4]]
    refs = [
        EvidenceRef(
            evidence_id=ev.evidence_id,
            metric=ev.metric,
            entity=ev.entity,
            period=ev.period,
        )
        for ev in selected
    ]
    summary = "; ".join(f"{ev.metric}: {{{ev.evidence_id}}}" for ev in selected)
    return Claim(text_template=f"{prefix}: {summary}.", refs=refs)


def build_template_claims(
    calls: Sequence[PlannedCall],
    ledger: EvidenceLedger,
    status: AnswerStatus,
) -> list[Claim]:
    """Genera claims deterministas: uno por acción o uno sobre `all` en `no_anomaly`."""
    if status == AnswerStatus.no_anomaly:
        for call in calls:
            if call.target == "all" and call.evidence_ids:
                return [
                    _claim_from_evidence_ids(
                        "Sin anomalías detectadas en all",
                        call.evidence_ids,
                        ledger,
                    )
                ]
        return []

    claims: list[Claim] = []
    for call in calls:
        if call.cause is not None and call.evidence_ids:
            claims.append(
                _claim_from_evidence_ids(
                    f"Diagnóstico {call.cause.value} en {call.target}",
                    call.evidence_ids,
                    ledger,
                )
            )
            if len(claims) == 3:
                break
    return claims


def _append_fallback_events(
    provider: Provider,
    events_before: int,
    trace: list[TraceStep],
) -> None:
    """Registra eventos de proveedor alternativo si el proveedor expone traza."""
    fallback_events = getattr(provider, "trace", None)
    if not isinstance(fallback_events, list):
        return
    for event in fallback_events[events_before:]:
        trace.append(
            TraceStep(
                step=len(trace) + 1,
                kind="fallback",
                verdict="proveedor_alternativo",
                provider=event.get("provider"),
                error_type=event.get("error_type"),
                http_status=event.get("http_status"),
            )
        )


def redact_with_llm(
    *,
    provider: Provider,
    status: AnswerStatus,
    root_causes: list[RootCause],
    actions: list[Action],
    ledger: EvidenceLedger,
    campaign_channels: Mapping[str, str],
    max_tokens: int,
    clock: Callable[[], float],
    trace: list[TraceStep],
) -> tuple[AgentAnswer | None, str | None]:
    """Solicita los claims al LLM (máximo 2 intentos) y verifica contra el libro.

    Devuelve `(answer, None)` si el LLM produce claims válidos; si agota los intentos o hay
    `ProviderError`, devuelve `(None, degraded_reason)`. Cualquier otra excepción se propaga.
    """
    payload = {
        "diagnostico": {
            "status": status.value,
            "root_causes": [cause.value for cause in root_causes],
            "actions": [action.model_dump(mode="json") for action in actions],
        },
        "evidencias": [evidence.model_dump(mode="json") for evidence in ledger.entries()],
    }
    messages: list[ChatMessage] = [
        ChatMessage(role="system", content=C_REDACTION_PROMPT),
        ChatMessage(role="user", content=wrap_tool_output(payload)),
    ]
    schema = strict_schema(RedactionDraft)
    incidencias: list[dict[str, Any]] = []

    for attempt in range(2):
        if attempt == 1:
            messages.append(
                ChatMessage(
                    role="user",
                    content=(
                        "La respuesta anterior no es válida. Corrige las incidencias:\n"
                        + wrap_tool_output({"incidencias": incidencias})
                    ),
                )
            )

        request = ChatRequest(
            messages=list(messages),
            tools=None,
            response_schema=schema,
            max_tokens=max_tokens,
        )
        fallback_events = getattr(provider, "trace", None)
        events_before = len(fallback_events) if isinstance(fallback_events, list) else 0
        started = clock()
        try:
            response: ChatResponse = provider.chat(request)
        except ProviderOutputValidationError as error:
            _append_fallback_events(provider, events_before, trace)
            if error.kind != "json_schema":
                trace.append(
                    TraceStep(
                        step=len(trace) + 1,
                        kind="degrade",
                        verdict="proveedor_error",
                        model=provider.model,
                        provider=error.provider,
                        error_type=error.error_type,
                        http_status=error.http_status,
                    )
                )
                return None, f"proveedor:{error.error_type}"
            trace.append(
                TraceStep(
                    step=len(trace) + 1,
                    kind="synthesis",
                    latency_ms=max(0.0, (clock() - started) * 1000),
                    verdict="redaccion_invalida",
                    model=provider.model,
                    provider=error.provider,
                    error_type=error.error_type,
                    http_status=error.http_status,
                )
            )
            incidencias = [{"tipo": "json_schema", "detalle": error.safe_detail}]
            continue
        except ProviderError as error:
            _append_fallback_events(provider, events_before, trace)
            trace.append(
                TraceStep(
                    step=len(trace) + 1,
                    kind="degrade",
                    verdict="proveedor_error",
                    model=provider.model,
                    provider=error.provider,
                    error_type=error.error_type,
                    http_status=error.http_status,
                )
            )
            return None, f"proveedor:{error.error_type}"

        latency_ms = max(0.0, (clock() - started) * 1000)
        _append_fallback_events(provider, events_before, trace)

        try:
            if response.content is None:
                raise ValueError("La redacción no contiene JSON.")
            draft = RedactionDraft.model_validate_json(response.content)
        except (ValidationError, ValueError, TypeError) as error:
            trace.append(
                TraceStep(
                    step=len(trace) + 1,
                    kind="synthesis",
                    latency_ms=latency_ms,
                    tokens_in=response.usage.tokens_in,
                    tokens_out=response.usage.tokens_out,
                    verdict="redaccion_invalida",
                    model=response.model,
                    provider=response.provider,
                )
            )
            incidencias = _schema_issues(error)
            continue

        candidate = AgentAnswer(
            status=status,
            root_causes=root_causes,
            claims=draft.claims,
            actions=actions,
        )
        report = verify(candidate, ledger, campaign_channels)
        if report.ok:
            trace.append(
                TraceStep(
                    step=len(trace) + 1,
                    kind="synthesis",
                    latency_ms=latency_ms,
                    tokens_in=response.usage.tokens_in,
                    tokens_out=response.usage.tokens_out,
                    verdict="verificado",
                    model=response.model,
                    provider=response.provider,
                )
            )
            return candidate, None

        trace.append(
            TraceStep(
                step=len(trace) + 1,
                kind="synthesis",
                latency_ms=latency_ms,
                tokens_in=response.usage.tokens_in,
                tokens_out=response.usage.tokens_out,
                verdict="verificacion_fallida",
                model=response.model,
                provider=response.provider,
            )
        )
        incidencias = [issue.model_dump(mode="json") for issue in report.issues]

    return None, "plantilla_redactor"
