"""Tests de los contratos compartidos de T0.2 (Entrega 1, en rojo).

Las aserciones miran el campo o el error exacto. Un error de modelo (validador de modelo)
se identifica con la ubicación `<modelo>`. Los tests fallan por aserción, nunca por import.
"""

import pytest
from pydantic import ValidationError

from campaignpilot.contracts import (
    Action,
    AgentAnswer,
    AnswerStatus,
    Channel,
    Claim,
    Evidence,
    EvidenceRef,
    Lever,
    RootCause,
)

ABSTENCIONES = [
    AnswerStatus.no_anomaly,
    AnswerStatus.insufficient_data,
    AnswerStatus.out_of_scope,
]


def _campos_con_error(exc: pytest.ExceptionInfo[ValidationError]) -> set[str]:
    """Devuelve el primer nivel de la ubicación de cada error (`<modelo>` si es de modelo)."""
    return {str(e["loc"][0]) if e["loc"] else "<modelo>" for e in exc.value.errors()}


def _ref() -> EvidenceRef:
    """Referencia válida a `ev_1`."""
    return EvidenceRef(evidence_id="ev_1", metric="cpc", entity="meta", period="2026-W48")


def _claim() -> Claim:
    """Claim válido con una referencia."""
    return Claim(text_template="El CPC de {ev_1} sube en Meta.", refs=[_ref()])


def _accion(**cambios) -> Action:
    """Acción válida con `requires_human=True`, sobrescribible por parámetros."""
    base = {
        "lever": Lever.adjust_bid,
        "target_entity": "Meta prospección",
        "evidence_ids": ["ev_1"],
        "requires_human": True,
    }
    base.update(cambios)
    return Action(**base)


def test_enum_values_match_spec():
    """Los valores de los enums coinciden exactamente con la especificación de T0.2."""
    assert {c.value for c in Channel} == {"google_search", "meta", "tiktok", "email"}
    assert {c.value for c in RootCause} == {
        "cpc_increase",
        "cvr_drop",
        "tracking_loss",
        "budget_cap",
        "creative_fatigue",
    }
    assert {c.value for c in Lever} == {
        "raise_budget",
        "shift_budget",
        "adjust_bid",
        "fix_tracking",
        "refresh_creative",
        "review_landing",
    }
    assert {s.value for s in AnswerStatus} == {
        "answered",
        "no_anomaly",
        "insufficient_data",
        "out_of_scope",
    }


def test_valid_answer_roundtrip():
    """Una respuesta `answered` válida sobrevive a serializar y volver a validar el JSON."""
    a = AgentAnswer(
        status=AnswerStatus.answered,
        root_causes=[RootCause.cpc_increase],
        claims=[_claim()],
        actions=[_accion()],
    )
    assert AgentAnswer.model_validate_json(a.model_dump_json()) == a


def test_answered_requires_claims():
    """`answered` sin claims se rechaza con un error de modelo."""
    with pytest.raises(ValidationError) as exc:
        AgentAnswer(
            status=AnswerStatus.answered,
            root_causes=[RootCause.cpc_increase],
            claims=[],
            actions=[],
        )
    assert "<modelo>" in _campos_con_error(exc)


@pytest.mark.parametrize("estado", ABSTENCIONES)
def test_abstention_rejects_causes(estado):
    """Una abstención con causas raíz se rechaza."""
    with pytest.raises(ValidationError) as exc:
        AgentAnswer(
            status=estado,
            root_causes=[RootCause.cpc_increase],
            claims=[Claim(text_template="Sin datos suficientes.", refs=[])],
            actions=[],
        )
    assert "<modelo>" in _campos_con_error(exc)


@pytest.mark.parametrize("estado", ABSTENCIONES)
def test_abstention_rejects_actions(estado):
    """Una abstención con acciones se rechaza."""
    with pytest.raises(ValidationError) as exc:
        AgentAnswer(
            status=estado,
            root_causes=[],
            claims=[Claim(text_template="Sin datos suficientes.", refs=[])],
            actions=[_accion()],
        )
    assert "<modelo>" in _campos_con_error(exc)


def test_abstention_with_explanation_claim():
    """Una abstención puede explicarse con un claim sin referencias (sin cifras)."""
    respuesta = AgentAnswer(
        status=AnswerStatus.insufficient_data,
        root_causes=[],
        claims=[Claim(text_template="No hay datos suficientes para el periodo.", refs=[])],
        actions=[],
    )
    assert respuesta.status == AnswerStatus.insufficient_data
    assert respuesta.claims[0].refs == []


def test_root_causes_max_two():
    """Más de dos causas raíz se rechaza en el campo `root_causes`."""
    with pytest.raises(ValidationError) as exc:
        AgentAnswer(
            status=AnswerStatus.answered,
            root_causes=[RootCause.cpc_increase, RootCause.cvr_drop, RootCause.tracking_loss],
            claims=[_claim()],
            actions=[],
        )
    assert "root_causes" in _campos_con_error(exc)


def test_root_causes_no_duplicates():
    """Una causa raíz repetida se rechaza."""
    with pytest.raises(ValidationError) as exc:
        AgentAnswer(
            status=AnswerStatus.answered,
            root_causes=[RootCause.cpc_increase, RootCause.cpc_increase],
            claims=[_claim()],
            actions=[],
        )
    assert {"root_causes", "<modelo>"} & _campos_con_error(exc)


def test_action_requires_evidence():
    """Una acción sin `evidence_ids` se rechaza."""
    with pytest.raises(ValidationError) as exc:
        _accion(evidence_ids=[])
    assert "evidence_ids" in _campos_con_error(exc)


def test_action_requires_human_true():
    """`requires_human` debe ser True y es obligatorio: False u omitido se rechazan."""
    with pytest.raises(ValidationError) as exc:
        _accion(requires_human=False)
    assert "requires_human" in _campos_con_error(exc)

    with pytest.raises(ValidationError) as exc:
        Action.model_validate(
            {
                "lever": "adjust_bid",
                "target_entity": "Meta prospección",
                "evidence_ids": ["ev_1"],
            }
        )
    assert "requires_human" in _campos_con_error(exc)


def test_action_evidence_ids_unique_and_valid():
    """`evidence_ids` no admite duplicados ni identificadores fuera del patrón."""
    with pytest.raises(ValidationError) as exc:
        _accion(evidence_ids=["ev_1", "ev_1"])
    assert {"evidence_ids", "<modelo>"} & _campos_con_error(exc)

    with pytest.raises(ValidationError) as exc:
        _accion(evidence_ids=["x"])
    assert "evidence_ids" in _campos_con_error(exc)


def test_blank_strings_rejected():
    """Las cadenas vacías o solo con espacios se rechazan (tras quitar espacios)."""
    with pytest.raises(ValidationError) as exc:
        _accion(target_entity="   ")
    assert "target_entity" in _campos_con_error(exc)

    with pytest.raises(ValidationError) as exc:
        Claim(text_template="", refs=[])
    assert "text_template" in _campos_con_error(exc)


def test_evidence_value_finite():
    """`Evidence.value` no admite NaN ni infinito."""
    base = {
        "evidence_id": "ev_1",
        "metric": "cpc",
        "entity": "meta",
        "period": "2026-W48",
        "unit": "EUR",
    }
    with pytest.raises(ValidationError) as exc:
        Evidence(**base, value=float("nan"))
    assert "value" in _campos_con_error(exc)

    with pytest.raises(ValidationError) as exc:
        Evidence(**base, value=float("inf"))
    assert "value" in _campos_con_error(exc)


def test_evidence_id_pattern():
    """`EvidenceId` acepta solo `ev_<dígitos>`."""
    assert _ref().evidence_id == "ev_1"
    assert (
        EvidenceRef(evidence_id="ev_12", metric="cpc", entity="meta", period="2026-W48").evidence_id
        == "ev_12"
    )
    for invalido in ("12", "ev_", "EV_1"):
        with pytest.raises(ValidationError) as exc:
            EvidenceRef(evidence_id=invalido, metric="cpc", entity="meta", period="2026-W48")
        assert "evidence_id" in _campos_con_error(exc)


def test_extra_fields_forbidden():
    """Un campo adicional (texto libre colado por el LLM) se rechaza."""
    datos = {
        "status": "answered",
        "root_causes": [],
        "claims": [{"text_template": "El CPC sube.", "refs": []}],
        "actions": [],
        "answer": "texto libre no permitido",
    }
    with pytest.raises(ValidationError) as exc:
        AgentAnswer.model_validate(datos)
    assert "answer" in _campos_con_error(exc)


def test_json_schema_exportable():
    """El esquema exportado limita `root_causes` a 2 y marca `requires_human` como requerido."""
    esquema_respuesta = AgentAnswer.model_json_schema()
    assert esquema_respuesta["properties"]["root_causes"].get("maxItems") == 2

    esquema_accion = Action.model_json_schema()
    assert "requires_human" in esquema_accion.get("required", [])
