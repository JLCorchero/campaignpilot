"""Contador persistente del coste del benchmark."""

import json
import math
import os
import tempfile
from pathlib import Path


class BudgetExceededError(Exception):
    """Señala que se alcanzó el límite de gasto aprobado."""


class CostLedger:
    """Acumula coste en USD y persiste el total mediante reemplazo atómico."""

    def __init__(self, path: Path, net_balance_usd: float, stop_ratio: float = 0.8) -> None:
        self.path = Path(path)
        self.net_balance_usd = net_balance_usd
        self.stop_ratio = stop_ratio
        if not math.isfinite(net_balance_usd) or net_balance_usd <= 0:
            raise ValueError("El saldo neto debe ser mayor que cero")
        if not math.isfinite(stop_ratio) or not 0 < stop_ratio <= 1:
            raise ValueError("La proporción de corte debe estar entre cero y uno")
        self.spent_usd = self._load_spent()

    def _load_spent(self) -> float:
        """Carga el acumulado validando que el estado existente sea íntegro."""
        if not self.path.exists():
            return 0.0
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            spent = payload["spent_usd"]
            if isinstance(spent, bool) or not isinstance(spent, (int, float)):
                raise ValueError
            spent = float(spent)
            if not math.isfinite(spent) or spent < 0:
                raise ValueError
            return spent
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            raise ValueError("El fichero persistido del coste está dañado") from None

    def _persist(self) -> None:
        """Escribe en el mismo directorio y sustituye el estado de forma atómica."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary_path = temporary.name
                json.dump({"spent_usd": self.spent_usd}, temporary, sort_keys=True)
            os.replace(temporary_path, self.path)
        finally:
            if temporary_path is not None and os.path.exists(temporary_path):
                os.unlink(temporary_path)

    def record(self, tokens_in: int, tokens_out: int, price_in: float, price_out: float) -> float:
        """Añade los costes de entrada y salida y persiste el nuevo acumulado."""
        values = (tokens_in, tokens_out, price_in, price_out)
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
            raise ValueError("Tokens y precios deben ser valores numéricos")
        if any(not math.isfinite(value) or value < 0 for value in values):
            raise ValueError("Tokens y precios no pueden ser negativos ni no finitos")
        self.spent_usd += (tokens_in * price_in + tokens_out * price_out) / 1_000_000
        self._persist()
        return self.spent_usd

    def check(self) -> None:
        """Detiene la evaluación al alcanzar el porcentaje aprobado del saldo."""
        if self.spent_usd >= self.stop_ratio * self.net_balance_usd:
            raise BudgetExceededError("Se alcanzó el límite de presupuesto de evaluación")
