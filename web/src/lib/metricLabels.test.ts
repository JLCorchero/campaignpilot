// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { metricLabel } from './metricLabels.ts'

const BASE_AND_AUX_CASES: ReadonlyArray<readonly [string, string]> = [
  ['ctr', 'CTR'],
  ['cpc', 'CPC'],
  ['cvr', 'Tasa de conversión (CVR)'],
  ['cpa', 'CPA'],
  ['roas', 'ROAS'],
  ['spend', 'Gasto'],
  ['impressions', 'Impresiones'],
  ['clicks', 'Clics'],
  ['conversions', 'Conversiones'],
  ['conversion_value', 'Valor de conversión'],
  ['revenue', 'Ingresos'],
  ['shop_orders', 'Pedidos de la tienda'],
  ['budget_exhausted_hour', 'Hora de agotamiento del presupuesto'],
  ['daily_budget', 'Presupuesto diario'],
  ['avg_daily_spend', 'Gasto medio diario'],
  ['aov', 'Ticket medio (AOV)'],
  ['tracking_ratio', 'Ratio de medición'],
  ['budget_share', 'Cuota de presupuesto'],
]

test('CA-1 (T6.12): metricLabel traduce las 18 métricas base y auxiliares', () => {
  for (const [code, expected] of BASE_AND_AUX_CASES) {
    assert.equal(metricLabel(code), expected, `Debe traducir ${code}`)
  }
})

test('CA-1 (T6.12): metricLabel traduce cada derivada sobre al menos 2 bases', () => {
  const cases: ReadonlyArray<readonly [string, string]> = [
    ['cpa.delta_abs', 'Variación de CPA'],
    ['spend.delta_abs', 'Variación de Gasto'],
    ['cpa.delta_pct', 'Variación % de CPA'],
    ['ctr.delta_pct', 'Variación % de CTR'],
    ['spend.share', 'Cuota de Gasto'],
    ['conversions.share', 'Cuota de Conversiones'],
    ['cpa.contrib_cpc', 'Contribución del CPC a CPA'],
    ['roas.contrib_cpc', 'Contribución del CPC a ROAS'],
    ['cpa.contrib_cvr', 'Contribución de la CVR a CPA'],
    ['roas.contrib_cvr', 'Contribución de la CVR a ROAS'],
    ['cpa.contrib_aov', 'Contribución del AOV a CPA'],
    ['roas.contrib_aov', 'Contribución del AOV a ROAS'],
  ]
  for (const [code, expected] of cases) {
    assert.equal(metricLabel(code), expected, `Debe traducir ${code}`)
  }
})

test('CA-1 (T6.12): metricLabel devuelve el código literal ante métricas o derivadas desconocidas', () => {
  assert.equal(metricLabel('unknown_metric'), 'unknown_metric')
  assert.equal(metricLabel('cpa.foo'), 'cpa.foo')
  assert.equal(metricLabel('unknown_metric.delta_abs'), 'unknown_metric.delta_abs')
  assert.equal(metricLabel(''), '')
})
