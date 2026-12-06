"""Contratos mínimos de las herramientas de lectura del agente (T3.2)."""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from campaignpilot.agent.catalog import (
    ADDITIVE_METRICS,
    BASE_METRICS,
    parse_entity,
    parse_period,
    unit_for,
)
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


class DecomposeMetricArgs(ToolModel):
    """Argumentos para descomponer CPA o ROAS entre dos periodos."""

    entity: str = Field(min_length=1)
    current: str = Field(min_length=1)
    reference: str = Field(min_length=1)
    metric: Literal["cpa", "roas"]


class DecomposeMetricResult(ToolModel):
    """Descomposición de una métrica con evidencias para cada cifra."""

    entity: str
    current: str
    reference: str
    metric: Literal["cpa", "roas"]
    current_value: EvidenceValue
    reference_value: EvidenceValue
    delta_abs: EvidenceValue
    contributions: list[MetricResult]


class BudgetPacingArgs(ToolModel):
    """Argumentos para revisar el ritmo de gasto de una campaña."""

    campaign_id: str = Field(min_length=1)
    period: str = Field(min_length=1)


class BudgetPacingResult(ToolModel):
    """Presupuesto, gasto medio, cuota y hora de agotamiento con evidencias."""

    campaign_id: str
    period: str
    daily_budget: EvidenceValue
    avg_daily_spend: EvidenceValue
    budget_share: EvidenceValue
    budget_exhausted_hour: EvidenceValue | None


class CheckTrackingArgs(ToolModel):
    """Argumentos para comparar conversiones de plataforma y pedidos de tienda."""

    channel: str = Field(min_length=1)
    current: str = Field(min_length=1)
    reference: str = Field(min_length=1)


class TrackingComparison(ToolModel):
    """Métrica de tracking en ambos periodos y su variación porcentual."""

    metric: Literal["conversions", "shop_orders", "tracking_ratio"]
    current: EvidenceValue
    reference: EvidenceValue
    delta_pct: EvidenceValue | None


class CheckTrackingResult(ToolModel):
    """Comparación de las métricas de tracking entre dos periodos."""

    channel: str
    current: str
    reference: str
    metrics: list[TrackingComparison]


class DetectAnomaliesArgs(ToolModel):
    """Argumentos para ejecutar el detector en una semana ISO."""

    week: str = Field(min_length=1)


class DetectedAnomaly(ToolModel):
    """Campaña marcada y features destacadas, sin exponer cifras del detector."""

    campaign_id: str
    channel: str
    budget_exhausted: bool
    features: list[str]


class DetectAnomaliesResult(ToolModel):
    """Campañas anómalas de una semana, sin registrar z-scores como evidencia."""

    week: str
    campaigns: list[DetectedAnomaly]


def get_metrics(conn: object, ledger: EvidenceLedger, args: GetMetricsArgs) -> GetMetricsResult:
    """Consulta métricas de tablas públicas y registra cada cifra en el libro."""
    entity_ref = _parse_entity(args.entity)
    start, end = _period_bounds(args.period)
    results: list[MetricResult] = []
    for metric in args.metrics:
        _validate_metric(metric)
        value = _query_metric(conn, entity_ref, start, end, metric)
        evidence = _record(ledger, metric, args.entity, args.period, value)
        results.append(MetricResult(metric=metric, value=evidence))
    return GetMetricsResult(entity=args.entity, period=args.period, metrics=results)


def compare_periods(
    conn: object, ledger: EvidenceLedger, args: ComparePeriodsArgs
) -> ComparePeriodsResult:
    """Compara métricas y registra valores base y derivadas con periodos coherentes."""
    entity_ref = _parse_entity(args.entity)
    current_period = _parse_period(args.current)
    reference_period = _parse_period(args.reference)
    if current_period.kind != reference_period.kind:
        raise ToolError("Los periodos comparados deben ser del mismo tipo.")
    comparison_period = f"{args.current}/{args.reference}"
    comparisons: list[PeriodComparison] = []
    for metric in args.metrics:
        _validate_metric(metric)
        current_value = _query_metric(
            conn, entity_ref, current_period.start, current_period.end + timedelta(days=1), metric
        )
        reference_value = _query_metric(
            conn,
            entity_ref,
            reference_period.start,
            reference_period.end + timedelta(days=1),
            metric,
        )
        delta_abs = current_value - reference_value
        current_evidence = _record(ledger, metric, args.entity, args.current, current_value)
        reference_evidence = _record(ledger, metric, args.entity, args.reference, reference_value)
        delta_abs_evidence = _record(
            ledger, f"{metric}.delta_abs", args.entity, comparison_period, delta_abs
        )
        delta_pct_evidence = (
            _record(
                ledger,
                f"{metric}.delta_pct",
                args.entity,
                comparison_period,
                delta_abs / reference_value,
            )
            if reference_value != 0
            else None
        )
        comparisons.append(
            PeriodComparison(
                metric=metric,
                current=current_evidence,
                reference=reference_evidence,
                delta_abs=delta_abs_evidence,
                delta_pct=delta_pct_evidence,
            )
        )
    return ComparePeriodsResult(
        entity=args.entity,
        current=args.current,
        reference=args.reference,
        metrics=comparisons,
    )


def aggregate(conn: object, ledger: EvidenceLedger, args: AggregateArgs) -> AggregateResult:
    """Desglosa una métrica con razones de sumas calculadas en DuckDB."""
    scope = _parse_entity(args.scope_entity)
    if scope.dim is not None:
        raise ToolError("El alcance de aggregate debe ser una entidad plana.")
    start, end = _period_bounds(args.period)
    _validate_metric(args.metric)
    rows = _query_aggregate(conn, scope, start, end, args.dim, args.metric)
    if not rows:
        raise ToolError("No hay datos para el desglose solicitado.")

    if any(row[1] is None for row in rows):
        raise ToolError(f"No se puede calcular {args.metric}: el denominador es cero.")
    total = sum(float(row[1]) for row in rows)
    result_rows: list[AggregateRow] = []
    for dim_value, value, name, share in rows:
        row_entity = (
            str(dim_value)
            if args.dim == "campaign"
            else f"{args.scope_entity}|{args.dim}={dim_value}"
        )
        value_evidence = _record(ledger, args.metric, row_entity, args.period, float(value))
        share_evidence = None
        if args.metric in ADDITIVE_METRICS:
            if share is None or total == 0:
                raise ToolError("No se puede calcular la cuota: el total es cero.")
            share_evidence = _record(
                ledger,
                f"{args.metric}.share",
                row_entity,
                args.period,
                float(share),
            )
        result_rows.append(
            AggregateRow(
                dim_value=str(dim_value),
                entity=row_entity,
                name=name,
                value=value_evidence,
                share=share_evidence,
            )
        )
    return AggregateResult(
        scope_entity=args.scope_entity,
        period=args.period,
        dim=args.dim,
        metric=args.metric,
        rows=result_rows,
    )


def decompose_metric(
    conn: object, ledger: EvidenceLedger, args: DecomposeMetricArgs
) -> DecomposeMetricResult:
    """Stub de T3.3: descomposición LMDI pendiente de implementar en la Entrega 2."""
    evidence = EvidenceValue(value=0.0, evidence_id="ev_stub")
    contributions = [
        MetricResult(metric="contrib_cpc", value=evidence),
        MetricResult(metric="contrib_cvr", value=evidence),
    ]
    if args.metric == "roas":
        contributions.append(MetricResult(metric="contrib_aov", value=evidence))
    return DecomposeMetricResult(
        entity=args.entity,
        current=args.current,
        reference=args.reference,
        metric=args.metric,
        current_value=evidence,
        reference_value=evidence,
        delta_abs=evidence,
        contributions=contributions,
    )


def budget_pacing(
    conn: object, ledger: EvidenceLedger, args: BudgetPacingArgs
) -> BudgetPacingResult:
    """Stub de T3.3: consulta del ritmo de presupuesto pendiente de implementar."""
    evidence = EvidenceValue(value=0.0, evidence_id="ev_stub")
    return BudgetPacingResult(
        campaign_id=args.campaign_id,
        period=args.period,
        daily_budget=evidence,
        avg_daily_spend=evidence,
        budget_share=evidence,
        budget_exhausted_hour=None,
    )


def check_tracking(
    conn: object, ledger: EvidenceLedger, args: CheckTrackingArgs
) -> CheckTrackingResult:
    """Stub de T3.3: comparación de tracking pendiente de implementar."""
    evidence = EvidenceValue(value=0.0, evidence_id="ev_stub")
    comparisons = [
        TrackingComparison(
            metric=metric,
            current=evidence,
            reference=evidence,
            delta_pct=evidence,
        )
        for metric in ("conversions", "shop_orders", "tracking_ratio")
    ]
    return CheckTrackingResult(
        channel=args.channel,
        current=args.current,
        reference=args.reference,
        metrics=comparisons,
    )


def detect_anomalies(
    conn: object, ledger: EvidenceLedger, args: DetectAnomaliesArgs
) -> DetectAnomaliesResult:
    """Stub de T3.3: envoltura del detector pendiente de implementar."""
    return DetectAnomaliesResult(week=args.week, campaigns=[])


_RAW_COLUMNS = ("spend", "impressions", "clicks", "conversions", "conversion_value")
_RATIO_PARTS: dict[str, tuple[str, str]] = {
    "ctr": ("clicks", "impressions"),
    "cpc": ("spend", "clicks"),
    "cvr": ("conversions", "clicks"),
    "cpa": ("spend", "conversions"),
    "roas": ("conversion_value", "spend"),
}
_HOUR_AVAILABLE_FROM = date(2026, 11, 2)
_WEEKDAY_NUMBERS = {"mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6, "sun": 7}


def _parse_entity(entity: str):
    """Valida una entidad y convierte errores del catálogo a errores de herramienta."""
    try:
        return parse_entity(entity)
    except ValueError as error:
        raise ToolError(f"Entidad no válida: {entity}.") from error


def _parse_period(period: str):
    """Valida un periodo individual y rechaza periodos de comparación anidados."""
    try:
        parsed = parse_period(period)
    except ValueError as error:
        raise ToolError(f"Periodo no válido: {period}.") from error
    if parsed.reference is not None:
        raise ToolError("La herramienta requiere un periodo individual, no una comparación.")
    return parsed


def _period_bounds(period: str) -> tuple[date, date]:
    """Devuelve límites semiabiertos de un periodo individual."""
    parsed = _parse_period(period)
    return parsed.start, parsed.end + timedelta(days=1)


def _validate_metric(metric: str) -> None:
    """Valida métricas y limita las herramientas de lectura al catálogo cerrado."""
    try:
        unit_for(metric)
    except ValueError as error:
        raise ToolError(f"Métrica no válida: {metric}.") from error
    if metric not in BASE_METRICS:
        raise ToolError(f"La herramienta de lectura no admite la métrica {metric}.")


def _record(
    ledger: EvidenceLedger, metric: str, entity: str, period: str, value: float
) -> EvidenceValue:
    """Registra un valor y devuelve el vínculo citable de salida."""
    try:
        evidence = ledger.record(metric, entity, period, float(value))
    except ValueError as error:
        raise ToolError(f"No se pudo registrar la evidencia de {metric}: {error}") from error
    return EvidenceValue(value=float(value), evidence_id=evidence.evidence_id)


def _check_hourly(start: date, dim: str | None = None) -> None:
    """Rechaza consultas horarias anteriores a la disponibilidad pública."""
    if dim == "hour" and start < _HOUR_AVAILABLE_FROM:
        raise ToolError("Los datos horarios están disponibles desde 2026-11-02.")


def _metric_value_sql(metric: str, alias: str) -> str:
    """Construye una expresión SQL cerrada a partir del catálogo de métricas."""
    if metric in _RAW_COLUMNS:
        return f"SUM({alias}.{metric})"
    if metric in _RATIO_PARTS:
        numerator, denominator = _RATIO_PARTS[metric]
        return f"SUM({alias}.{numerator}) * 1.0 / NULLIF(SUM({alias}.{denominator}), 0)"
    raise ToolError(f"La métrica {metric} no está disponible en esta tabla.")


def _scope_conditions(
    entity: object,
    alias: str,
    date_expression: str,
    params: list[object],
    *,
    timestamp_expression: str | None = None,
    include_device: bool = True,
) -> list[str]:
    """Devuelve filtros SQL seguros para una entidad plana o con un corte canónico."""
    conditions: list[str] = []
    base = entity.base
    if base != "all":
        if base.startswith("cmp_"):
            conditions.append("c.campaign_id = ?")
        else:
            conditions.append("c.channel = ?")
        params.append(base)

    if entity.dim == "channel":
        conditions.append("c.channel = ?")
        params.append(entity.value)
    elif entity.dim == "campaign":
        conditions.append("c.campaign_id = ?")
        params.append(entity.value)
    elif entity.dim == "device":
        if not include_device:
            raise ToolError("Esta fuente no permite filtrar por dispositivo.")
        conditions.append(f"{alias}.device = ?")
        params.append(entity.value)
    elif entity.dim == "weekday":
        conditions.append(f"EXTRACT(isodow FROM {date_expression}) = ?")
        params.append(_WEEKDAY_NUMBERS[str(entity.value)])
    elif entity.dim == "hour":
        if timestamp_expression is None:
            raise ToolError("El corte por hora requiere datos horarios.")
        conditions.append(f"EXTRACT(hour FROM {timestamp_expression}) = ?")
        params.append(int(str(entity.value)))
    return conditions


def _query_metric(
    conn: object,
    entity: object,
    start: date,
    end: date,
    metric: str,
) -> float:
    """Consulta una métrica mediante SQL; los ratios son razón de sumas."""
    if metric == "budget_exhausted_hour":
        return _query_budget_exhausted_hour(conn, entity, start, end)
    use_shop = metric in {"revenue", "shop_orders"}
    hourly = entity.dim == "hour"
    if hourly:
        _check_hourly(start, "hour")

    params: list[object] = [start, end]
    if use_shop:
        if entity.base.startswith("cmp_"):
            raise ToolError(f"{metric} requiere una entidad de canal o all.")
        if entity.dim in {"device", "campaign", "hour"}:
            raise ToolError(f"{metric} no está disponible para ese corte.")
        conditions = ["s.date >= ?", "s.date < ?"]
        if entity.base != "all":
            conditions.append("s.channel = ?")
            params.append(entity.base)
        if entity.dim == "channel":
            conditions.append("s.channel = ?")
            params.append(entity.value)
        elif entity.dim == "weekday":
            conditions.append("EXTRACT(isodow FROM s.date) = ?")
            params.append(_WEEKDAY_NUMBERS[str(entity.value)])
        expression = f"SUM(s.{'revenue' if metric == 'revenue' else 'orders'})"
        sql = f"SELECT {expression} FROM shop_orders_daily AS s WHERE {' AND '.join(conditions)}"
    else:
        source_alias = "h" if hourly else "d"
        source_table = "ad_metrics_hourly" if hourly else "ad_metrics_daily"
        date_expression = f"CAST({source_alias}.ts AS DATE)" if hourly else f"{source_alias}.date"
        timestamp_expression = f"{source_alias}.ts" if hourly else None
        conditions = [f"{date_expression} >= ?", f"{date_expression} < ?"]
        conditions.extend(
            _scope_conditions(
                entity,
                source_alias,
                date_expression,
                params,
                timestamp_expression=timestamp_expression,
            )
        )
        expression = _metric_value_sql(metric, source_alias)
        sql = (
            f"SELECT {expression} FROM {source_table} AS {source_alias} "
            f"JOIN campaigns AS c USING (campaign_id) WHERE {' AND '.join(conditions)}"
        )

    result = conn.execute(sql, params).fetchone()[0]
    if result is None:
        raise ToolError(f"No se puede calcular {metric}: faltan datos o el denominador es cero.")
    return float(result)


def _query_budget_exhausted_hour(conn: object, entity: object, start: date, end: date) -> float:
    """Calcula la mediana de la primera hora sin gasto de cada día, según el catálogo."""
    _check_hourly(start, "hour")
    if not entity.base.startswith("cmp_") or entity.dim is not None:
        raise ToolError("budget_exhausted_hour requiere una entidad de campaña plana.")
    sql = """
        WITH hourly AS (
            SELECT CAST(ts AS DATE) AS day, EXTRACT(hour FROM ts) AS hour,
                   SUM(spend) AS spend
            FROM ad_metrics_hourly
            WHERE campaign_id = ? AND CAST(ts AS DATE) >= ? AND CAST(ts AS DATE) < ?
            GROUP BY CAST(ts AS DATE), EXTRACT(hour FROM ts)
        ), daily AS (
            SELECT day, MAX(CASE WHEN spend > 0 THEN hour END) AS last_positive_hour
            FROM hourly
            GROUP BY day
        ), exhausted AS (
            SELECT CASE WHEN last_positive_hour IS NULL THEN 0
                        ELSE last_positive_hour + 1 END AS hour
            FROM daily
            WHERE last_positive_hour IS NULL OR last_positive_hour < 23
        )
        SELECT MEDIAN(hour) FROM exhausted
    """
    result = conn.execute(sql, [entity.base, start, end]).fetchone()[0]
    if result is None:
        raise ToolError("No se detectó una hora de agotamiento en el periodo.")
    return float(result)


def _dimension_sql(dim: str, alias: str, timestamp_expression: str | None) -> str:
    """Devuelve la expresión SQL fija para cada dimensión admitida."""
    if dim == "weekday":
        return (
            f"CASE EXTRACT(isodow FROM {alias}.date) "
            "WHEN 1 THEN 'mon' WHEN 2 THEN 'tue' WHEN 3 THEN 'wed' "
            "WHEN 4 THEN 'thu' WHEN 5 THEN 'fri' WHEN 6 THEN 'sat' ELSE 'sun' END"
        )
    if dim == "hour" and timestamp_expression is not None:
        return f"LPAD(CAST(EXTRACT(hour FROM {timestamp_expression}) AS VARCHAR), 2, '0')"
    if dim == "device":
        return f"{alias}.device"
    if dim == "channel":
        return "c.channel"
    if dim == "campaign":
        return "c.campaign_id"
    raise ToolError(f"La dimensión {dim} no está disponible en esta fuente.")


def _query_aggregate(
    conn: object,
    scope: object,
    start: date,
    end: date,
    dim: str,
    metric: str,
) -> list[tuple[object, object, object, object]]:
    """Agrupa una métrica con cálculo SQL y devuelve valor, nombre y cuota opcional."""
    use_shop = metric in {"revenue", "shop_orders"}
    hourly = dim == "hour"
    if hourly:
        _check_hourly(start, dim)
    params: list[object] = [start, end]

    if use_shop:
        if scope.base.startswith("cmp_"):
            raise ToolError(f"{metric} requiere un alcance de canal o all.")
        if dim not in {"weekday", "channel"}:
            raise ToolError(f"{metric} no puede desglosarse por {dim}.")
        date_expression = "s.date"
        dimension = (
            "CASE EXTRACT(isodow FROM s.date) "
            "WHEN 1 THEN 'mon' WHEN 2 THEN 'tue' WHEN 3 THEN 'wed' "
            "WHEN 4 THEN 'thu' WHEN 5 THEN 'fri' WHEN 6 THEN 'sat' ELSE 'sun' END"
            if dim == "weekday"
            else "s.channel"
        )
        conditions = ["s.date >= ?", "s.date < ?"]
        if scope.base != "all":
            conditions.append("s.channel = ?")
            params.append(scope.base)
        table, alias = "shop_orders_daily", "s"
        expression = f"SUM(s.{'revenue' if metric == 'revenue' else 'orders'})"
        name_expression = "NULL"
    else:
        table, alias = ("ad_metrics_hourly", "h") if hourly else ("ad_metrics_daily", "d")
        timestamp_expression = f"{alias}.ts" if hourly else None
        date_expression = f"CAST({timestamp_expression} AS DATE)" if hourly else f"{alias}.date"
        conditions = [f"{date_expression} >= ?", f"{date_expression} < ?"]
        conditions.extend(
            _scope_conditions(
                scope,
                alias,
                date_expression,
                params,
                timestamp_expression=timestamp_expression,
            )
        )
        dimension = _dimension_sql(dim, alias, timestamp_expression)
        expression = _metric_value_sql(metric, alias)
        name_expression = "c.name" if dim == "campaign" else "NULL"

    from_sql = f"{table} AS {alias}"
    if not use_shop:
        from_sql += " JOIN campaigns AS c USING (campaign_id)"
    grouped_value = "value"
    share_expression = (
        f", {grouped_value} * 1.0 / NULLIF(SUM({grouped_value}) OVER (), 0) AS share"
        if metric in ADDITIVE_METRICS
        else ", NULL AS share"
    )
    sql = f"""
        WITH grouped AS (
            SELECT {dimension} AS dim_value, {name_expression} AS name,
                   {expression} AS value
            FROM {from_sql}
            WHERE {" AND ".join(conditions)}
            GROUP BY {dimension}, {name_expression}
        )
        SELECT dim_value, value, name{share_expression}
        FROM grouped
        ORDER BY dim_value, name
    """
    return list(conn.execute(sql, params).fetchall())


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
