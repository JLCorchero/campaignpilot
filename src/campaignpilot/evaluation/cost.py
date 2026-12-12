"""Stub del contador persistente de coste para la Entrega 1 de T5.0a2."""

from pathlib import Path


class BudgetExceeded(Exception):  # noqa: N818
    """Señala que se alcanzó el límite de gasto aprobado."""


class CostLedger:
    """Firma inicial del contador persistente de coste."""

    def __init__(self, path: Path, net_balance_usd: float, stop_ratio: float = 0.8) -> None:
        self.path = Path(path)
        self.net_balance_usd = net_balance_usd
        self.stop_ratio = stop_ratio
        self.spent_usd = 0.0

    def record(self, tokens_in: int, tokens_out: int, price_in: float, price_out: float) -> float:
        """Firma inicial; el registro se implementará en la Entrega 2."""
        return self.spent_usd

    def check(self) -> None:
        """Firma inicial; el corte se implementará en la Entrega 2."""
