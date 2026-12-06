"""Libro de evidencias: registra cifras con id secuencial y las hace citables por `ev_N`.

Es determinista: el id se asigna por orden de registro y registrar dos veces la misma tupla
`(metric, entity, period, value, unit)` devuelve la evidencia existente.
"""

import math

from campaignpilot.agent.catalog import parse_entity, parse_period, unit_for
from campaignpilot.contracts import Evidence


class EvidenceLedger:
    """Libro de evidencias en memoria."""

    def __init__(self) -> None:
        """Crea un libro vacío."""
        self._entries: list[Evidence] = []
        self._by_id: dict[str, Evidence] = {}
        self._by_key: dict[tuple[str, str, str, float, str], Evidence] = {}

    def record(self, metric: str, entity: str, period: str, value: float) -> Evidence:
        """Registra una cifra y devuelve su evidencia.

        La unidad sale del catálogo. Es idempotente por tupla. Lanza `ValueError` si el valor no
        es finito o si la métrica, la entidad o el periodo no son válidos.
        """
        if not math.isfinite(value):
            raise ValueError(f"El valor de {metric} no es finito: {value}")
        unit = unit_for(metric)
        parse_entity(entity)
        parse_period(period)
        key = (metric, entity, period, float(value), unit)
        existing = self._by_key.get(key)
        if existing is not None:
            return existing
        evidence = Evidence(
            evidence_id=f"ev_{len(self._entries) + 1}",
            metric=metric,
            entity=entity,
            period=period,
            value=float(value),
            unit=unit,
        )
        self._entries.append(evidence)
        self._by_id[evidence.evidence_id] = evidence
        self._by_key[key] = evidence
        return evidence

    def get(self, evidence_id: str) -> Evidence:
        """Devuelve una evidencia por id. Lanza `KeyError` si el id no existe."""
        return self._by_id[evidence_id]

    def __contains__(self, evidence_id: object) -> bool:
        """Indica si el id existe en el libro."""
        return isinstance(evidence_id, str) and evidence_id in self._by_id

    def __len__(self) -> int:
        """Número de evidencias registradas."""
        return len(self._entries)

    def entries(self) -> tuple[Evidence, ...]:
        """Evidencias en orden de registro."""
        return tuple(self._entries)
