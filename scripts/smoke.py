"""Smoke de extremo a extremo: escenarios v0 con el pipeline C y la capa determinista de A."""

from pathlib import Path

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.loop import run_agent
from campaignpilot.agent.render import render_answer
from campaignpilot.agent.tools import (
    ComparePeriodsArgs,
    DecomposeMetricArgs,
    compare_periods,
    decompose_metric,
)
from campaignpilot.agent.verifier import verify
from campaignpilot.contracts import (
    Action,
    AgentAnswer,
    AnswerStatus,
    Claim,
    EvidenceRef,
    Lever,
    RootCause,
)
from campaignpilot.detector import load_detector_config
from campaignpilot.llm.providers import ChatResponse, ScriptedProvider, ToolCall
from campaignpilot.pipeline import run_pipeline
from campaignpilot.scenarios import load_scenarios, materialize
from campaignpilot.store import load_world

SCENARIOS = Path(__file__).resolve().parents[1] / "eval" / "scenarios" / "scenarios_v0.yaml"


def main() -> None:
    """Por escenario, imprime la verdad y el diagnóstico del pipeline C."""
    config = load_detector_config()
    for spec in load_scenarios(SCENARIOS):
        world, truth = materialize(spec)
        conn = load_world(world)
        try:
            diagnosis = run_pipeline(conn, config)
        finally:
            conn.close()
        causes = [cause.value for cause in truth.root_causes]
        predicted = [cause.value for cause in diagnosis.root_causes]
        print(
            f"{spec.scenario_id} {spec.stratum.value} verdad={causes} "
            f"C={predicted} estado={diagnosis.status.value} hechos={len(truth.expected_facts)}"
        )
    answer = agent_layer_smoke()
    loop_smoke(answer)


def _ref(ledger: EvidenceLedger, evidence_id: str) -> EvidenceRef:
    """Construye la referencia que declararía el LLM a partir del libro."""
    evidence = ledger.get(evidence_id)
    return EvidenceRef(
        evidence_id=evidence_id,
        metric=evidence.metric,
        entity=evidence.entity,
        period=evidence.period,
    )


def agent_layer_smoke() -> AgentAnswer:
    """sc_001: herramientas → libro → respuesta escrita a mano → verificador → renderizador."""
    spec = next(s for s in load_scenarios(SCENARIOS) if s.scenario_id == "sc_001")
    world, _ = materialize(spec)
    conn = load_world(world)
    ledger = EvidenceLedger()
    try:
        comparison = compare_periods(
            conn,
            ledger,
            ComparePeriodsArgs(
                entity="cmp_06", current="2026-W48", reference="2026-W47", metrics=["cpa", "cpc"]
            ),
        )
        decomposition = decompose_metric(
            conn,
            ledger,
            DecomposeMetricArgs(
                entity="cmp_06", current="2026-W48", reference="2026-W47", metric="cpa"
            ),
        )
        channels = dict(conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall())
    finally:
        conn.close()
    cpa = next(m for m in comparison.metrics if m.metric == "cpa")
    contrib_cpc = next(c for c in decomposition.contributions if c.metric.endswith("contrib_cpc"))
    ids = [cpa.current.evidence_id, cpa.delta_pct.evidence_id, contrib_cpc.value.evidence_id]
    answer = AgentAnswer(
        status=AnswerStatus.answered,
        root_causes=[RootCause.cpc_increase],
        claims=[
            Claim(
                text_template=(
                    f"El CPA de cmp_06 en 2026-W48 es {{{ids[0]}}} ({{{ids[1]}}} frente a "
                    f"2026-W47); la subida del CPC aporta {{{ids[2]}}}."
                ),
                refs=[_ref(ledger, evidence_id) for evidence_id in ids],
            )
        ],
        actions=[
            Action(
                lever=Lever.adjust_bid,
                target_entity="cmp_06",
                evidence_ids=[ids[2]],
                requires_human=True,
            )
        ],
    )
    report = verify(answer, ledger, channels)
    if not report.ok:
        raise SystemExit(f"Smoke del agente: el verificador rechaza la respuesta: {report}")
    rendered = render_answer(answer, ledger)
    print(f"agente A · {len(ledger)} evidencias · verificador ok")
    for line in (*rendered.text_lines, *rendered.actions):
        print(f"  {line}")
    return answer


def loop_smoke(answer: AgentAnswer) -> None:
    """sc_001: bucle completo con ScriptedProvider (sin red), mismas llamadas que la capa."""
    spec = next(s for s in load_scenarios(SCENARIOS) if s.scenario_id == "sc_001")
    world, _ = materialize(spec)
    conn = load_world(world)
    period = {"entity": "cmp_06", "current": "2026-W48", "reference": "2026-W47"}
    script = [
        ChatResponse(
            tool_calls=[
                ToolCall(
                    id="c1", name="compare_periods", arguments={**period, "metrics": ["cpa", "cpc"]}
                ),
                ToolCall(id="c2", name="decompose_metric", arguments={**period, "metric": "cpa"}),
            ],
            provider="scripted",
            model="smoke",
        ),
        ChatResponse(content=None, provider="scripted", model="smoke"),
        ChatResponse(content=answer.model_dump_json(), provider="scripted", model="smoke"),
    ]
    try:
        channels = dict(conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall())
        run = run_agent(spec.question, conn, channels, ScriptedProvider(script))
    finally:
        conn.close()
    if run.answer != answer or run.degraded_reason is not None:
        raise SystemExit(f"Smoke del bucle: respuesta degradada ({run.degraded_reason})")
    tools = [step.tool for step in run.trace if step.kind == "tool"]
    print(f"bucle A · {len(run.trace)} pasos de traza · herramientas={tools} · verificado")


if __name__ == "__main__":
    main()
