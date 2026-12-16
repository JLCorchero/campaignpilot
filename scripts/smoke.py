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
from campaignpilot.sql_agent.toolkit import build_sql_toolkit
from campaignpilot.store import load_world
from campaignpilot.system_c.redactor import RedactionDraft
from campaignpilot.system_c.run import run_system_c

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
    empty_ledger_analysis_week_smoke()
    sql_agent_smoke()
    system_c_smoke()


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


def sql_agent_smoke() -> None:
    """sc_001: bucle de B (run_sql + record_fact + síntesis) con ScriptedProvider offline."""
    spec = next(s for s in load_scenarios(SCENARIOS) if s.scenario_id == "sc_001")
    world, _ = materialize(spec)
    conn = load_world(world)
    answer = AgentAnswer(
        status=AnswerStatus.answered,
        root_causes=[RootCause.cpc_increase],
        claims=[
            Claim(
                text_template="El CPA de cmp_06 en 2026-W48 fue {ev_1}.",
                refs=[
                    EvidenceRef(
                        evidence_id="ev_1",
                        metric="cpa",
                        entity="cmp_06",
                        period="2026-W48",
                    )
                ],
            )
        ],
        actions=[
            Action(
                lever=Lever.adjust_bid,
                target_entity="cmp_06",
                evidence_ids=["ev_1"],
                requires_human=True,
            )
        ],
    )
    script = [
        ChatResponse(
            tool_calls=[
                ToolCall(
                    id="sql-1",
                    name="run_sql",
                    arguments={
                        "sql": (
                            "SELECT ROUND(SUM(spend) / NULLIF(SUM(conversions), 0), 2) AS cpa "
                            "FROM ad_metrics_daily "
                            "WHERE campaign_id = 'cmp_06' "
                            "AND date BETWEEN DATE '2026-11-23' AND DATE '2026-11-29'"
                        )
                    },
                ),
                ToolCall(
                    id="fact-1",
                    name="record_fact",
                    arguments={
                        "facts": [
                            {
                                "query_id": "q_1",
                                "row": 0,
                                "column": "cpa",
                                "metric": "cpa",
                                "entity": "cmp_06",
                                "period": "2026-W48",
                            }
                        ]
                    },
                ),
            ],
            provider="scripted",
            model="smoke",
        ),
        ChatResponse(content=None, provider="scripted", model="smoke"),
        ChatResponse(content=answer.model_dump_json(), provider="scripted", model="smoke"),
    ]
    try:
        channels = dict(conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall())
        toolkit, _session = build_sql_toolkit(conn)
        run = run_agent(spec.question, conn, channels, ScriptedProvider(script), toolkit=toolkit)
    finally:
        conn.close()
    if run.answer != answer or run.degraded_reason is not None:
        raise SystemExit(f"Smoke de B: respuesta degradada ({run.degraded_reason})")
    if not verify(run.answer, run.ledger, channels).ok:
        raise SystemExit("Smoke de B: la respuesta no queda verificada")
    tools = [step.tool for step in run.trace if step.kind == "tool"]
    print(f"bucle B · {len(run.trace)} pasos de traza · herramientas={tools} · verificado")


def system_c_smoke() -> None:
    """sc_001: pipeline C completo con redactor y ScriptedProvider offline."""
    spec = next(s for s in load_scenarios(SCENARIOS) if s.scenario_id == "sc_001")
    world, _ = materialize(spec)
    conn = load_world(world)
    config = load_detector_config()
    try:
        channels = dict(conn.execute("SELECT campaign_id, channel FROM campaigns").fetchall())
        null_run = run_system_c(spec.question, conn, channels, None, config)
        ev = null_run.ledger.get("ev_1")
        draft = RedactionDraft(
            claims=[
                Claim(
                    text_template=(
                        f"El {ev.metric} de {ev.entity} en {ev.period} fue {{{ev.evidence_id}}}."
                    ),
                    refs=[
                        EvidenceRef(
                            evidence_id=ev.evidence_id,
                            metric=ev.metric,
                            entity=ev.entity,
                            period=ev.period,
                        )
                    ],
                )
            ]
        )
        provider = ScriptedProvider(
            [ChatResponse(content=draft.model_dump_json(), provider="scripted", model="smoke")]
        )
        run = run_system_c(spec.question, conn, channels, provider, config)
    finally:
        conn.close()
    if run.degraded_reason is not None or not verify(run.answer, run.ledger, channels).ok:
        raise SystemExit(f"Smoke de C: respuesta no verificada ({run.degraded_reason})")
    causes = [cause.value for cause in run.answer.root_causes]
    print(f"pipeline C · estado={run.answer.status.value} · causas={causes} · verificado")


def empty_ledger_analysis_week_smoke() -> None:
    """Libro vacío e insufficient_data citando la semana analizada: debe quedar verificado."""
    answer = AgentAnswer(
        status=AnswerStatus.insufficient_data,
        root_causes=[],
        claims=[Claim(text_template="No hay datos suficientes en 2026-W48.", refs=[])],
        actions=[],
    )
    report = verify(answer, EvidenceLedger(), {}, analysis_week="2026-W48")
    if not report.ok:
        raise SystemExit(
            f"Smoke de semana analizada: el verificador rechaza la respuesta: {report}"
        )
    print("verificador T6.4 · libro vacío + insufficient_data en 2026-W48 · verificado")


if __name__ == "__main__":
    main()
