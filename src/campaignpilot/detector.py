"""Detector baseline por z-score robusto con regla horaria (ADR-004).

STUB de T2.2 (fase de rojo): las firmas son las definitivas, pero la lógica
todavía no está implementada. Solo lee tablas públicas de DuckDB.
"""

from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

FEATURES: tuple[str, ...] = ("cpc", "cvr", "ctr", "spend", "conversions", "tracking_ratio")
"""Las seis features semanales por campaña (ADR-004 §1)."""


@dataclass(frozen=True)
class DetectorConfig:
    """Parámetros del detector, cargados de `eval/config/detector.yaml`."""

    history_weeks: int
    mad_floor: float
    tau: float
    hourly_history_weeks: int
    cap_hour_margin: int
    tau_grid: tuple[float, ...]
    healthy_fp_max: float


@dataclass(frozen=True)
class Detection:
    """Campaña marcada por el detector en la semana analizada."""

    campaign_id: str
    channel: str
    zscores: dict[str, float]
    budget_exhausted: bool
    score: float


def load_detector_config(path: Path | None = None) -> DetectorConfig:
    """Carga la configuración del detector. Por defecto, `eval/config/detector.yaml`."""
    return DetectorConfig(
        history_weeks=0,
        mad_floor=0.0,
        tau=0.0,
        hourly_history_weeks=0,
        cap_hour_margin=0,
        tau_grid=(),
        healthy_fp_max=0.0,
    )


def weekly_features(
    conn: duckdb.DuckDBPyConnection, week: str = "2026-W48", history_weeks: int = 8
) -> pd.DataFrame:
    """Features semanales por campaña como razón de sumas. Una fila por campaña y semana."""
    return pd.DataFrame(columns=["campaign_id", "iso_week", *FEATURES])


def robust_z(history: np.ndarray, value: float, mad_floor: float) -> float:
    """z robusto del valor frente a la historia (mediana y MAD con suelo)."""
    return 0.0


def detect(
    conn: duckdb.DuckDBPyConnection, config: DetectorConfig, week: str = "2026-W48"
) -> list[Detection]:
    """Campañas marcadas en la semana analizada, ordenadas por (score desc, campaign_id asc)."""
    return []
