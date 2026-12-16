"""Las preguntas `insufficient_data` de la demo piden fechas sin datos publicados."""

import re
from datetime import date
from pathlib import Path

import pytest

from campaignpilot.contracts import AnswerStatus
from campaignpilot.generator.world import END_DATE, HOURLY_START, START_DATE
from campaignpilot.scenario_builder import DEMO_INSUFFICIENT_EXAMPLES
from campaignpilot.scenarios import load_scenarios

ROOT = Path(__file__).resolve().parents[1]
DEMO_SETS = (
    ROOT / "eval" / "scenarios" / "calibration_demo_dev.yaml",
    ROOT / "eval" / "scenarios" / "calibration_demo_holdout.yaml",
)
_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}
_DATE_RE = re.compile(r"(\d{1,2}) de ([a-z]+) de (\d{4})")


def _asked_date(question: str) -> date | None:
    """Fecha en español citada en la pregunta, o None si no cita ninguna."""
    match = _DATE_RE.search(question.lower())
    if match is None:
        return None
    day, month, year = match.groups()
    return date(int(year), _MONTHS[month], int(day))


def _has_published_data(question: str) -> bool:
    """True si la fecha pedida tiene datos (horarios si pregunta por la hora, si no diarios)."""
    asked = _asked_date(question)
    if asked is None:
        return False
    start = HOURLY_START if "hora" in question.lower() else START_DATE
    return start <= asked <= END_DATE


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("¿Cuánto invirtió TikTok el 25 de junio de 2026?", True),
        ("¿Cuánto gastó Google el 31 de mayo de 2026?", False),
        ("¿Cuánto gastó Google el 1 de junio de 2026?", True),
        ("¿Cuánto gastó Google el 29 de noviembre de 2026?", True),
        ("¿Cuánto gastó Google el 30 de noviembre de 2026?", False),
        ("¿A qué hora gastó más Meta el 1 de noviembre de 2026?", False),
        ("¿A qué hora gastó más Meta el 2 de noviembre de 2026?", True),
        ("¿Cuántos reembolsos procesó la tienda?", False),
    ],
)
def test_helper_frontera_de_ventanas(question, expected):
    assert _has_published_data(question) is expected


@pytest.mark.parametrize(
    "question", [q for q, s in DEMO_INSUFFICIENT_EXAMPLES if s is AnswerStatus.insufficient_data]
)
def test_banco_demo_insufficient_sin_datos_publicados(question):
    assert not _has_published_data(question), question


@pytest.mark.parametrize("path", DEMO_SETS, ids=lambda p: p.stem)
def test_sets_demo_insufficient_sin_datos_publicados(path):
    bad = [
        s.scenario_id
        for s in load_scenarios(path)
        if s.expected_status is AnswerStatus.insufficient_data and _has_published_data(s.question)
    ]
    assert bad == []
