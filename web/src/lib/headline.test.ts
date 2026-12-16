// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { selectHeadline } from './headline.ts'
import { loadLivePrecomputed } from './testFixtures.ts'
import type { AskResponse } from './types.ts'

function baseSyntheticResponse(partial: Partial<AskResponse>): AskResponse {
  return {
    scenario_id: 'sc_synthetic',
    mode: 'precomputed',
    status: 'answered',
    text_lines: ['Resumen'],
    actions: [],
    evidences: [],
    trace: [],
    degraded_reason: null,
    ...partial,
  }
}

test('CA-2 (T6.12): selectHeadline sobre el precalculado vivo de sc_007 devuelve cpa en meta (ev_2 -> ev_1)', () => {
  const response = loadLivePrecomputed('sc_007')
  const headline = selectHeadline(response)
  assert.deepEqual(headline, {
    metric: 'cpa',
    entity: 'meta',
    referenceEvidenceId: 'ev_2',
    currentEvidenceId: 'ev_1',
    deltaEvidenceIds: [],
  })
})

test('CA-2 (T6.12): selectHeadline prioriza la pareja citada antes en segments aunque sea segunda en evidences', () => {
  const response = baseSyntheticResponse({
    segments: [
      [
        { text: 'El gasto subió a ', evidence_id: null },
        { text: '1.200,00 €', evidence_id: 'ev_4' },
        { text: ' frente a ', evidence_id: null },
        { text: '900,00 €', evidence_id: 'ev_3' },
      ],
      [
        { text: 'El CPA fue ', evidence_id: null },
        { text: '20,00 €', evidence_id: 'ev_1' },
      ],
    ],
    evidences: [
      { evidence_id: 'ev_1', metric: 'cpa', entity: 'meta', period: '2026-W48', value: 20, unit: 'EUR' },
      { evidence_id: 'ev_2', metric: 'cpa', entity: 'meta', period: '2026-W47', value: 15, unit: 'EUR' },
      { evidence_id: 'ev_3', metric: 'spend', entity: 'meta', period: '2026-W47', value: 900, unit: 'EUR' },
      { evidence_id: 'ev_4', metric: 'spend', entity: 'meta', period: '2026-W48', value: 1200, unit: 'EUR' },
      { evidence_id: 'ev_5', metric: 'spend.delta_pct', entity: 'meta', period: '2026-W48/2026-W47', value: 0.333, unit: 'ratio' },
    ],
  })

  assert.deepEqual(selectHeadline(response), {
    metric: 'spend',
    entity: 'meta',
    referenceEvidenceId: 'ev_3',
    currentEvidenceId: 'ev_4',
    deltaEvidenceIds: ['ev_5'],
  })
})

test('CA-2 (T6.12): sin citas en segments desempata por el orden de buildEvidenceCards', () => {
  const response = baseSyntheticResponse({
    segments: [[{ text: 'Sin referencias numéricas.', evidence_id: null }]],
    evidences: [
      { evidence_id: 'ev_1', metric: 'cpa', entity: 'meta', period: '2026-W48', value: 20, unit: 'EUR' },
      { evidence_id: 'ev_2', metric: 'cpa', entity: 'meta', period: '2026-W47', value: 15, unit: 'EUR' },
      { evidence_id: 'ev_3', metric: 'spend', entity: 'meta', period: '2026-W47', value: 900, unit: 'EUR' },
      { evidence_id: 'ev_4', metric: 'spend', entity: 'meta', period: '2026-W48', value: 1200, unit: 'EUR' },
    ],
  })

  assert.deepEqual(selectHeadline(response), {
    metric: 'cpa',
    entity: 'meta',
    referenceEvidenceId: 'ev_2',
    currentEvidenceId: 'ev_1',
    deltaEvidenceIds: [],
  })
})

test('CA-2 (T6.12): sin tarjetas pair ni waterfall devuelve null', () => {
  const response = baseSyntheticResponse({
    segments: [[{ text: 'Solo un KPI ', evidence_id: null }, { text: '0,45 €', evidence_id: 'ev_1' }]],
    evidences: [
      { evidence_id: 'ev_1', metric: 'cpc', entity: 'meta', period: '2026-W48', value: 0.45, unit: 'EUR' },
    ],
  })

  assert.equal(selectHeadline(response), null)
})
