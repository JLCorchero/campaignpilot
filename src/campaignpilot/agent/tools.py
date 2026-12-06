"""Contratos mínimos de las herramientas de lectura del agente (T3.2)."""

from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from campaignpilot.agent.evidence import EvidenceLedger


class ToolError(Exception):
    """Error tipado de una consulta de herramienta no válida o no disponible."""


class ToolModel(BaseModel):
    """Configuración común de los contratos inmutables de herramientas."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class GetMetricsArgs(ToolModel):
    """Argumentos para consultar métricas de una entidad y periodo."""

    entity: str = Field(min_length=1)
    period: str = Field(min_length=1)
    metrics: list[str] = Field(min_length=1)


class ComparePeriodsArgs(ToolModel):
    """Argumentos para comparar métricas entre dos periodos."""

    entity: str = Field(min_length=1)
    current: str = Field(min_length=1)
    reference: str = Field(min_length=1)
    metrics: list[str] = Field(min_length=1)


class AggregateArgs(ToolModel):
    """Argumentos para desglosar una métrica por una dimensión."""

    scope_entity: str = Field(min_length=1)
    period: str = Field(min_length=1)
    dim: Literal["weekday", "hour", "device", "channel", "campaign"]
    metric: str = Field(min_length=1)


class EvidenceValue(ToolModel):
    """Valor numérico de salida junto al id que lo respalda."""

    value: float
    evidence_id: str = Field(min_length=1)


class MetricResult(ToolModel):
    """Resultado de una métrica con su evidencia."""

    metric: str = Field(min_length=1)
    value: EvidenceValue


class GetMetricsResult(ToolModel):
    """Resultado de `get_metrics`."""

    entity: str
    period: str
    metrics: list[MetricResult]


class PeriodComparison(ToolModel):
    """Valores comparables de una métrica y sus derivadas."""

    metric: str
    current: EvidenceValue
    reference: EvidenceValue
    delta_abs: EvidenceValue
    delta_pct: EvidenceValue | None


class ComparePeriodsResult(ToolModel):
    """Resultado de `compare_periods`."""

    entity: str
    current: str
    reference: str
    metrics: list[PeriodComparison]


class AggregateRow(ToolModel):
    """Fila de un desglose, incluyendo nombre opcional y cuota."""

    dim_value: str
    entity: str
    name: str | None
    value: EvidenceValue
    share: EvidenceValue | None


class AggregateResult(ToolModel):
    """Resultado de `aggregate`."""

    scope_entity: str
    period: str
    dim: str
    metric: str
    rows: list[AggregateRow]


def get_metrics(conn: object, ledger: EvidenceLedger, args: GetMetricsArgs) -> GetMetricsResult:
    """Devuelve un resultado vacío como stub de la etapa ROJO."""
    del conn, ledger
    return GetMetricsResult(entity=args.entity, period=args.period, metrics=[])


def compare_periods(
    conn: object, ledger: EvidenceLedger, args: ComparePeriodsArgs
) -> ComparePeriodsResult:
    """Devuelve un resultado vacío como stub de la etapa ROJO."""
    del conn, ledger
    return ComparePeriodsResult(
        entity=args.entity,
        current=args.current,
        reference=args.reference,
        metrics=[],
    )


def aggregate(conn: object, ledger: EvidenceLedger, args: AggregateArgs) -> AggregateResult:
    """Devuelve un resultado vacío como stub de la etapa ROJO."""
    del conn, ledger
    return AggregateResult(
        scope_entity=args.scope_entity,
        period=args.period,
        dim=args.dim,
        metric=args.metric,
        rows=[],
    )


class ToolSpec(ToolModel):
    """Descripción interna de una herramienta sin formato de proveedor."""

    name: str
    args_model: type[BaseModel]
    result_model: type[BaseModel]
    fn: Callable[..., BaseModel]
    description_es: str


TOOL_REGISTRY: dict[str, ToolSpec] = {
    "get_metrics": ToolSpec(
        name="get_metrics",
        args_model=GetMetricsArgs,
        result_model=GetMetricsResult,
        fn=get_metrics,
        description_es="Consulta métricas de una entidad durante un periodo.",
    ),
    "compare_periods": ToolSpec(
        name="compare_periods",
        args_model=ComparePeriodsArgs,
        result_model=ComparePeriodsResult,
        fn=compare_periods,
        description_es="Compara métricas entre dos periodos.",
    ),
    "aggregate": ToolSpec(
        name="aggregate",
        args_model=AggregateArgs,
        result_model=AggregateResult,
        fn=aggregate,
        description_es="Desglosa una métrica por una dimensión.",
    ),
}
