"""Contrato de la Fase 5: las listas públicas de SPEC.md coinciden con el código (puerta 5A)."""

import re
from pathlib import Path
from typing import get_args, get_type_hints

import duckdb

from campaignpilot.evaluation.canary import _PROFILE_SETTINGS
from campaignpilot.evaluation.metrics import FAILURE_TAGS
from campaignpilot.evaluation.rules import R1Label, R2Label, R3Label
from campaignpilot.llm.providers import ProviderError, ProviderOutputValidationError
from campaignpilot.sql_agent.tools import SqlSession, build_sql_tool_specs

_ROOT = Path(__file__).resolve().parents[2]
_SPEC = (_ROOT / "SPEC.md").read_text(encoding="utf-8")


def _spec_line(label: str) -> str:
    """Línea de SPEC que empieza por `- **<label>:**`; falla si no existe o está repetida."""
    lines = [line for line in _SPEC.splitlines() if line.strip().startswith(f"- **{label}:**")]
    assert len(lines) == 1, f"SPEC.md debe tener exactamente una línea «{label}»"
    return lines[0]


def _ticked(label: str, *, before_paren: bool = False) -> set[str]:
    """Tokens entre comillas invertidas de la línea `label` de SPEC."""
    line = _spec_line(label)
    if before_paren:
        line = line.split(" (", 1)[0]
    return set(re.findall(r"`([^`]+)`", line))


def test_herramientas_de_b_coinciden_con_spec():
    conn = duckdb.connect(":memory:")
    try:
        session = SqlSession(conn)
        tools = set(build_sql_tool_specs(session))
    finally:
        conn.close()
    assert _ticked("Herramientas de B", before_paren=True) == tools


def test_perfiles_del_benchmark_coinciden_con_spec():
    assert _ticked("Perfiles del benchmark", before_paren=True) == set(_PROFILE_SETTINGS)


def test_taxonomia_de_fallos_coincide_con_spec():
    assert _ticked("Taxonomía de fallos", before_paren=True) == set(FAILURE_TAGS)


def test_veredictos_r1_coinciden_con_spec():
    assert _ticked("Veredictos R1") == set(get_args(R1Label))


def test_veredictos_r2_coinciden_con_spec():
    assert _ticked("Veredictos R2") == set(get_args(R2Label))


def test_veredictos_r3_coinciden_con_spec():
    assert _ticked("Veredictos R3") == set(get_args(R3Label))


def test_validacion_de_salida_en_servidor_coincide_con_spec():
    assert issubclass(ProviderOutputValidationError, ProviderError)
    line = _spec_line("Validación de salida en servidor")
    tokens = _ticked("Validación de salida en servidor")
    assert ProviderOutputValidationError.__name__ in tokens
    assert ProviderError.__name__ in tokens
    kind_segment = line.split("con `kind` en ", 1)[1].split(";", 1)[0]
    spec_kinds = set(re.findall(r"`([^`]+)`", kind_segment))
    code_kinds = set(get_args(get_type_hints(ProviderOutputValidationError.__init__)["kind"]))
    assert spec_kinds == code_kinds
