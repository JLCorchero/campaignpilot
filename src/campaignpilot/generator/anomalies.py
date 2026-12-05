"""Catálogo e inyección de anomalías del generador (T1.2).

STUB de la ETAPA 1 (ROJO): las firmas son las definitivas, pero el comportamiento es fijo.
La implementación real llega en la ETAPA 2.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from campaignpilot.contracts import Channel, RootCause
from campaignpilot.generator.world import World

COMPATIBLE_CHANNELS: dict[RootCause, frozenset[Channel]] = {
    RootCause.cpc_increase: frozenset({Channel.google_search, Channel.meta, Channel.tiktok}),
    RootCause.cvr_drop: frozenset(Channel),
    RootCause.tracking_loss: frozenset(Channel),
    RootCause.budget_cap: frozenset({Channel.google_search, Channel.meta, Channel.tiktok}),
    RootCause.creative_fatigue: frozenset(Channel),
}
"""Canales en los que puede aparecer cada causa. `email` no tiene subasta."""


@dataclass(frozen=True)
class AnomalySpec:
    """Anomalía concreta: causa, campaña, intensidad y ventana de días."""

    root_cause: RootCause
    campaign_id: str
    magnitude: float
    start_day: date
    duration_days: int
    cap_hour: int | None = None
    """Hora de agotamiento del presupuesto. Solo se usa en `budget_cap`."""


def load_ranges(path: Path | None = None) -> dict[str, Any]:
    """STUB: devolverá el YAML de rangos. De momento devuelve un diccionario vacío."""
    return {}


def sample_anomaly(
    root_cause: RootCause,
    rng: np.random.Generator,
    world: World,
    *,
    campaign_id: str | None = None,
) -> AnomalySpec:
    """STUB: devuelve siempre el mismo spec sobre `cmp_06`, sin usar `rng`."""
    return AnomalySpec(
        root_cause=root_cause,
        campaign_id="cmp_06",
        magnitude=0.5,
        start_day=date(2026, 11, 23),
        duration_days=7,
    )


def inject(world: World, specs: list[AnomalySpec]) -> World:
    """STUB: devuelve el mundo sin cambios y no valida los specs."""
    return world
