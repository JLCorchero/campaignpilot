"""Tests del renderizador (T3.4, CA-1 a CA-4).

Notación: cada docstring empieza con el número de criterio y de test (p. ej. «CA-1.1»).
Las cifras de los tests usan punto decimal en el código; la salida esperada usa el formato
es-ES de la tabla de «Convenciones». El signo menos de los negativos es U+2212.
"""

import random

import pytest

from campaignpilot.agent.catalog import unit_for
from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.render import RenderError, format_value, render_answer, render_claim
from campaignpilot.contracts import (
    Action,
    AgentAnswer,
    AnswerStatus,
    Claim,
    Evidence,
    EvidenceRef,
    Lever,
    RootCause,
)

MINUS = "\u2212"
SEED = 20261206


def _ev(metric: str, value: float, evidence_id: str = "ev_1") -> Evidence:
    """Construye una evidencia con la unidad real del catálogo."""
    return Evidence(
        evidence_id=evidence_id,
        metric=metric,
        entity="all",
        period="2026-W48",
        value=value,
        unit=unit_for(metric),
    )


def _ref(ledger: EvidenceLedger, evidence_id: str) -> EvidenceRef:
    """Referencia a una evidencia ya registrada en el libro."""
    ev = ledger.get(evidence_id)
    return EvidenceRef(
        evidence_id=ev.evidence_id, metric=ev.metric, entity=ev.entity, period=ev.period
    )


# ---------------------------------------------------------------------------
# CA-1: tabla de formato es-ES (una fila por tipo + negativos, cero, miles y redondeo)
# ---------------------------------------------------------------------------

FORMAT_TABLE = [
    # EUR
    ("spend", 1234.5, "1.234,50 €"),
    ("cpa", 12.5, "12,50 €"),
    ("aov", 80.0, "80,00 €"),
    # ctr y cvr: por 100 y con 2 decimales; su delta_abs, en puntos porcentuales con signo
    ("ctr", 0.0215, "2,15 %"),
    ("cvr", 0.0215, "2,15 %"),
    ("ctr.delta_abs", 0.0215, "+2,15 pp"),
    # roas: ratio sin porcentaje, 2 decimales
    ("roas", 3.2, "3,20"),
    # delta_pct: con signo, 1 decimal
    ("cpa.delta_pct", 0.123, "+12,3 %"),
    ("cpa.delta_pct", -0.04, f"{MINUS}4,0 %"),
    # count: entero con punto de miles
    ("conversions", 1234, "1.234"),
    ("clicks", 42, "42"),
    # hour: HH:00
    ("budget_exhausted_hour", 14, "14:00"),
    # share, tracking_ratio y budget_share: porcentaje con 1 decimal
    ("spend.share", 0.875, "87,5 %"),
    ("tracking_ratio", 0.875, "87,5 %"),
    ("budget_share", 0.875, "87,5 %"),
    # negativos
    ("cpa.delta_abs", -12.5, f"{MINUS}12,50 €"),
    ("conversions.delta_abs", -1234, f"{MINUS}1.234"),
    ("cvr.delta_abs", -0.0215, f"{MINUS}2,15 pp"),
    # cero
    ("ctr", 0.0, "0,00 %"),
    ("conversions", 0, "0"),
    ("tracking_ratio.delta_pct", 0.0, "0,0 %"),
    # miles
    ("revenue", 1234567.5, "1.234.567,50 €"),
    ("clicks", 1000, "1.000"),
    # redondeo medio (hacia arriba): 0,125 → 0,13 y 0,02125 → 2,13 %
    ("spend", 0.125, "0,13 €"),
    ("ctr", 0.02125, "2,13 %"),
    # redondeo con acarreo: 999,999 → 1.000,00
    ("spend", 999.999, "1.000,00 €"),
]


@pytest.mark.parametrize(("metric", "value", "expected"), FORMAT_TABLE)
def test_ca_1_format_value_sigue_la_tabla_es_es(metric: str, value: float, expected: str) -> None:
    """CA-1.1: cada fila de la tabla de formato, con negativos, cero, miles y redondeo."""
    assert format_value(_ev(metric, value)) == expected


# ---------------------------------------------------------------------------
# CA-2: propiedad con semilla fija sobre 200 plantillas aleatorias
# ---------------------------------------------------------------------------

_PROPERTY_METRICS = [
    "ctr",
    "cpc",
    "cvr",
    "cpa",
    "roas",
    "spend",
    "impressions",
    "clicks",
    "conversions",
    "conversion_value",
    "revenue",
    "shop_orders",
    "cpa.delta_pct",
    "cpa.delta_abs",
    "ctr.delta_abs",
    "spend.share",
    "tracking_ratio",
    "budget_share",
    "aov",
]
_PROPERTY_ENTITIES = ["all", "meta", "cmp_07", "meta|hour=14", "all|channel=meta"]
_PROPERTY_PERIODS = [
    "2026-W48",
    "2026-12-01",
    "2026-12-01..2026-12-03",
    "2026-W48/2026-W47",
]


def test_ca_2_plantillas_aleatorias_sin_marcadores_y_con_cifras_del_libro() -> None:
    """CA-2.1: 200 plantillas con semilla fija. Ningún `{ev_` queda y cada sustitución es exacta."""
    rng = random.Random(SEED)
    ledger = EvidenceLedger()
    for _ in range(40):
        metric = rng.choice(_PROPERTY_METRICS)
        entity = rng.choice(_PROPERTY_ENTITIES)
        period = rng.choice(_PROPERTY_PERIODS)
        value = round(rng.uniform(-1.0, 1.0) * 10 ** rng.randint(0, 6), 3)
        ledger.record(metric, entity, period, value)
    ledger.record("budget_exhausted_hour", "cmp_04", "2026-W48", 9.0)

    entries = ledger.entries()
    for _ in range(200):
        chosen = rng.sample(entries, k=rng.randint(1, 3))
        template = "Resultado:"
        expected = "Resultado:"
        refs = []
        for ev in chosen:
            template += f" {{{ev.evidence_id}}};"
            expected += f" {format_value(ev)};"
            refs.append(_ref(ledger, ev.evidence_id))
        rendered = render_claim(Claim(text_template=template, refs=refs), ledger)
        assert "{ev_" not in rendered
        assert rendered == expected


# ---------------------------------------------------------------------------
# CA-3: marcador desconocido
# ---------------------------------------------------------------------------


def test_ca_3_marcador_desconocido_en_claim_lanza_render_error() -> None:
    """CA-3.1: un marcador que no está en el libro lanza `RenderError`."""
    ledger = EvidenceLedger()
    ledger.record("spend", "all", "2026-W48", 1234.5)
    claim = Claim(
        text_template="Gasto {ev_9}",
        refs=[_ref(ledger, "ev_1")],
    )
    with pytest.raises(RenderError):
        render_claim(claim, ledger)


def test_ca_3_marcador_desconocido_en_respuesta_lanza_render_error() -> None:
    """CA-3.2: el mismo error si el marcador desconocido aparece dentro de `render_answer`."""
    ledger = EvidenceLedger()
    ledger.record("spend", "all", "2026-W48", 1234.5)
    answer = AgentAnswer(
        status=AnswerStatus.answered,
        root_causes=[],
        claims=[Claim(text_template="Gasto {ev_2}", refs=[_ref(ledger, "ev_1")])],
        actions=[],
    )
    with pytest.raises(RenderError):
        render_answer(answer, ledger)


# ---------------------------------------------------------------------------
# CA-4: batería fija de bordes
# ---------------------------------------------------------------------------

EDGE_TABLE = [
    # -0.0 se muestra sin signo
    ("spend", -0.0, "0,00 €"),
    ("cpa.delta_pct", -0.0, "0,0 %"),
    # un negativo que redondea a cero tampoco lleva signo
    ("spend", -0.001, "0,00 €"),
    # .5 → decimal con coma
    ("spend", 0.5, "0,50 €"),
    ("roas", 0.5, "0,50"),
    # más de un millón
    ("spend", 1000000.0, "1.000.000,00 €"),
    ("conversions", 1000000, "1.000.000"),
    ("revenue", 12345678.9, "12.345.678,90 €"),
]


@pytest.mark.parametrize(("metric", "value", "expected"), EDGE_TABLE)
def test_ca_4_bordes_fijos_de_formato(metric: str, value: float, expected: str) -> None:
    """CA-4.1: bordes de cero, signo, .5 y millones."""
    assert format_value(_ev(metric, value)) == expected


def test_ca_4_mismo_marcador_repetido_se_sustituye_en_cada_aparicion() -> None:
    """CA-4.2: el mismo marcador dos veces produce la misma cifra dos veces."""
    ledger = EvidenceLedger()
    ledger.record("spend", "all", "2026-W48", 1234.5)
    claim = Claim(
        text_template="Gasto {ev_1} y de nuevo {ev_1}",
        refs=[_ref(ledger, "ev_1")],
    )
    assert render_claim(claim, ledger) == "Gasto 1.234,50 € y de nuevo 1.234,50 €"


def test_ca_4_claim_con_cero_y_negativo_sin_signo_menos() -> None:
    """CA-4.3: un `-0.0` dentro de un claim sale como `0,00 €`, sin signo menos."""
    ledger = EvidenceLedger()
    ledger.record("spend", "all", "2026-W48", -0.0)
    claim = Claim(text_template="Gasto {ev_1}", refs=[_ref(ledger, "ev_1")])
    rendered = render_claim(claim, ledger)
    assert rendered == "Gasto 0,00 €"
    assert MINUS not in rendered


# ---------------------------------------------------------------------------
# Respuesta completa: texto y acciones con marca de aprobación humana
# ---------------------------------------------------------------------------


def test_render_answer_renderiza_claims_y_marca_acciones_para_aprobacion() -> None:
    """Respuesta contestada: una línea por claim y una acción con «requiere aprobación humana»."""
    ledger = EvidenceLedger()
    ledger.record("cpa", "meta", "2026-W48", 12.5)
    ledger.record("cpa.delta_pct", "meta", "2026-W48/2026-W47", 0.123)
    answer = AgentAnswer(
        status=AnswerStatus.answered,
        root_causes=[RootCause.cpc_increase],
        claims=[
            Claim(
                text_template="El CPA de Meta es {ev_1}, {ev_2} frente a la semana anterior",
                refs=[_ref(ledger, "ev_1"), _ref(ledger, "ev_2")],
            )
        ],
        actions=[
            Action(
                lever=Lever.adjust_bid,
                target_entity="meta",
                evidence_ids=["ev_1"],
                requires_human=True,
            )
        ],
    )
    rendered = render_answer(answer, ledger)
    assert rendered.text_lines == (
        "El CPA de Meta es 12,50 €, +12,3 % frente a la semana anterior",
    )
    assert len(rendered.actions) == 1
    assert "meta" in rendered.actions[0]
    assert "requiere aprobación humana" in rendered.actions[0]


# ---------------------------------------------------------------------------
# Decisión de coordinación: delta_abs y contrib_* llevan signo explícito
# ---------------------------------------------------------------------------

SIGNED_TABLE = [
    # delta_abs en EUR: signo + o U+2212, 2 decimales
    ("cpa.delta_abs", 1.2, "+1,20 €"),
    ("cpa.delta_abs", -0.8, f"{MINUS}0,80 €"),
    # delta_abs en ratio sin porcentaje: signo + o U+2212
    ("roas.delta_abs", 0.2, "+0,20"),
    # delta_abs de ctr y cvr: puntos porcentuales (pp)
    ("ctr.delta_abs", 0.0035, "+0,35 pp"),
    ("cvr.delta_abs", -0.0035, f"{MINUS}0,35 pp"),
    # delta_abs de count: signo explícito
    ("conversions.delta_abs", 1234, "+1.234"),
    # contrib_* usa la unidad de la métrica descompuesta, con signo
    ("cpc.contrib_cpc", 1.2, "+1,20 €"),
    ("aov.contrib_aov", -0.8, f"{MINUS}0,80 €"),
    ("cvr.contrib_cvr", -0.0035, f"{MINUS}0,35 pp"),
    # cero y redondeo a cero: sin signo
    ("cpa.delta_abs", 0.0, "0,00 €"),
    ("cpa.delta_abs", -0.001, "0,00 €"),
]


@pytest.mark.parametrize(("metric", "value", "expected"), SIGNED_TABLE)
def test_ca_1_delta_abs_y_contrib_llevan_signo_explicito(
    metric: str, value: float, expected: str
) -> None:
    """CA-1.5: delta_abs y contrib_* muestran signo explícito en la unidad de su métrica."""
    assert format_value(_ev(metric, value)) == expected


# ---------------------------------------------------------------------------
# Decisión de coordinación: palancas en español en las acciones
# ---------------------------------------------------------------------------

LEVER_LABELS = [
    (Lever.raise_budget, "Subir presupuesto"),
    (Lever.shift_budget, "Redistribuir presupuesto"),
    (Lever.adjust_bid, "Ajustar puja"),
    (Lever.fix_tracking, "Revisar el tracking"),
    (Lever.refresh_creative, "Renovar creatividades"),
    (Lever.review_landing, "Revisar la landing"),
]


@pytest.mark.parametrize(("lever", "label"), LEVER_LABELS)
def test_render_answer_presenta_cada_palanca_en_espanol(lever: Lever, label: str) -> None:
    """Cada palanca se presenta con su nombre en español y la marca de aprobación humana."""
    ledger = EvidenceLedger()
    ledger.record("cpa", "meta", "2026-W48", 12.5)
    answer = AgentAnswer(
        status=AnswerStatus.answered,
        root_causes=[],
        claims=[Claim(text_template="CPA {ev_1}", refs=[_ref(ledger, "ev_1")])],
        actions=[
            Action(
                lever=lever,
                target_entity="meta",
                evidence_ids=["ev_1"],
                requires_human=True,
            )
        ],
    )
    rendered = render_answer(answer, ledger)
    assert len(rendered.actions) == 1
    assert label in rendered.actions[0]
    assert "requiere aprobación humana" in rendered.actions[0]


# --- T4.5a: segmentos para resaltar cifras en la UI ---


def test_t45a_segments_join_to_rendered_claim_and_mark_each_marker():
    """Los segmentos reconstruyen exactamente el texto y marcan cada cifra con su evidencia."""
    from campaignpilot.agent.render import render_segments

    ledger = EvidenceLedger()
    first = ledger.record("cpa", "cmp_06", "2026-W48", 32.29)
    second = ledger.record("cpa.delta_pct", "cmp_06", "2026-W48/2026-W47", 0.317)
    claim = Claim(
        text_template=f"El CPA es {{{first.evidence_id}}} ({{{second.evidence_id}}}).",
        refs=[
            EvidenceRef(
                evidence_id=e.evidence_id, metric=e.metric, entity=e.entity, period=e.period
            )
            for e in (first, second)
        ],
    )

    segments = render_segments(claim, ledger)

    assert "".join(s.text for s in segments) == render_claim(claim, ledger)
    marked = [s for s in segments if s.evidence_id is not None]
    assert [s.evidence_id for s in marked] == [first.evidence_id, second.evidence_id]
    assert [s.text for s in marked] == ["32,29 €", "+31,7 %"]
    assert all(s.evidence_id is None for s in segments if s not in marked)


def test_t45a_segments_of_text_without_markers_is_one_plain_segment():
    """Un claim sin marcadores es un único segmento sin evidencia (borde)."""
    from campaignpilot.agent.render import render_segments

    claim = Claim(text_template="Semana estable.", refs=[])
    segments = render_segments(claim, EvidenceLedger())
    assert [(s.text, s.evidence_id) for s in segments] == [("Semana estable.", None)]
