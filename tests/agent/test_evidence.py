"""Tests del libro de evidencias (T3.1, CA-3).

Notación: cada docstring empieza con el número de criterio y de test (p. ej. «CA-3.1»).
"""

import math

import pytest

from campaignpilot.agent.evidence import EvidenceLedger
from campaignpilot.contracts import Evidence


def test_ca_3_1_record_asigna_ev_1_y_la_unidad_del_catalogo() -> None:
    """CA-3.1: la primera evidencia es `ev_1` y su unidad sale del catálogo."""
    ledger = EvidenceLedger()
    ev = ledger.record("cpa", "cmp_07", "2026-W48", 12.5)
    assert ev == Evidence(
        evidence_id="ev_1",
        metric="cpa",
        entity="cmp_07",
        period="2026-W48",
        value=12.5,
        unit="EUR",
    )


def test_ca_3_1_unidad_hora_y_derivada_salen_del_catalogo() -> None:
    """CA-3.1 (borde): `budget_exhausted_hour` usa `hour`; una derivada, la de su base."""
    ledger = EvidenceLedger()
    hour_ev = ledger.record("budget_exhausted_hour", "cmp_04", "2026-W48", 14.0)
    delta_ev = ledger.record("cpa.delta_abs", "cmp_07", "2026-W48/2026-W47", -1.5)
    assert hour_ev.unit == "hour"
    assert delta_ev.unit == "EUR"
    assert delta_ev.evidence_id == "ev_2"


def test_ca_3_2_ids_son_secuenciales_en_orden_de_registro() -> None:
    """CA-3.2: cada nueva tupla recibe el siguiente id, sin huecos."""
    ledger = EvidenceLedger()
    ids = [
        ledger.record("spend", "cmp_01", "2026-W48", 100.0).evidence_id,
        ledger.record("spend", "cmp_02", "2026-W48", 200.0).evidence_id,
        ledger.record("spend", "cmp_03", "2026-W48", 300.0).evidence_id,
    ]
    assert ids == ["ev_1", "ev_2", "ev_3"]
    assert len(ledger) == 3


def test_ca_3_3_registrar_la_misma_tupla_devuelve_el_mismo_id() -> None:
    """CA-3.3: la idempotencia no duplica la evidencia."""
    ledger = EvidenceLedger()
    first = ledger.record("cpa", "cmp_07", "2026-W48", 12.5)
    second = ledger.record("cpa", "cmp_07", "2026-W48", 12.5)
    assert second.evidence_id == first.evidence_id == "ev_1"
    assert len(ledger) == 1


def test_ca_3_3_mismo_metric_entity_periodo_con_otro_valor_es_otra_evidencia() -> None:
    """CA-3.3 (borde): la tupla completa incluye el valor, así que cambiarlo crea otro id."""
    ledger = EvidenceLedger()
    ledger.record("cpa", "cmp_07", "2026-W48", 12.5)
    other = ledger.record("cpa", "cmp_07", "2026-W48", 13.0)
    assert other.evidence_id == "ev_2"
    assert len(ledger) == 2


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_ca_3_4_valores_no_finitos_se_rechazan(value: float) -> None:
    """CA-3.4 (negativo): NaN e infinitos no entran en el libro."""
    ledger = EvidenceLedger()
    with pytest.raises(ValueError):
        ledger.record("spend", "cmp_07", "2026-W48", value)
    assert len(ledger) == 0


@pytest.mark.parametrize(
    "metric",
    ["foo", "cpa_", "cpa.median", "cpa.delta_pct.delta_abs", "roas.share"],
)
def test_ca_3_5_metricas_desconocidas_o_invalidas_se_rechazan(metric: str) -> None:
    """CA-3.5 (negativo): métrica fuera de catálogo, derivada encadenada o `share` sobre ratio."""
    ledger = EvidenceLedger()
    with pytest.raises(ValueError):
        ledger.record(metric, "cmp_07", "2026-W48", 1.0)
    assert len(ledger) == 0


@pytest.mark.parametrize("entity", ["meta|hour=25", "cmp_07|color=red", ""])
def test_ca_3_6_entidades_mal_formadas_se_rechazan(entity: str) -> None:
    """CA-3.6 (negativo): una entidad fuera de convención no se registra."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-W48", 1.0)
    assert len(ledger) == 1, "una entidad válida debe registrarse antes de probar la inválida"
    with pytest.raises(ValueError):
        ledger.record("spend", entity, "2026-W48", 1.0)
    assert len(ledger) == 1, "la inválida no se añade; la válida sigue"


@pytest.mark.parametrize("period", ["2026-W48x", "48", "W48", "2026-02-30"])
def test_ca_3_7_periodos_mal_formados_se_rechazan(period: str) -> None:
    """CA-3.7 (negativo): un periodo mal formado no se registra."""
    ledger = EvidenceLedger()
    with pytest.raises(ValueError):
        ledger.record("spend", "cmp_07", period, 1.0)
    assert len(ledger) == 0


def test_ca_3_8_get_devuelve_la_evidencia_y_falla_con_id_desconocido() -> None:
    """CA-3.8: `get` recupera por id y lanza `KeyError` si el id no existe."""
    ledger = EvidenceLedger()
    ev = ledger.record("spend", "cmp_07", "2026-W48", 100.0)
    assert ev.evidence_id == "ev_1"
    assert ledger.get("ev_1") == ev
    with pytest.raises(KeyError):
        ledger.get("ev_99")


def test_ca_3_9_contains_y_len_reflejan_el_contenido() -> None:
    """CA-3.9: `in` y `len` cuentan solo lo registrado."""
    ledger = EvidenceLedger()
    assert len(ledger) == 0
    assert "ev_1" not in ledger
    ledger.record("spend", "cmp_07", "2026-W48", 100.0)
    assert "ev_1" in ledger
    assert "ev_2" not in ledger
    assert len(ledger) == 1


def test_ca_3_10_entries_devuelve_tupla_en_orden_de_registro() -> None:
    """CA-3.10: `entries()` es una tupla en el orden en que se registró cada evidencia."""
    ledger = EvidenceLedger()
    ledger.record("spend", "cmp_07", "2026-W48", 100.0)
    ledger.record("cpa", "cmp_07", "2026-W48", 12.5)
    entries = ledger.entries()
    assert isinstance(entries, tuple)
    assert [e.evidence_id for e in entries] == ["ev_1", "ev_2"]
    assert [e.metric for e in entries] == ["spend", "cpa"]
