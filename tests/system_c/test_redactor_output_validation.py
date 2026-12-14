"""Tests de recuperación ante HTTP 400 json_schema en el redactor de C (T5.7a, CA-6)."""

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.tools import ComparePeriodsArgs, compare_periods
from campaignpilot.agent.verifier import verify
from campaignpilot.contracts import Claim, EvidenceRef
from campaignpilot.llm.providers import (
    ChatRequest,
    ChatResponse,
    ProviderError,
    ProviderOutputValidationError,
)
from campaignpilot.system_c.redactor import RedactionDraft
from campaignpilot.system_c.run import run_system_c


class _MixedRedactorProvider:
    """Doble de proveedor para el redactor de C que alterna respuestas y excepciones."""

    name = "openrouter"
    model = "openai/gpt-oss-120b"

    def __init__(self, steps: list[ChatResponse | Exception]) -> None:
        self._steps = list(steps)
        self.requests: list[ChatRequest] = []

    def chat(self, req: ChatRequest) -> ChatResponse:
        self.requests.append(req)
        if not self._steps:
            raise RuntimeError("Se agotó el guion de _MixedRedactorProvider")
        step = self._steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def _first_cpc_claim(conn) -> Claim:
    ledger = EvidenceLedger()
    compare_periods(
        conn,
        ledger,
        ComparePeriodsArgs(
            entity="cmp_06",
            current="2026-W48",
            reference="2026-W47",
            metrics=["cpc", "ctr", "cvr"],
        ),
    )
    ev = ledger.get("ev_1")
    return Claim(
        text_template=f"El {ev.metric} de {ev.entity} en {ev.period} fue {{{ev.evidence_id}}}.",
        refs=[
            EvidenceRef(
                evidence_id=ev.evidence_id,
                metric=ev.metric,
                entity=ev.entity,
                period=ev.period,
            )
        ],
    )


def test_t57a_ca6_redactor_json_schema_400_retries_and_recovers(
    world_factory, detector_config, chat_response
):
    """CA-6: un 400 json_schema en el 1er intento de C registra redaccion_invalida y reintenta."""
    conn, channels = world_factory("sc_001")
    good_claim = _first_cpc_claim(conn)
    provider = _MixedRedactorProvider(
        [
            ProviderOutputValidationError(
                "openrouter",
                "BadRequestError",
                kind="json_schema",
                safe_detail="failed to validate json",
            ),
            chat_response(content=RedactionDraft(claims=[good_claim]).model_dump_json()),
        ]
    )

    run = run_system_c("¿Qué pasó?", conn, channels, provider, detector_config)

    assert len(provider.requests) == 2
    assert run.degraded_reason is None
    assert run.answer.claims == [good_claim]
    synth_steps = [step for step in run.trace if step.kind == "synthesis"]
    assert [step.verdict for step in synth_steps] == ["redaccion_invalida", "verificado"]


def test_t57a_ca6_redactor_json_schema_400_twice_falls_back_to_template(
    world_factory, detector_config
):
    """CA-6: dos 400 json_schema seguidos caen a plantilla determinista."""
    conn, channels = world_factory("sc_001")
    provider = _MixedRedactorProvider(
        [
            ProviderOutputValidationError(
                "openrouter",
                "BadRequestError",
                kind="json_schema",
                safe_detail="failed to validate json 1",
            ),
            ProviderOutputValidationError(
                "openrouter",
                "BadRequestError",
                kind="json_schema",
                safe_detail="failed to validate json 2",
            ),
        ]
    )

    run = run_system_c("¿Qué pasó?", conn, channels, provider, detector_config)

    assert len(provider.requests) == 2
    assert run.degraded_reason == "plantilla_redactor"
    assert verify(run.answer, run.ledger, channels).ok is True
    synth_steps = [step for step in run.trace if step.kind == "synthesis"]
    assert [step.verdict for step in synth_steps] == ["redaccion_invalida", "redaccion_invalida"]


def test_t57a_ca6_redactor_generic_400_still_falls_back_as_provider_error(
    world_factory, detector_config
):
    """CA-6 (regresión): un ProviderError 400 genérico sigue dando proveedor:BadRequestError."""
    conn, channels = world_factory("sc_001")
    provider = _MixedRedactorProvider([ProviderError("openrouter", "BadRequestError", 400)])

    run = run_system_c("¿Qué pasó?", conn, channels, provider, detector_config)

    assert len(provider.requests) == 1
    assert run.degraded_reason == "proveedor:BadRequestError"
    assert verify(run.answer, run.ledger, channels).ok is True
