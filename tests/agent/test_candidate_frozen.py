"""Tests de congelación del candidato sin serie tras la reversión de T6.3 (T6.5d)."""

import json
from pathlib import Path

from campaignpilot.agent.loop import tool_schemas
from campaignpilot.agent.prompts import SYNTHESIS_PROMPT, SYSTEM_PROMPT
from campaignpilot.agent.tools import TOOL_REGISTRY

ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = ROOT / "tests" / "agent" / "fixtures"


def test_ca1_frozen_candidate_prompts_match_byte_for_byte():
    """CA-1: `SYSTEM_PROMPT` y `SYNTHESIS_PROMPT` coinciden byte a byte con los fixtures."""
    expected_system = (FIXTURES_DIR / "candidate_system_prompt.txt").read_text(encoding="utf-8")
    expected_synthesis = (FIXTURES_DIR / "candidate_synthesis_prompt.txt").read_text(
        encoding="utf-8"
    )
    assert expected_system == SYSTEM_PROMPT
    assert expected_synthesis == SYNTHESIS_PROMPT


def test_ca1_frozen_candidate_tool_schemas_match_in_order():
    """CA-1: los esquemas de herramientas del registro coinciden en orden con el fixture."""
    expected_schemas = json.loads(
        (FIXTURES_DIR / "candidate_tool_schemas.json").read_text(encoding="utf-8")
    )
    actual_schemas = [schema.model_dump(mode="json") for schema in tool_schemas(TOOL_REGISTRY)]
    assert actual_schemas == expected_schemas


def test_ca2_no_weekly_series_leftovers_in_src_or_scripts():
    """CA-2: ni `get_weekly_series`, ni `parse_week_range`, ni `SYSTEM_PROMPT_NO_SERIES` siguen."""
    assert len(TOOL_REGISTRY) == 7
    assert "get_weekly_series" not in TOOL_REGISTRY
    forbidden = ("get_weekly_series", "parse_week_range", "SYSTEM_PROMPT_NO_SERIES")
    for base in (ROOT / "src", ROOT / "scripts"):
        for path in base.rglob("*.py"):
            content = path.read_text(encoding="utf-8")
            for symbol in forbidden:
                assert symbol not in content, f"{symbol} sigue en {path.relative_to(ROOT)}"
