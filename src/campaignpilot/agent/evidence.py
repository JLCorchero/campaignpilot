"""Libro de evidencias: registra cifras con id secuencial y las hace citables por `ev_N`.

STUB de la T3.1: no guarda nada. Los tests de `tests/agent/test_evidence.py` deben fallar
por aserción hasta la implementación.
"""

from collections.abc import Hashable

from campaignpilot.contracts import Evidence


class EvidenceLedger:
    """Libro de evidencias en memoria (stub)."""

    def __init__(self) -> None:
        """Crea un libro vacío."""

    def record(self, metric: str, entity: str, period: str, value: float) -> Evidence:
        """Registra una cifra y devuelve su evidencia (stub: siempre `ev_0`)."""
        return Evidence(
            evidence_id="ev_0",
            metric=metric,
            entity=entity,
            period=period,
            value=0.0,
            unit="pendiente",
        )

    def get(self, evidence_id: str) -> Evidence:
        """Devuelve una evidencia por id (stub: nunca encuentra nada)."""
        raise KeyError(evidence_id)

    def __contains__(self, evidence_id: Hashable) -> bool:
        """Indica si el id existe en el libro (stub: siempre `False`)."""
        return False

    def __len__(self) -> int:
        """Número de evidencias registradas (stub: siempre 0)."""
        return 0

    def entries(self) -> tuple[Evidence, ...]:
        """Evidencias en orden de registro (stub: vacío)."""
        return ()
