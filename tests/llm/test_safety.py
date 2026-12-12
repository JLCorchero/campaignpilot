"""Salvaguardas de aislamiento para la clave de evaluación de pago (T5.0a2)."""

from pathlib import Path

from campaignpilot.config import Settings


def _eval_key_references(root: Path) -> list[str]:
    """Encuentra la clave en src fuera de evaluation, deploy o el script protegido."""
    forbidden = "eval_llm_api_key"
    source = root / "src"
    evaluation = source / "campaignpilot" / "evaluation"
    candidates = [
        *source.rglob("*.py"),
        *(path for path in (root / "deploy").rglob("*") if path.is_file()),
        root / "scripts" / "build_space.py",
    ]
    violations = []
    for path in candidates:
        if not path.is_file() or path.is_relative_to(evaluation):
            continue
        if forbidden in path.read_text(encoding="utf-8", errors="ignore").casefold():
            violations.append(str(path.relative_to(root)))
    return sorted(violations)


def test_eval_api_key_is_absent_from_settings_and_forbidden_runtime_paths():
    """La exclusión de evaluation es la única excepción al escaneo cerrado."""
    root = Path(__file__).resolve().parents[2]

    assert all("eval_llm_api_key" not in name.casefold() for name in Settings.model_fields)
    assert _eval_key_references(root) == []


def test_eval_key_scanner_detects_temporary_reference_outside_evaluation(tmp_path):
    """Una referencia temporal fuera de evaluation hace fallar el escaneo."""
    unsafe = tmp_path / "src" / "campaignpilot" / "agent" / "unsafe.py"
    unsafe.parent.mkdir(parents=True)
    unsafe.write_text("eval_llm_api_key = 'no'\n", encoding="utf-8")
    allowed = tmp_path / "src" / "campaignpilot" / "evaluation" / "bench_provider.py"
    allowed.parent.mkdir(parents=True)
    allowed.write_text("eval_llm_api_key = 'permitida aquí'\n", encoding="utf-8")

    assert _eval_key_references(tmp_path) == ["src/campaignpilot/agent/unsafe.py"]
