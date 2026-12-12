"""Stub del contador de costes con topes por proveedor para T5.0a3 (Entrega 1)."""

import json
from collections.abc import Mapping
from pathlib import Path


class BudgetExceededError(Exception):
    """Señala que se alcanzó el límite de gasto aprobado."""


class CostLedger:
    """Stub de acumulación y persistencia de costes por proveedor."""

    def __init__(
        self,
        path: Path,
        caps_usd: Mapping[str, float],
        global_cap_usd: float,
        stop_ratio: float = 0.8,
    ) -> None:
        self.path = Path(path)
        self.caps_usd = dict(caps_usd)
        self.global_cap_usd = global_cap_usd
        self.stop_ratio = stop_ratio
        self.spent_by_provider = {provider: 0.0 for provider in self.caps_usd}
        self.spent_usd = 0.0

    def record(
        self,
        provider: str,
        tokens_in: int,
        tokens_out: int,
        price_in: float,
        price_out: float,
    ) -> float:
        """Escribe un estado vacío para mantener operativa la Entrega 1."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"spent_by_provider": {}, "spent_usd": 0.0}), encoding="utf-8"
        )
        return self.spent_usd

    def check(self, provider: str) -> None:
        """Stub: los límites aún no se aplican."""
