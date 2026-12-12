"""Contador persistente de costes con topes por proveedor y globales."""

import json
import math
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any


class BudgetExceededError(Exception):
    """Señala que se alcanzó el límite de gasto aprobado."""


class CostLedger:
    """Acumula costes en USD y los persiste mediante reemplazo atómico."""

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
        if not self.caps_usd:
            raise ValueError("Debe configurarse al menos un tope de proveedor")
        if any(not self._positive_finite(cap) for cap in self.caps_usd.values()):
            raise ValueError("Los topes por proveedor deben ser positivos")
        if not self._positive_finite(global_cap_usd):
            raise ValueError("El tope global debe ser positivo")
        if not math.isfinite(stop_ratio) or not 0 < stop_ratio <= 1:
            raise ValueError("La proporción de corte debe estar entre 0 y 1")

        self.spent_by_provider = {provider: 0.0 for provider in self.caps_usd}
        self.spent_usd = 0.0
        self._load()

    @staticmethod
    def _positive_finite(value: float) -> bool:
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value > 0
        )

    @staticmethod
    def _nonnegative_finite(value: Any) -> bool:
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value >= 0
        )

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("La raíz del contador no es un objeto")
            persisted_by_provider = data["spent_by_provider"]
            persisted_total = data["spent_usd"]
            if not isinstance(persisted_by_provider, dict) or not self._nonnegative_finite(
                persisted_total
            ):
                raise ValueError("El estado persistido del contador no es válido")
            if any(
                not isinstance(provider, str) or not self._nonnegative_finite(amount)
                for provider, amount in persisted_by_provider.items()
            ):
                raise ValueError("Los acumulados persistidos por proveedor no son válidos")
            if not math.isclose(
                sum(persisted_by_provider.values()), persisted_total, rel_tol=1e-9, abs_tol=1e-9
            ):
                raise ValueError("El total persistido no coincide con los acumulados por proveedor")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ValueError("No se pudo leer el estado persistido del contador") from exc

        self.spent_by_provider.update(persisted_by_provider)
        self.spent_usd = float(persisted_total)

    def record(
        self,
        provider: str,
        tokens_in: int,
        tokens_out: int,
        price_in: float,
        price_out: float,
    ) -> float:
        """Suma el coste por millón de tokens y guarda el nuevo estado."""
        self._require_provider(provider)
        if (
            not isinstance(tokens_in, int)
            or isinstance(tokens_in, bool)
            or tokens_in < 0
            or not isinstance(tokens_out, int)
            or isinstance(tokens_out, bool)
            or tokens_out < 0
        ):
            raise ValueError("El consumo de tokens debe ser un entero no negativo")
        if not self._nonnegative_finite(price_in) or not self._nonnegative_finite(price_out):
            raise ValueError("Los precios por millón de tokens deben ser no negativos")

        cost = (tokens_in * price_in + tokens_out * price_out) / 1_000_000
        self.spent_by_provider[provider] += cost
        self.spent_usd += cost
        self._write()
        return self.spent_usd

    def check(self, provider: str) -> None:
        """Detiene el proveedor o la ejecución al alcanzar el 80 % del tope."""
        self._require_provider(provider)
        provider_limit = self.stop_ratio * self.caps_usd[provider]
        global_limit = self.stop_ratio * self.global_cap_usd
        if self.spent_by_provider[provider] >= provider_limit:
            raise BudgetExceededError(f"Se alcanzó el corte de gasto de {provider}")
        if self.spent_usd >= global_limit:
            raise BudgetExceededError("Se alcanzó el corte global de gasto")

    def _require_provider(self, provider: str) -> None:
        if provider not in self.caps_usd:
            raise ValueError(f"No hay un tope configurado para el proveedor {provider!r}")

    def _write(self) -> None:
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
                json.dump(
                    {
                        "spent_by_provider": self.spent_by_provider,
                        "spent_usd": self.spent_usd,
                    },
                    temporary,
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                )
            os.replace(temporary_path, self.path)
        finally:
            if temporary_path is not None and os.path.exists(temporary_path):
                os.unlink(temporary_path)
