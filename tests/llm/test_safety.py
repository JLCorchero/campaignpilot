"""Salvaguardas de configuración para la evaluación de pago (T4.1)."""

from pathlib import Path

from campaignpilot.config import Settings


def test_eval_api_key_is_not_a_setting_or_source_code_reference():
    """La clave de benchmark de pago no se configura ni aparece bajo src/."""
    root = Path(__file__).resolve().parents[2]
    source = root / "src"

    assert "EVAL_LLM_API_KEY" not in Settings.model_fields
    assert all("EVAL_LLM_API_KEY" not in path.read_text() for path in source.rglob("*.py"))
