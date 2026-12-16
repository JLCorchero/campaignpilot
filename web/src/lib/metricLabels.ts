const BASE_METRIC_LABELS: Record<string, string> = {
  ctr: 'CTR',
  cpc: 'CPC',
  cvr: 'Tasa de conversión (CVR)',
  cpa: 'CPA',
  roas: 'ROAS',
  spend: 'Gasto',
  impressions: 'Impresiones',
  clicks: 'Clics',
  conversions: 'Conversiones',
  conversion_value: 'Valor de conversión',
  revenue: 'Ingresos',
  shop_orders: 'Pedidos de la tienda',
  budget_exhausted_hour: 'Hora de agotamiento del presupuesto',
  daily_budget: 'Presupuesto diario',
  avg_daily_spend: 'Gasto medio diario',
  aov: 'Ticket medio (AOV)',
  tracking_ratio: 'Ratio de medición',
  budget_share: 'Cuota de presupuesto',
}

const DERIVATION_FORMATTERS: Record<string, (baseLabel: string) => string> = {
  delta_abs: (baseLabel) => `Variación de ${baseLabel}`,
  delta_pct: (baseLabel) => `Variación % de ${baseLabel}`,
  share: (baseLabel) => `Cuota de ${baseLabel}`,
  contrib_cpc: (baseLabel) => `Contribución del CPC a ${baseLabel}`,
  contrib_cvr: (baseLabel) => `Contribución de la CVR a ${baseLabel}`,
  contrib_aov: (baseLabel) => `Contribución del AOV a ${baseLabel}`,
}

/** Nombre legible en español de una métrica base, auxiliar o derivada. */
export function metricLabel(metric: string): string {
  const dotIndex = metric.indexOf('.')
  if (dotIndex === -1) {
    return BASE_METRIC_LABELS[metric] ?? metric
  }
  const base = metric.slice(0, dotIndex)
  const derivation = metric.slice(dotIndex + 1)
  const baseLabel = BASE_METRIC_LABELS[base]
  const formatter = DERIVATION_FORMATTERS[derivation]
  if (!baseLabel || !formatter) {
    return metric
  }
  return formatter(baseLabel)
}
