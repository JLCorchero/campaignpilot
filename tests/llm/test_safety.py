"""Salvaguardas de aislamiento para claves de evaluación de pago (T5.0a3)."""

import re
from pathlib import Path

from campaignpilot.config import Settings

_EVAL_KEY_PATTERN = re.compile(r"eval_[a-z]*_api_key", re.IGNORECASE)


def _eval_key_references(root: Path) -> list[str]:
    """Encuentra claves de evaluación fuera de la zona de evaluación permitida."""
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
        content = path.read_text(encoding="utf-8", errors="ignore")
        if _EVAL_KEY_PATTERN.search(content):
            violations.append(str(path.relative_to(root)))
    return sorted(violations)


def test_eval_api_keys_are_absent_from_settings_and_forbidden_runtime_paths():
    """La excepción de evaluation cubre cualquier nombre eval_*_api_key."""
    root = Path(__file__).resolve().parents[2]

    assert all(not _EVAL_KEY_PATTERN.search(name) for name in Settings.model_fields)
    assert _eval_key_references(root) == []


def test_eval_key_scanner_detects_anthropic_reference_outside_evaluation(tmp_path):
    """Una clave temporal de Anthropic fuera de evaluation activa el escáner."""
    unsafe = tmp_path / "src" / "campaignpilot" / "agent" / "unsafe.py"
    unsafe.parent.mkdir(parents=True)
    unsafe.write_text("EVAL_ANTHROPIC_API_KEY = 'no'\n", encoding="utf-8")
    allowed = tmp_path / "src" / "campaignpilot" / "evaluation" / "bench_provider.py"
    allowed.parent.mkdir(parents=True)
    allowed.write_text("EVAL_ANTHROPIC_API_KEY = 'permitida aquí'\n", encoding="utf-8")

    assert _eval_key_references(tmp_path) == ["src/campaignpilot/agent/unsafe.py"]
