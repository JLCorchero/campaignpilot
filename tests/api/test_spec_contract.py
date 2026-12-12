"""Contrato de la Fase 4: las listas públicas de SPEC.md coinciden con el código (puerta 5A)."""

import re
from pathlib import Path

import pytest

from campaignpilot.api.app import AskRequest, AskResponse, create_app
from campaignpilot.api.main import api_config_from_settings
from campaignpilot.config import Settings

_ROOT = Path(__file__).resolve().parents[2]
_SPEC = (_ROOT / "SPEC.md").read_text(encoding="utf-8")


def _spec_line(label: str) -> str:
    """Línea de SPEC que empieza por `- **<label>:**`; falla si no existe o está repetida."""
    lines = [line for line in _SPEC.splitlines() if line.strip().startswith(f"- **{label}:**")]
    assert len(lines) == 1, f"SPEC.md debe tener exactamente una línea «{label}»"
    return lines[0]


def _ticked(label: str) -> set[str]:
    """Tokens entre comillas invertidas de la línea `label` de SPEC."""
    return set(re.findall(r"`([^`]+)`", _spec_line(label)))


def _routes(tmp_path) -> set[str]:
    settings = Settings(_env_file=None, groq_api_key=None, counter_path=tmp_path / "c.json")
    app = create_app(api_config_from_settings(settings), None)
    found = set()
    for route in app.routes:
        for method in getattr(route, "methods", set()) or set():
            if route.path.startswith("/api/") and method in {"GET", "POST"}:
                found.add(f"{method} {route.path}")
    return found


def test_rutas_de_la_api_coinciden_con_spec(tmp_path):
    assert _ticked("Rutas") == _routes(tmp_path)


def test_campos_de_askrequest_coinciden_con_spec():
    assert _ticked("AskRequest") == set(AskRequest.model_fields)


def test_campos_de_askresponse_coinciden_con_spec():
    assert _ticked("AskResponse") == set(AskResponse.model_fields)


def test_codigos_de_error_coinciden_con_spec():
    source = (_ROOT / "src" / "campaignpilot" / "api" / "app.py").read_text(encoding="utf-8")
    raised = {int(code) for code in re.findall(r"status_code=(\d{3})", source)}
    raised.add(422)  # validación de FastAPI
    assert {int(code) for code in _ticked("Códigos de error")} == raised


def test_settings_coinciden_con_spec():
    assert _ticked("Settings") == set(Settings.model_fields)


@pytest.mark.parametrize("ruta", ["/api/eval/summary"])
def test_rutas_aplazadas_no_figuran_como_vigentes(ruta, tmp_path):
    """`/api/eval/summary` queda para la Fase 5/6: ni en el código ni en la línea de rutas."""
    assert all(ruta not in token for token in _ticked("Rutas"))
    assert all(ruta not in token for token in _routes(tmp_path))
