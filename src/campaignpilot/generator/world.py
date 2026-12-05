"""Mundo base sintético de CampaignPilot (STUB de T1.1, entrega ROJO).

Este módulo solo define la interfaz: las constantes, `World` y `generate_base_world`.
`generate_base_world` devuelve tablas con las columnas correctas pero vacías, así que los
tests fallan por aserción y no por importación.
"""

from dataclasses import dataclass
from datetime import date

import pandas as pd

START_DATE = date(2026, 6, 1)
"""Primer día del periodo (lunes)."""

END_DATE = date(2026, 11, 29)
"""Último día del periodo (domingo). El periodo son 26 semanas."""

HOURLY_START = date(2026, 11, 2)
"""Primer día del que se publican datos horarios (últimas 4 semanas)."""

ANALYZED_WEEK = "2026-W48"
"""Semana ISO analizada: del 2026-11-23 al 2026-11-29."""


@dataclass(frozen=True)
class World:
    """Mundo sintético completo: semilla y tablas de campañas, métricas y tienda."""

    seed: int
    campaigns: pd.DataFrame
    ad_metrics_hourly: pd.DataFrame
    ad_metrics_daily: pd.DataFrame
    shop_orders_daily: pd.DataFrame


def _empty_frame(columns: dict[str, str]) -> pd.DataFrame:
    """Crea un DataFrame sin filas con las columnas y tipos indicados."""
    return pd.DataFrame({name: pd.Series(dtype=dtype) for name, dtype in columns.items()})


def generate_base_world(seed: int) -> World:
    """Genera el mundo base a partir de la semilla (STUB: devuelve tablas vacías)."""
    campaigns = _empty_frame(
        {
            "campaign_id": "object",
            "name": "object",
            "channel": "object",
            "objective": "object",
            "daily_budget": "float64",
            "start_date": "object",
            "end_date": "object",
        }
    )
    metric_columns = {
        "spend": "float64",
        "impressions": "int64",
        "clicks": "int64",
        "conversions": "int64",
        "conversion_value": "float64",
        "true_conversions": "int64",
        "true_conversion_value": "float64",
    }
    ad_metrics_hourly = _empty_frame(
        {
            "ts": "datetime64[ns]",
            "campaign_id": "object",
            "device": "object",
            **metric_columns,
        }
    )
    ad_metrics_daily = _empty_frame(
        {
            "date": "object",
            "campaign_id": "object",
            "device": "object",
            **metric_columns,
        }
    )
    shop_orders_daily = _empty_frame(
        {
            "date": "object",
            "channel": "object",
            "orders": "int64",
            "revenue": "float64",
            "shop_multiplier": "float64",
        }
    )
    return World(
        seed=seed,
        campaigns=campaigns,
        ad_metrics_hourly=ad_metrics_hourly,
        ad_metrics_daily=ad_metrics_daily,
        shop_orders_daily=shop_orders_daily,
    )
