"""Contrato de los prompts SQL de B frente al catálogo y los límites del benchmark (T5.2, rojo)."""

import duckdb

from campaignpilot.agent.catalog import AUX_METRICS, BASE_METRICS, DERIVATIONS
from campaignpilot.agent.prompts import ROOT_CAUSE_CONVENTION, SCALE_CONVENTION
from campaignpilot.contracts import AgentAnswer
from campaignpilot.sql_agent.prompts import SYNTHESIS_PROMPT, build_system_prompt


def test_ca8_system_prompt_introspects_real_schema_in_deterministic_order():
    """El prompt publica las tablas reales y columnas tipadas de la conexión, en orden estable."""
    conn = duckdb.connect(":memory:")
    conn.execute("CREATE TABLE z_table (z_value DOUBLE, z_name VARCHAR)")
    conn.execute("CREATE TABLE a_table (a_id INTEGER)")
    try:
        prompt = build_system_prompt(conn)
    finally:
        conn.close()

    assert "a_table" in prompt and "a_id" in prompt and "INTEGER" in prompt
    assert "z_table" in prompt and "z_name" in prompt and "VARCHAR" in prompt
    assert prompt.index("a_table") < prompt.index("z_table")


def test_ca8_prompts_contain_shared_conventions_and_canonical_catalog():
    """SQL, unidades, escalas y vocabulario coinciden con los contratos públicos de A."""
    conn = duckdb.connect(":memory:")
    try:
        system = build_system_prompt(conn)
    finally:
        conn.close()
    combined = f"{system}\n{SYNTHESIS_PROMPT}"

    assert ROOT_CAUSE_CONVENTION in combined
    assert SCALE_CONVENTION in combined
    assert "0..1" in combined
    for metric in (*BASE_METRICS, *AUX_METRICS):
        assert metric in combined
    for derivation in DERIVATIONS:
        assert derivation in combined
    for fragment in ("record_fact", "run_sql", "{ev_N}", "no_anomaly"):
        assert fragment in combined
    assert "compare_periods" not in combined
    assert "detect_anomalies" not in combined


def test_ca8_synthesis_prompt_uses_contract_list_limits_and_healthy_evidence_rule():
    """La síntesis exige al menos una celda registrada para la semana sana."""
    cause_limit = next(
        meta.max_length
        for meta in AgentAnswer.model_fields["root_causes"].metadata
        if getattr(meta, "max_length", None) is not None
    )
    action_limit = next(
        meta.max_length
        for meta in AgentAnswer.model_fields["actions"].metadata
        if getattr(meta, "max_length", None) is not None
    )

    assert f"{cause_limit} causas" in SYNTHESIS_PROMPT
    assert f"{action_limit} acciones" in SYNTHESIS_PROMPT
    assert "record_fact" in SYNTHESIS_PROMPT
    assert "no_anomaly" in SYNTHESIS_PROMPT
