"""Salvaguardas de configuración para la evaluación de pago (T4.1)."""

from pathlib import Path

from campaignpilot.config import Settings


def test_eval_api_key_is_not_a_setting_or_source_code_reference():
    """La clave de benchmark no aparece en ajustes ni fuentes, sin distinguir mayúsculas."""
    root = Path(__file__).resolve().parents[2]
    source = root / "src"
    deploy = root / "deploy"
    forbidden = "eval_llm_api_key"

    assert all(forbidden not in name.casefold() for name in Settings.model_fields)
    source_files = [*source.rglob("*.py"), *deploy.rglob("*")]
    assert all(
        not path.is_file()
        or forbidden not in path.read_text(encoding="utf-8", errors="ignore").casefold()
        for path in source_files
    )
