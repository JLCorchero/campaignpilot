"""Oráculo de verdad independiente sobre DuckDB para la evaluación (T5.5a1)."""

import math
import statistics
from datetime import date
from typing import Literal, Self

import duckdb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from campaignpilot.agent.catalog import (
    EntityRef,
    PeriodRef,
    parse_entity,
    parse_period,
    unit_for,
)
from campaignpilot.contracts import Channel

_HOURLY_START = date(2026, 11, 2)
_CHANNELS = frozenset(channel.value for channel in Channel)
_WEEKDAY_TO_ISODOW: dict[str, int] = {
    "mon": 1,
    "tue": 2,
    "wed": 3,
    "thu": 4,
    "fri": 5,
    "sat": 6,
    "sun": 7,
}
_AD_SUM_METRICS = frozenset({"spend", "impressions", "clicks", "conversions", "conversion_value"})
_AD_RATIO_METRICS = frozenset({"ctr", "cpc", "cvr", "cpa", "roas", "aov"})
_SHOP_METRICS = frozenset({"revenue", "shop_orders"})
_BUDGET_AUX_METRICS = frozenset({"daily_budget", "avg_daily_spend", "budget_share"})
_ALLOWED_CONTRIBS: dict[tuple[str, str], tuple[tuple[str, float], ...]] = {
    ("cpa", "contrib_cpc"): (("cpc", 1.0), ("cvr", -1.0)),
    ("cpa", "contrib_cvr"): (("cpc", 1.0), ("cvr", -1.0)),
    ("roas", "contrib_cpc"): (("cpc", -1.0), ("cvr", 1.0), ("aov", 1.0)),
    ("roas", "contrib_cvr"): (("cpc", -1.0), ("cvr", 1.0), ("aov", 1.0)),
    ("roas", "contrib_aov"): (("cpc", -1.0), ("cvr", 1.0), ("aov", 1.0)),
}
_COMPARISON_DERIVATIONS = frozenset(
    {"delta_abs", "delta_pct", "contrib_cpc", "contrib_cvr", "contrib_aov"}
)


class OracleValue(BaseModel):
    """Resultado tipado de una consulta al oráculo independiente."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["ok", "no_catalogo", "no_disponible", "ambiguo"]
    value: float | None = None
    detalle: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check_value_consistency(self) -> Self:
        """Exige valor finito solo cuando el estado es `ok`."""
        if self.status == "ok":
            if self.value is None or not math.isfinite(self.value):
                raise ValueError("Con estado `ok`, `value` debe ser un número finito")
        elif self.value is not None:
            raise ValueError("Solo el estado `ok` admite un valor numérico")
        return self


def _ok(value: float, detalle: str = "Calculado por el oráculo") -> OracleValue:
    return OracleValue(status="ok", value=float(value), detalle=detalle)


def _no_catalogo(detalle: str) -> OracleValue:
    return OracleValue(status="no_catalogo", value=None, detalle=detalle)


def _no_disponible(detalle: str) -> OracleValue:
    return OracleValue(status="no_disponible", value=None, detalle=detalle)


def _ambiguo(detalle: str) -> OracleValue:
    return OracleValue(status="ambiguo", value=None, detalle=detalle)


def within_tolerance(value: float, truth_value: float) -> bool:
    """Comprueba si `value` está dentro de la tolerancia respecto a `truth_value`."""
    if not (math.isfinite(value) and math.isfinite(truth_value)):
        return False
    return abs(value - truth_value) <= max(1e-6, 1e-3 * abs(truth_value))


def _is_campaign_base(base: str) -> bool:
    return base != "all" and base not in _CHANNELS


def _is_flat_campaign(entity: EntityRef) -> bool:
    return entity.dim is None and _is_campaign_base(entity.base)


def _query_ad_sums(
    conn: duckdb.DuckDBPyConnection,
    entity: EntityRef,
    start: date,
    end: date,
    *,
    force_hourly: bool = False,
) -> dict[str, float] | None:
    """Agrega las columnas aditivas de anuncios para una entidad y rango de fechas."""
    use_hourly = force_hourly or entity.dim == "hour"
    if use_hourly and start < _HOURLY_START:
        return None

    table = "ad_metrics_hourly" if use_hourly else "ad_metrics_daily"
    date_expr = "CAST(m.ts AS DATE)" if use_hourly else "m.date"
    where_clauses = [f"{date_expr} BETWEEN ? AND ?"]
    params: list[object] = [start, end]
    needs_campaigns_join = False

    if entity.base in _CHANNELS:
        needs_campaigns_join = True
        where_clauses.append("c.channel = ?")
        params.append(entity.base)
    elif entity.base != "all":
        where_clauses.append("m.campaign_id = ?")
        params.append(entity.base)

    if entity.dim == "weekday" and entity.value is not None:
        where_clauses.append(f"ISODOW({date_expr}) = ?")
        params.append(_WEEKDAY_TO_ISODOW[entity.value])
    elif entity.dim == "hour" and entity.value is not None:
        where_clauses.append("EXTRACT(HOUR FROM m.ts) = ?")
        params.append(int(entity.value))
    elif entity.dim == "device" and entity.value is not None:
        where_clauses.append("m.device = ?")
        params.append(entity.value)
    elif entity.dim == "channel" and entity.value is not None:
        needs_campaigns_join = True
        where_clauses.append("c.channel = ?")
        params.append(entity.value)
    elif entity.dim == "campaign" and entity.value is not None:
        where_clauses.append("m.campaign_id = ?")
        params.append(entity.value)

    join_sql = "JOIN campaigns c ON c.campaign_id = m.campaign_id" if needs_campaigns_join else ""
    where_sql = " AND ".join(where_clauses)
    sql = (
        "SELECT COUNT(*), "
        "SUM(m.spend), SUM(m.impressions), SUM(m.clicks), "
        "SUM(m.conversions), SUM(m.conversion_value) "
        f"FROM {table} m {join_sql} WHERE {where_sql}"
    )
    row = conn.execute(sql, params).fetchone()
    if row is None or int(row[0]) == 0:
        return None
    return {
        "spend": float(row[1]),
        "impressions": float(row[2]),
        "clicks": float(row[3]),
        "conversions": float(row[4]),
        "conversion_value": float(row[5]),
    }


def _compute_ad_metric(
    conn: duckdb.DuckDBPyConnection,
    metric: str,
    entity: EntityRef,
    start: date,
    end: date,
    *,
    force_hourly: bool = False,
) -> OracleValue:
    sums = _query_ad_sums(conn, entity, start, end, force_hourly=force_hourly)
    if sums is None:
        return _no_disponible(f"Sin datos de anuncios para {metric}")
    if metric in _AD_SUM_METRICS:
        return _ok(sums[metric])

    if metric == "ctr":
        num, den = sums["clicks"], sums["impressions"]
    elif metric == "cpc":
        num, den = sums["spend"], sums["clicks"]
    elif metric == "cvr":
        num, den = sums["conversions"], sums["clicks"]
    elif metric == "cpa":
        num, den = sums["spend"], sums["conversions"]
    elif metric == "roas":
        num, den = sums["conversion_value"], sums["spend"]
    elif metric == "aov":
        num, den = sums["conversion_value"], sums["conversions"]
    else:
        return _no_catalogo(f"Métrica desconocida: {metric}")

    if den == 0.0:
        return _no_disponible(f"Denominador cero al calcular {metric}")
    return _ok(num / den)


def _query_shop_sums(
    conn: duckdb.DuckDBPyConnection,
    entity: EntityRef,
    start: date,
    end: date,
) -> dict[str, float] | None:
    if _is_campaign_base(entity.base) or entity.dim in {"device", "hour", "campaign"}:
        return None

    where_clauses = ["date BETWEEN ? AND ?"]
    params: list[object] = [start, end]
    if entity.base in _CHANNELS:
        where_clauses.append("channel = ?")
        params.append(entity.base)
    if entity.dim == "weekday" and entity.value is not None:
        where_clauses.append("ISODOW(date) = ?")
        params.append(_WEEKDAY_TO_ISODOW[entity.value])
    elif entity.dim == "channel" and entity.value is not None:
        where_clauses.append("channel = ?")
        params.append(entity.value)

    where_sql = " AND ".join(where_clauses)
    sql = f"SELECT COUNT(*), SUM(orders), SUM(revenue) FROM shop_orders_daily WHERE {where_sql}"
    row = conn.execute(sql, params).fetchone()
    if row is None or int(row[0]) == 0:
        return None
    return {
        "shop_orders": float(row[1]),
        "revenue": float(row[2]),
    }


def _compute_shop_metric(
    conn: duckdb.DuckDBPyConnection,
    metric: str,
    entity: EntityRef,
    start: date,
    end: date,
) -> OracleValue:
    sums = _query_shop_sums(conn, entity, start, end)
    if sums is None:
        return _no_disponible(f"Sin datos de tienda para {metric}")
    return _ok(sums[metric])


def _compute_tracking_ratio(
    conn: duckdb.DuckDBPyConnection,
    entity: EntityRef,
    start: date,
    end: date,
) -> OracleValue:
    shop_sums = _query_shop_sums(conn, entity, start, end)
    if shop_sums is None or shop_sums["shop_orders"] == 0.0:
        return _no_disponible("Pedidos de tienda nulos o inexistentes para tracking_ratio")
    ad_sums = _query_ad_sums(conn, entity, start, end)
    if ad_sums is None:
        return _no_disponible("Sin datos de anuncios para tracking_ratio")
    return _ok(ad_sums["conversions"] / shop_sums["shop_orders"])


def _compute_budget_aux(
    conn: duckdb.DuckDBPyConnection,
    metric: str,
    entity: EntityRef,
    start: date,
    end: date,
) -> OracleValue:
    if not _is_flat_campaign(entity):
        return _no_disponible(f"{metric} solo está disponible para campaña plana")

    row = conn.execute(
        "SELECT daily_budget FROM campaigns WHERE campaign_id = ?",
        [entity.base],
    ).fetchone()
    daily_budget = float(row[0]) if row is not None and row[0] is not None else None

    if metric == "daily_budget":
        if daily_budget is None or daily_budget <= 0.0:
            return _no_disponible("Presupuesto diario nulo o no positivo")
        return _ok(daily_budget)

    ad_sums = _query_ad_sums(conn, entity, start, end)
    if ad_sums is None:
        return _no_disponible(f"Sin datos de gasto para {metric}")
    n_days = (end - start).days + 1
    avg_daily_spend = ad_sums["spend"] / n_days
    if metric == "avg_daily_spend":
        return _ok(avg_daily_spend)

    if daily_budget is None or daily_budget <= 0.0:
        return _no_disponible("Presupuesto diario nulo o no positivo para budget_share")
    return _ok(avg_daily_spend / daily_budget)


def _compute_budget_exhausted_hour(
    conn: duckdb.DuckDBPyConnection,
    entity: EntityRef,
    start: date,
    end: date,
) -> OracleValue:
    if not _is_flat_campaign(entity):
        return _no_disponible("budget_exhausted_hour solo está disponible para campaña plana")
    if start < _HOURLY_START:
        return _no_disponible("budget_exhausted_hour requiere datos desde 2026-11-02")

    sql = """
        WITH hourly AS (
            SELECT
                CAST(ts AS DATE) AS day,
                EXTRACT(HOUR FROM ts)::INTEGER AS hr,
                SUM(spend) AS hr_spend
            FROM ad_metrics_hourly
            WHERE campaign_id = ?
              AND CAST(ts AS DATE) BETWEEN ? AND ?
            GROUP BY 1, 2
        ),
        daily_last AS (
            SELECT
                day,
                MAX(CASE WHEN hr_spend > 0 THEN hr ELSE NULL END) AS last_hr
            FROM hourly
            GROUP BY day
        )
        SELECT
            CASE
                WHEN last_hr IS NULL THEN 0
                ELSE last_hr + 1
            END AS exhausted_hour
        FROM daily_last
        WHERE last_hr IS NULL OR last_hr < 23
        ORDER BY day
    """
    rows = conn.execute(sql, [entity.base, start, end]).fetchall()
    if not rows:
        return _no_disponible("Sin días válidos para calcular budget_exhausted_hour")
    hours = [float(row[0]) for row in rows]
    return _ok(float(statistics.median(hours)))


def _compute_single_metric(
    conn: duckdb.DuckDBPyConnection,
    base_metric: str,
    entity: EntityRef,
    start: date,
    end: date,
    *,
    force_hourly: bool = False,
) -> OracleValue:
    if base_metric in _AD_SUM_METRICS or base_metric in _AD_RATIO_METRICS:
        return _compute_ad_metric(conn, base_metric, entity, start, end, force_hourly=force_hourly)
    if base_metric in _SHOP_METRICS:
        return _compute_shop_metric(conn, base_metric, entity, start, end)
    if base_metric == "tracking_ratio":
        return _compute_tracking_ratio(conn, entity, start, end)
    if base_metric in _BUDGET_AUX_METRICS:
        return _compute_budget_aux(conn, base_metric, entity, start, end)
    if base_metric == "budget_exhausted_hour":
        return _compute_budget_exhausted_hour(conn, entity, start, end)
    return _no_catalogo(f"Métrica desconocida: {base_metric}")


def _compute_contrib(
    conn: duckdb.DuckDBPyConnection,
    base_metric: str,
    derivation: str,
    entity: EntityRef,
    period: PeriodRef,
) -> OracleValue:
    assert period.reference is not None
    factors = _ALLOWED_CONTRIBS[(base_metric, derivation)]
    target_factor = derivation.removeprefix("contrib_")

    m_act_res = _compute_single_metric(conn, base_metric, entity, period.start, period.end)
    if m_act_res.status != "ok" or m_act_res.value is None:
        return _no_disponible(f"Métrica actual no disponible para {base_metric}.{derivation}")
    m_ref_res = _compute_single_metric(
        conn, base_metric, entity, period.reference.start, period.reference.end
    )
    if m_ref_res.status != "ok" or m_ref_res.value is None:
        return _no_disponible(
            f"Métrica de referencia no disponible para {base_metric}.{derivation}"
        )

    m_act, m_ref = m_act_res.value, m_ref_res.value
    if m_act <= 0.0 or m_ref <= 0.0:
        return _no_disponible(f"Valor no positivo en {base_metric} para LMDI")

    factor_act: dict[str, float] = {}
    factor_ref: dict[str, float] = {}
    for factor, _ in factors:
        act_res = _compute_single_metric(conn, factor, entity, period.start, period.end)
        ref_res = _compute_single_metric(
            conn, factor, entity, period.reference.start, period.reference.end
        )
        if act_res.status != "ok" or act_res.value is None or act_res.value <= 0.0:
            return _no_disponible(f"Factor actual {factor} no positivo o no disponible")
        if ref_res.status != "ok" or ref_res.value is None or ref_res.value <= 0.0:
            return _no_disponible(f"Factor de referencia {factor} no positivo o no disponible")
        factor_act[factor] = act_res.value
        factor_ref[factor] = ref_res.value

    log_mean = m_act if m_act == m_ref else (m_act - m_ref) / (math.log(m_act) - math.log(m_ref))

    contribs: dict[str, float] = {}
    for factor, exponent in factors:
        if factor_act[factor] == factor_ref[factor]:
            contribs[factor] = 0.0
        else:
            contribs[factor] = (
                log_mean * exponent * math.log(factor_act[factor] / factor_ref[factor])
            )

    changing = [factor for factor, _ in factors if factor_act[factor] != factor_ref[factor]]
    if changing:
        dominant = max(changing, key=lambda factor: abs(contribs[factor]))
        residual = (m_act - m_ref) - math.fsum(contribs.values())
        contribs[dominant] += residual

    return _ok(contribs[target_factor])


def truth(conn: duckdb.DuckDBPyConnection, metric: str, entity: str, period: str) -> OracleValue:
    """Calcula la verdad independiente de `(metric, entity, period)` sobre DuckDB."""
    try:
        unit_for(metric)
        entity_ref = parse_entity(entity)
        period_ref = parse_period(period)
    except ValueError as error:
        return _no_catalogo(str(error))

    base_metric, *derivations = metric.split(".")
    derivation = derivations[0] if derivations else None
    is_comparison = period_ref.reference is not None

    if derivation in _COMPARISON_DERIVATIONS:
        if not is_comparison:
            return _no_catalogo(f"La derivada {derivation} requiere un periodo de comparación")
        if derivation.startswith("contrib_") and (base_metric, derivation) not in _ALLOWED_CONTRIBS:
            return _no_catalogo(f"Combinación LMDI no soportada: {metric}")
    elif is_comparison:
        return _no_catalogo(f"La métrica {metric} no admite periodo de comparación")

    if derivation is None:
        return _compute_single_metric(
            conn, base_metric, entity_ref, period_ref.start, period_ref.end
        )

    if derivation == "share":
        if entity_ref.dim is None:
            return _ambiguo("share con entidad plana es ambiguo respecto al alcance de A")
        force_hourly = entity_ref.dim == "hour"
        num_res = _compute_single_metric(
            conn, base_metric, entity_ref, period_ref.start, period_ref.end
        )
        if num_res.status != "ok" or num_res.value is None:
            return num_res
        parent = EntityRef(base=entity_ref.base, dim=None, value=None)
        den_res = _compute_single_metric(
            conn,
            base_metric,
            parent,
            period_ref.start,
            period_ref.end,
            force_hourly=force_hourly,
        )
        if den_res.status != "ok" or den_res.value is None:
            return den_res
        if den_res.value == 0.0:
            return _no_disponible(f"Denominador cero al calcular {metric}")
        return _ok(num_res.value / den_res.value)

    if derivation in {"delta_abs", "delta_pct"}:
        assert period_ref.reference is not None
        act_res = _compute_single_metric(
            conn, base_metric, entity_ref, period_ref.start, period_ref.end
        )
        if act_res.status != "ok" or act_res.value is None:
            return act_res
        ref_res = _compute_single_metric(
            conn,
            base_metric,
            entity_ref,
            period_ref.reference.start,
            period_ref.reference.end,
        )
        if ref_res.status != "ok" or ref_res.value is None:
            return ref_res
        delta_abs = act_res.value - ref_res.value
        if derivation == "delta_abs":
            return _ok(delta_abs)
        if ref_res.value == 0.0:
            return _no_disponible(f"Referencia cero al calcular {metric}")
        return _ok(delta_abs / ref_res.value)

    return _compute_contrib(conn, base_metric, derivation, entity_ref, period_ref)
