"""Contrato de SPEC.md: las herramientas de A coinciden con TOOL_REGISTRY (7 herramientas)."""

import re
from pathlib import Path

from campaignpilot.agent.tools import TOOL_REGISTRY

_ROOT = Path(__file__).resolve().parents[2]


def _spec_text() -> str:
    return (_ROOT / "SPEC.md").read_text(encoding="utf-8")


def _spec_line(spec: str, label: str) -> str:
    """Línea de SPEC que empieza por `- **<label>:**`; falla si no existe o está repetida."""
    lines = [line for line in spec.splitlines() if line.strip().startswith(f"- **{label}:**")]
    assert len(lines) == 1, f"SPEC.md debe tener exactamente una línea «{label}»"
    return lines[0]


def test_herramientas_de_a_coinciden_con_spec() -> None:
    """CA-2 (T6.5d): la línea `Herramientas de A` de SPEC.md es igual a `set(TOOL_REGISTRY)` (7)."""
    spec = _spec_text()
    assert "7 herramientas" in spec, "SPEC.md debe reflejar las 7 herramientas de A"
    assert "8 herramientas" not in spec
    line = _spec_line(spec, "Herramientas de A")
    spec_tools = set(re.findall(r"`([^`]+)`", line))
    assert spec_tools == set(TOOL_REGISTRY)
    assert len(spec_tools) == 7
