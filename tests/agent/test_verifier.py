"""Tests del verificador (T3.5, CA-1 a CA-6).

Notación: cada docstring empieza con el criterio de aceptación correspondiente. Las
propiedades usan `random.Random` con semilla fija y no añaden dependencias de testing.
"""

import random

import pytest

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.agent.verifier import (
    LEVER_TABLE,
    VerificationErrorCode,
    prune_unverified,
    verify,
)
from campaignpilot.contracts import (
    Action,
    AgentAnswer,
    AnswerStatus,
    Claim,
    EvidenceRef,
    Lever,
    RootCause,
)
from campaignpilot.generator.labels import DEFAULT_LEVERS

SEED = 20261206
CAMPAIGN_CHANNELS = {"cmp_01": "meta", "cmp_06": "google_search"}

_VALID_LEVERS = {
    RootCause.cpc_increase: (Lever.adjust_bid, Lever.shift_budget),
    RootCause.cvr_drop: (Lever.review_landing,),
    RootCause.tracking_loss: (Lever.fix_tracking,),
    RootCause.budget_cap: (Lever.raise_budget, Lever.shift_budget),
    RootCause.creative_fatigue: (Lever.refresh_creative,),
}


def _random_valid_answers(
    rng: random.Random, ledger: EvidenceLedger, count: int = 200
) -> list[AgentAnswer]:
    """Genera respuestas válidas que citan evidencias distintas del libro aleatorio."""
    metrics = ("cpc", "cvr")
    periods = ("2026-W47", "2026-W48")
    evidences = []
    for _ in range(count + 1):
        metric = rng.choice(metrics)
        period = rng.choice(periods)
        value = rng.uniform(0.01, 500.0)
        evidences.append(ledger.record(metric, "cmp_06", period, value))

    answers = []
    for ev in evidences[:count]:
        cause = rng.choice(tuple(RootCause))
        lever = rng.choice(_VALID_LEVERS[cause])
        ref = EvidenceRef(
            evidence_id=ev.evidence_id,
            metric=ev.metric,
            entity=ev.entity,
            period=ev.period,
        )
        answers.append(
            AgentAnswer(
                status=AnswerStatus.answered,
                root_causes=[cause],
                claims=[Claim(text_template=f"Resultado {{ev_{ev.evidence_id[3:]}}}.", refs=[ref])],
                actions=[
                    Action(
                        lever=lever,
                        target_entity="cmp_06",
                        evidence_ids=[ev.evidence_id],
                        requires_human=True,
                    )
                ],
            )
        )
    return answers


def _replace_claim(answer: AgentAnswer, claim: Claim) -> AgentAnswer:
    """Devuelve una respuesta de prueba con un solo claim actualizado."""
    return answer.model_copy(update={"claims": [claim]})


def _mutate(answer: AgentAnswer, code: VerificationErrorCode, index: int) -> AgentAnswer:
    """Aplica una única mutación enfocada en el código indicado."""
    claim = answer.claims[0]
    ref = claim.refs[0]
    action = answer.actions[0]

    if code == VerificationErrorCode.unknown_evidence:
        changed_ref = ref.model_copy(update={"evidence_id": "ev_999999"})
        return _replace_claim(
            answer,
            claim.model_copy(update={"text_template": "Dato {ev_999999}.", "refs": [changed_ref]}),
        )
    if code == VerificationErrorCode.ref_mismatch_metric:
        other_metric = "cvr" if ref.metric == "cpc" else "cpc"
        changed_ref = ref.model_copy(update={"metric": other_metric})
        return _replace_claim(answer, claim.model_copy(update={"refs": [changed_ref]}))
    if code == VerificationErrorCode.ref_mismatch_entity:
        changed_ref = ref.model_copy(update={"entity": "cmp_01"})
        return _replace_claim(answer, claim.model_copy(update={"refs": [changed_ref]}))
    if code == VerificationErrorCode.ref_mismatch_period:
        other_period = "2026-W47" if ref.period == "2026-W48" else "2026-W48"
        changed_ref = ref.model_copy(update={"period": other_period})
        return _replace_claim(answer, claim.model_copy(update={"refs": [changed_ref]}))
    if code == VerificationErrorCode.marker_without_ref:
        return _replace_claim(
            answer,
            claim.model_copy(update={"text_template": f"{claim.text_template} {{ev_201}}"}),
        )
    if code == VerificationErrorCode.ref_without_marker:
        return _replace_claim(answer, claim.model_copy(update={"text_template": "Dato citado."}))
    if code == VerificationErrorCode.claim_without_refs:
        return _replace_claim(
            answer,
            claim.model_copy(update={"text_template": "Dato sin fuente.", "refs": []}),
        )
    if code == VerificationErrorCode.literal_digit:
        return _replace_claim(
            answer,
            claim.model_copy(update={"text_template": f"{claim.text_template} 20 %"}),
        )
    if code == VerificationErrorCode.number_word:
        return _replace_claim(
            answer,
            claim.model_copy(update={"text_template": f"{claim.text_template} doble"}),
        )
    if code == VerificationErrorCode.action_unknown_evidence:
        return answer.model_copy(
            update={"actions": [action.model_copy(update={"evidence_ids": ["ev_999999"]})]}
        )
    if code == VerificationErrorCode.action_unknown_entity:
        return answer.model_copy(
            update={"actions": [action.model_copy(update={"target_entity": "cmp_99"})]}
        )
    if code == VerificationErrorCode.action_entity_mismatch:
        return answer.model_copy(
            update={"actions": [action.model_copy(update={"target_entity": "cmp_01"})]}
        )
    if code == VerificationErrorCode.lever_incoherent:
        incompatible = (
            Lever.fix_tracking
            if answer.root_causes[0] != RootCause.tracking_loss
            else Lever.review_landing
        )
        return answer.model_copy(
            update={"actions": [action.model_copy(update={"lever": incompatible})]}
        )
    raise AssertionError(f"Mutación no implementada: {code}")


def test_ca_1_propiedad_acepta_200_respuestas_validas_sobre_libro_aleatorio() -> None:
    """CA-1: cada respuesta generada cita coherentemente su evidencia y su acción."""
    rng = random.Random(SEED)
    ledger = EvidenceLedger()
    answers = _random_valid_answers(rng, ledger)

    assert len(answers) == 200
    for answer in answers:
        report = verify(answer, ledger, CAMPAIGN_CHANNELS)
        assert report.ok is True
        assert report.issues == []


@pytest.mark.parametrize("code", list(VerificationErrorCode))
def test_ca_2_propiedad_rechaza_200_mutaciones_por_codigo(code: VerificationErrorCode) -> None:
    """CA-2: cada respuesta válida rechaza la mutación correspondiente al código."""
    rng = random.Random(SEED)
    ledger = EvidenceLedger()
    answers = _random_valid_answers(rng, ledger)
    missing: list[int] = []

    for index, answer in enumerate(answers):
        report = verify(_mutate(answer, code, index), ledger, CAMPAIGN_CHANNELS)
        if report.ok or code not in {issue.code for issue in report.issues}:
            missing.append(index)

    assert missing == [], f"{code}: mutación no rechazada en {len(missing)} respuestas"


def _answer_with_text(text: str, ledger: EvidenceLedger) -> AgentAnswer:
    """Construye una respuesta citada con un marcador válido."""
    ev = ledger.get("ev_1")
    return AgentAnswer(
        status=AnswerStatus.answered,
        root_causes=[],
        claims=[
            Claim(
                text_template=text,
                refs=[
                    EvidenceRef(
                        evidence_id=ev.evidence_id,
                        metric=ev.metric,
                        entity=ev.entity,
                        period=ev.period,
                    )
                ],
            )
        ],
        actions=[],
    )


@pytest.mark.parametrize(
    "text",
    [
        "Campaña cmp_07: {ev_1}.",
        "Semana 2026-W48: {ev_1}.",
        "Corte meta|hour=14: {ev_1}.",
        "una caída de {ev_1} en uno de los canales.",
    ],
)
def test_ca_3_excepciones_validas_a_digitos_y_numerales(text: str) -> None:
    """CA-3: entidades, periodos y el uso de «una»/«uno» se aceptan."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-W48", 12.5)
    report = verify(_answer_with_text(text, ledger), ledger, {"cmp_07": "meta"})

    assert report.ok is True
    assert VerificationErrorCode.literal_digit not in {issue.code for issue in report.issues}
    assert VerificationErrorCode.number_word not in {issue.code for issue in report.issues}


@pytest.mark.parametrize(
    ("text", "expected_code"),
    [
        ("Campaña cmp_99: {ev_1}.", VerificationErrorCode.literal_digit),
        ("Semana W48: {ev_1}.", VerificationErrorCode.literal_digit),
        ("Valor 48: {ev_1}.", VerificationErrorCode.literal_digit),
        ("Semana 2026-W48x: {ev_1}.", VerificationErrorCode.literal_digit),
        ("Corte meta|hour=25: {ev_1}.", VerificationErrorCode.literal_digit),
        ("Valor ٣: {ev_1}.", VerificationErrorCode.literal_digit),
        ("Hay doble gasto: {ev_1}.", VerificationErrorCode.number_word),
        (
            "Hay cero, dos, tres, cuatro, cinco, seis, siete, ocho, nueve y diez: {ev_1}.",
            VerificationErrorCode.number_word,
        ),
        ("Hay veinte, cien y mil: {ev_1}.", VerificationErrorCode.number_word),
        ("Hay triple, mitad y por ciento: {ev_1}.", VerificationErrorCode.number_word),
    ],
)
def test_ca_3_excepciones_rechaza_digitos_o_numerales_no_permitidos(
    text: str, expected_code: VerificationErrorCode
) -> None:
    """CA-3: tokens numéricos no exceptuados reciben el código tipado esperado."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-W48", 12.5)
    report = verify(_answer_with_text(text, ledger), ledger, {"cmp_07": "meta"})

    assert report.ok is False
    assert expected_code in {issue.code for issue in report.issues}


def test_ca_4_propiedad_de_cierre_y_poda_total_a_insufficient_data() -> None:
    """CA-4: la poda de respuestas mutadas cierra la verificación y permite abstenerse."""
    rng = random.Random(SEED)
    ledger = EvidenceLedger()
    answers = _random_valid_answers(rng, ledger)

    for index, answer in enumerate(answers):
        code = tuple(VerificationErrorCode)[index % len(VerificationErrorCode)]
        mutated = _mutate(answer, code, index)
        report = verify(mutated, ledger, CAMPAIGN_CHANNELS)
        pruned = prune_unverified(mutated, report)
        validated = AgentAnswer.model_validate(pruned.model_dump())
        assert verify(validated, ledger, CAMPAIGN_CHANNELS).ok is True

    answer = _mutate(answers[0], VerificationErrorCode.claim_without_refs, 0)
    report = verify(answer, ledger, CAMPAIGN_CHANNELS)
    fully_pruned = prune_unverified(answer, report)
    assert fully_pruned.status == AnswerStatus.insufficient_data
    assert fully_pruned.root_causes == []
    assert fully_pruned.claims == []
    assert fully_pruned.actions == []
    assert AgentAnswer.model_validate(fully_pruned.model_dump()) == fully_pruned


def test_ca_5_tabla_de_palancas_coincide_con_default_levers() -> None:
    """CA-5: la copia independiente del agente coincide con la tabla del generador."""
    assert LEVER_TABLE == DEFAULT_LEVERS


def test_ca_6_bordes_de_entidad_claim_sin_refs_y_accion_de_canal() -> None:
    """CA-6: entidades de acción, canal de campaña, claims sin refs y cortes no planos."""
    ledger = EvidenceLedger()
    ev = ledger.record("cpc", "cmp_06", "2026-W48", 2.5)
    ref = EvidenceRef(
        evidence_id=ev.evidence_id,
        metric=ev.metric,
        entity=ev.entity,
        period=ev.period,
    )
    base = AgentAnswer(
        status=AnswerStatus.answered,
        root_causes=[RootCause.cpc_increase],
        claims=[Claim(text_template="CPC {ev_1}.", refs=[ref])],
        actions=[],
    )

    mismatched_campaign = base.model_copy(
        update={
            "actions": [
                Action(
                    lever=Lever.adjust_bid,
                    target_entity="cmp_01",
                    evidence_ids=[ev.evidence_id],
                    requires_human=True,
                )
            ]
        }
    )
    mismatch_report = verify(mismatched_campaign, ledger, CAMPAIGN_CHANNELS)
    assert VerificationErrorCode.action_entity_mismatch in {
        issue.code for issue in mismatch_report.issues
    }

    channel_action = base.model_copy(
        update={
            "actions": [
                Action(
                    lever=Lever.adjust_bid,
                    target_entity="google_search",
                    evidence_ids=[ev.evidence_id],
                    requires_human=True,
                )
            ]
        }
    )
    assert verify(channel_action, ledger, CAMPAIGN_CHANNELS).ok is True

    no_refs = base.model_copy(update={"claims": [Claim(text_template="Sin fuente.", refs=[])]})
    no_refs_report = verify(no_refs, ledger, CAMPAIGN_CHANNELS)
    assert VerificationErrorCode.claim_without_refs in {
        issue.code for issue in no_refs_report.issues
    }

    cut_action = base.model_copy(
        update={
            "actions": [
                Action(
                    lever=Lever.adjust_bid,
                    target_entity="cmp_06|hour=14",
                    evidence_ids=[ev.evidence_id],
                    requires_human=True,
                )
            ]
        }
    )
    cut_report = verify(cut_action, ledger, CAMPAIGN_CHANNELS)
    assert VerificationErrorCode.action_unknown_entity in {
        issue.code for issue in cut_report.issues
    }


def test_t36_corte_de_prosa_acepta_valor_de_campana_existente() -> None:
    """CA-4: un corte citado es válido cuando su valor identifica una campaña conocida."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-W48", 12.5)
    report = verify(
        _answer_with_text("Corte all|campaign=cmp_07: {ev_1}.", ledger),
        ledger,
        {"cmp_07": "meta"},
    )

    assert report.ok is True


def test_t36_corte_de_prosa_rechaza_valor_de_campana_inexistente() -> None:
    """CA-4: el corte all no autoriza inventar el valor de una campaña."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-W48", 12.5)
    report = verify(
        _answer_with_text("Corte all|campaign=cmp_99: {ev_1}.", ledger),
        ledger,
        {"cmp_07": "meta"},
    )

    assert report.ok is False
    assert VerificationErrorCode.literal_digit in {issue.code for issue in report.issues}


def test_t36_action_rechaza_entidad_all() -> None:
    """CA-4: all es un alcance de consulta, no una entidad de destino de acción."""
    ledger = EvidenceLedger()
    ledger.record("cpc", "cmp_06", "2026-W48", 2.5)
    answer = _answer_with_text("Dato {ev_1}.", ledger)
    answer = answer.model_copy(
        update={
            "root_causes": [RootCause.cpc_increase],
            "actions": [
                Action(
                    lever=Lever.adjust_bid,
                    target_entity="all",
                    evidence_ids=["ev_1"],
                    requires_human=True,
                )
            ],
        }
    )

    report = verify(answer, ledger, {"cmp_06": "meta"})

    assert VerificationErrorCode.action_unknown_entity in {issue.code for issue in report.issues}


def test_t36_action_acepta_entidad_de_campana_conocida() -> None:
    """CA-4: una acción dirigida a una campaña plana citada sigue siendo válida."""
    ledger = EvidenceLedger()
    ledger.record("cpc", "cmp_06", "2026-W48", 2.5)
    answer = _answer_with_text("Dato {ev_1}.", ledger)
    answer = answer.model_copy(
        update={
            "root_causes": [RootCause.cpc_increase],
            "actions": [
                Action(
                    lever=Lever.adjust_bid,
                    target_entity="cmp_06",
                    evidence_ids=["ev_1"],
                    requires_human=True,
                )
            ],
        }
    )

    assert verify(answer, ledger, {"cmp_06": "meta"}).ok is True


def test_t36_semana_en_prosa_es_componente_de_periodo_comparado() -> None:
    """CA-4: una semana mencionada en prosa puede ser componente de una comparación citada."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-W48/2026-W47", 12.5)
    report = verify(
        _answer_with_text("En 2026-W47 cambió: {ev_1}.", ledger),
        ledger,
        {"cmp_07": "meta"},
    )

    assert report.ok is True


def test_t36_semana_en_prosa_no_citada_es_literal_digit() -> None:
    """CA-4: una semana parseable pero ausente del libro no puede aparecer en prosa."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-W48/2026-W47", 12.5)
    report = verify(
        _answer_with_text("En 2026-W46 cambió: {ev_1}.", ledger),
        ledger,
        {"cmp_07": "meta"},
    )

    assert VerificationErrorCode.literal_digit in {issue.code for issue in report.issues}


def test_t36_fecha_en_prosa_es_componente_de_periodo_comparado() -> None:
    """CA-4: una fecha diaria puede citarse si aparece en una comparación del libro."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-11-24/2026-11-23", 12.5)
    report = verify(
        _answer_with_text("El 2026-11-23 fue distinto: {ev_1}.", ledger),
        ledger,
        {"cmp_07": "meta"},
    )

    assert report.ok is True


def test_t36_fecha_en_prosa_ausente_es_literal_digit() -> None:
    """CA-4: una fecha ISO parseable pero ausente del libro debe rechazarse."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-11-24/2026-11-23", 12.5)
    report = verify(
        _answer_with_text("El 2026-11-22 fue distinto: {ev_1}.", ledger),
        ledger,
        {"cmp_07": "meta"},
    )

    assert VerificationErrorCode.literal_digit in {issue.code for issue in report.issues}


@pytest.mark.parametrize("character", ["½", "²", "①"])
def test_t36_caracter_numeric_unicode_es_literal_digit(character: str) -> None:
    """CA-5: cualquier carácter Unicode numérico fuera de tokens autorizados se rechaza."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-W48", 12.5)
    report = verify(
        _answer_with_text(f"Aumentó {character}: {{ev_1}}.", ledger), ledger, {"cmp_07": "meta"}
    )

    assert VerificationErrorCode.literal_digit in {issue.code for issue in report.issues}


@pytest.mark.parametrize(
    "word",
    [
        "once",
        "doce",
        "trece",
        "catorce",
        "quince",
        "dieciséis",
        "diecisiete",
        "dieciocho",
        "diecinueve",
        "veintiuno",
        "veintidós",
        "veintitrés",
        "veinticuatro",
        "veinticinco",
        "veintiséis",
        "veintisiete",
        "veintiocho",
        "veintinueve",
        "treinta",
        "cuarenta",
        "cincuenta",
        "sesenta",
        "setenta",
        "ochenta",
        "noventa",
        "ciento",
        "doscientos",
        "trescientos",
        "cuatrocientos",
        "quinientos",
        "seiscientos",
        "setecientos",
        "ochocientos",
        "novecientos",
        "millón",
        "millones",
    ],
)
def test_t36_numeral_espanol_se_rechaza(word: str) -> None:
    """CA-5: los numerales españoles ampliados disparan number_word."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-W48", 12.5)
    report = verify(
        _answer_with_text(f"Aumentó {word}: {{ev_1}}.", ledger), ledger, {"cmp_07": "meta"}
    )

    assert VerificationErrorCode.number_word in {issue.code for issue in report.issues}


def _empty_ledger_answer(status: AnswerStatus, text: str) -> AgentAnswer:
    """Construye una abstención con un claim sin referencias para libro vacío."""
    return AgentAnswer(
        status=status,
        root_causes=[],
        claims=[Claim(text_template=text, refs=[])],
        actions=[],
    )


@pytest.mark.parametrize("status", [AnswerStatus.insufficient_data, AnswerStatus.out_of_scope])
def test_t64_ca1_libro_vacio_acepta_analysis_week_y_rechaza_reference_week(
    status: AnswerStatus,
) -> None:
    """CA-1 (T6.4): con libro vacío, analysis_week se acepta y reference_week da literal_digit."""
    ledger = EvidenceLedger()
    accepted = verify(
        _empty_ledger_answer(status, "Sin datos suficientes en 2026-W48."),
        ledger,
        CAMPAIGN_CHANNELS,
        analysis_week="2026-W48",
    )
    assert accepted.ok is True
    assert accepted.issues == []

    rejected = verify(
        _empty_ledger_answer(status, "Sin datos frente a 2026-W47."),
        ledger,
        CAMPAIGN_CHANNELS,
        analysis_week="2026-W48",
    )
    assert rejected.ok is False
    assert VerificationErrorCode.literal_digit in {issue.code for issue in rejected.issues}


@pytest.mark.parametrize(
    "bad_week",
    [
        "48",
        "2026-W48/2026-W47",
        "2026-11-23..2026-11-29",
        "2025-W53",
        "٢٠٢٦-W٤٨",
        "",
        "2026-W00",
        "2026-W54",
    ],
)
def test_t64_ca2_analysis_week_invalida_lanza_value_error(bad_week: str) -> None:
    """CA-2 (T6.4): la validación cerrada de analysis_week rechaza formatos o semanas inválidas."""
    answer = _empty_ledger_answer(AnswerStatus.insufficient_data, "Sin datos suficientes.")
    with pytest.raises(ValueError):
        verify(answer, EvidenceLedger(), CAMPAIGN_CHANNELS, analysis_week=bad_week)


@pytest.mark.parametrize(
    "token",
    [
        "2026-w48",
        "2026-W4",
        "2026-W048",
        "2025-W53",
        "2026-W53",
        "2026-02-30",
        "2026-W48.5",
        "2026-W48-01",
        "2026-W48/2026-W47",
        "٢٠٢٦-W٤٨",
    ],
)
def test_t64_ca3_formas_casi_canonicas_dan_literal_digit(token: str) -> None:
    """CA-3 (T6.4): formas casi canónicas de semana o fecha se rechazan con literal_digit."""
    answer = _empty_ledger_answer(AnswerStatus.insufficient_data, f"Sin datos en {token}.")
    report = verify(answer, EvidenceLedger(), CAMPAIGN_CHANNELS, analysis_week="2026-W48")

    assert report.ok is False
    assert VerificationErrorCode.literal_digit in {issue.code for issue in report.issues}


@pytest.mark.parametrize(
    "text",
    [
        "Sin datos en 2026-W48.",
        "Sin datos (2026-W48)",
        "Sin datos en 2026-W48,",
    ],
)
def test_t64_ca4_puntuacion_adyacente_se_acepta(text: str) -> None:
    """CA-4 (T6.4): la puntuación adyacente a analysis_week no impide aceptarla."""
    answer = _empty_ledger_answer(AnswerStatus.insufficient_data, text)
    report = verify(answer, EvidenceLedger(), CAMPAIGN_CHANNELS, analysis_week="2026-W48")

    assert report.ok is True


def test_t64_ca4_cifra_tras_semana_con_puntuacion_da_literal_digit() -> None:
    """CA-4 (T6.4): un porcentaje tras analysis_week sigue disparando literal_digit."""
    answer = _empty_ledger_answer(AnswerStatus.insufficient_data, "2026-W48: 15 %")
    report = verify(answer, EvidenceLedger(), CAMPAIGN_CHANNELS, analysis_week="2026-W48")

    assert report.ok is False
    assert VerificationErrorCode.literal_digit in {issue.code for issue in report.issues}


def test_t64_ca5_rango_diario_del_libro_acepta_extremos_y_rechaza_fuera() -> None:
    """CA-5 (T6.4): un rango diario en el libro acepta sus dos extremos y rechaza otra fecha."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-11-23..2026-11-29", 12.5)

    ok_report = verify(
        _answer_with_text("Entre 2026-11-23 y 2026-11-29: {ev_1}.", ledger),
        ledger,
        {"cmp_07": "meta"},
    )
    assert ok_report.ok is True

    bad_report = verify(
        _answer_with_text("Hasta 2026-11-30: {ev_1}.", ledger),
        ledger,
        {"cmp_07": "meta"},
    )
    assert bad_report.ok is False
    assert VerificationErrorCode.literal_digit in {issue.code for issue in bad_report.issues}


def test_t64_ca6_propiedad_de_cierre_con_analysis_week_y_libro_vacio() -> None:
    """CA-6 (T6.4): prune_unverified cierra la verificación con analysis_week y libro vacío."""
    ledger = EvidenceLedger()

    only_invalid = _empty_ledger_answer(AnswerStatus.insufficient_data, "Sin datos en 2026-W47.")
    report_invalid = verify(only_invalid, ledger, CAMPAIGN_CHANNELS, analysis_week="2026-W48")
    assert report_invalid.ok is False
    pruned_empty = prune_unverified(only_invalid, report_invalid)
    assert pruned_empty.status == AnswerStatus.insufficient_data
    assert pruned_empty.claims == []
    assert verify(pruned_empty, ledger, CAMPAIGN_CHANNELS, analysis_week="2026-W48").ok is True

    mixed = AgentAnswer(
        status=AnswerStatus.insufficient_data,
        root_causes=[],
        claims=[
            Claim(text_template="Sin datos en 2026-W48.", refs=[]),
            Claim(text_template="Variación de 15 %.", refs=[]),
        ],
        actions=[],
    )
    report_mixed = verify(mixed, ledger, CAMPAIGN_CHANNELS, analysis_week="2026-W48")
    pruned_mixed = prune_unverified(mixed, report_mixed)
    assert len(pruned_mixed.claims) == 1
    assert pruned_mixed.claims[0].text_template == "Sin datos en 2026-W48."
    assert verify(pruned_mixed, ledger, CAMPAIGN_CHANNELS, analysis_week="2026-W48").ok is True


def test_t64_ca7_propiedad_determinista_cadenas_fuera_de_periodos_dan_literal_digit() -> None:
    """CA-7 (T6.4): 240 cadenas aleatorias fuera de {analysis_week} dan siempre literal_digit."""
    rng = random.Random(20261215)
    ledger = EvidenceLedger()
    tokens: list[str] = []

    for _ in range(80):
        tokens.append(str(rng.randint(1, 9999)))
    for _ in range(80):
        year = rng.randint(2020, 2028)
        month = rng.randint(1, 12)
        day = rng.randint(1, 28)
        tokens.append(f"{year:04d}-{month:02d}-{day:02d}")
    while len(tokens) < 240:
        year = rng.randint(2020, 2028)
        week = rng.randint(1, 52)
        candidate = f"{year:04d}-W{week:02d}"
        if candidate != "2026-W48":
            tokens.append(candidate)

    for token in tokens:
        answer = _empty_ledger_answer(AnswerStatus.insufficient_data, f"Dato {token}.")
        report = verify(answer, ledger, CAMPAIGN_CHANNELS, analysis_week="2026-W48")
        assert report.ok is False, f"No rechazado: {token}"
        assert VerificationErrorCode.literal_digit in {issue.code for issue in report.issues}
