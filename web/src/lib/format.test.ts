// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { evidenceLabel, formatEvidence } from './format.ts'
import { loadScenario } from './testFixtures.ts'
import type { Evidence } from './types'

test('CA-3: formato idéntico al texto de cada segmento con evidencia precalculada', () => {
  for (let index = 1; index <= 8; index += 1) {
    const response = loadScenario(`sc_${String(index).padStart(3, '0')}`)
    const evidenceById = new Map(response.evidences.map((evidence) => [evidence.evidence_id, evidence]))
    for (const line of response.segments ?? []) {
      for (const segment of line) {
        if (segment.evidence_id === null) continue
        const evidence = evidenceById.get(segment.evidence_id)
        if (!evidence) throw new Error(`Falta ${segment.evidence_id} en evidences`)
        assert.equal(formatEvidence(evidence), segment.text, `${response.scenario_id}/${segment.evidence_id}`)
      }
    }
  }
})

test('CA-3: conserva signo, agrupación, ceros, porcentajes y hora es-ES', () => {
  const cases: Array<[Evidence, string]> = [
    [{ evidence_id: 'ev_a', metric: 'roas.delta_abs', entity: 'all', period: 'p', value: -0.13, unit: 'ratio' }, '−0,13'],
    [{ evidence_id: 'ev_b', metric: 'spend', entity: 'all', period: 'p', value: 19843.65, unit: 'EUR' }, '19.843,65 €'],
    [{ evidence_id: 'ev_c', metric: 'cpa.delta_abs', entity: 'all', period: 'p', value: 0, unit: 'EUR' }, '0,00 €'],
    [{ evidence_id: 'ev_d', metric: 'ctr', entity: 'all', period: 'p', value: 0.0123, unit: 'ratio' }, '1,23 %'],
    [{ evidence_id: 'ev_e', metric: 'cvr', entity: 'all', period: 'p', value: 0.0456, unit: 'ratio' }, '4,56 %'],
    [{ evidence_id: 'ev_f', metric: 'tracking_ratio', entity: 'meta', period: 'p', value: 0.625, unit: 'ratio' }, '62,5 %'],
    [{ evidence_id: 'ev_g', metric: 'budget_exhausted_hour', entity: 'meta', period: 'p', value: 14, unit: 'hour' }, '14:00'],
    [{ evidence_id: 'ev_h', metric: 'ctr.delta_abs', entity: 'meta', period: 'p', value: 0.0012, unit: 'ratio' }, '+0,12 pp'],
  ]

  for (const [evidence, expected] of cases) assert.equal(formatEvidence(evidence), expected, evidence.metric)
})

test('CA-4: usa el segmento renderizado y recurre al formato para ev_9 de sc_003', () => {
  const response = loadScenario('sc_003')
  const segmented = response.evidences.find((evidence) => evidence.evidence_id === 'ev_7')
  if (!segmented) throw new Error('Falta ev_7 en evidences')
  segmented.value = 0
  assert.equal(evidenceLabel(response, 'ev_7'), '40,2 %')
  assert.equal(evidenceLabel(response, 'ev_9'), '−62,0 %')
})
