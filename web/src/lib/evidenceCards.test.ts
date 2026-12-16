// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { buildEvidenceCards } from './evidenceCards.ts'
import { loadLivePrecomputed, loadScenario } from './testFixtures.ts'

test('CA-1: construye las tarjetas esperadas para los ocho precalculados', () => {
  assert.deepEqual(buildEvidenceCards(loadScenario('sc_001')), [
    { type: 'kpi', metric: 'cpc', entity: 'meta', valueEvidenceId: 'ev_1', badgeEvidenceIds: ['ev_4'] },
  ])
  assert.deepEqual(buildEvidenceCards(loadScenario('sc_002')), [
    {
      type: 'pair', metric: 'cpa', entity: 'cmp_07', referenceEvidenceId: 'ev_2',
      currentEvidenceId: 'ev_1', deltaEvidenceIds: ['ev_3'],
    },
    { type: 'contribution', evidenceId: 'ev_5' },
  ])
  assert.deepEqual(buildEvidenceCards(loadScenario('sc_003')), [
    {
      type: 'pair', metric: 'tracking_ratio', entity: 'meta', referenceEvidenceId: 'ev_8',
      currentEvidenceId: 'ev_7', deltaEvidenceIds: ['ev_9'],
    },
    { type: 'counts', firstEvidenceId: 'ev_1', secondEvidenceId: 'ev_4' },
  ])
  assert.deepEqual(buildEvidenceCards(loadScenario('sc_006')), [
    { type: 'kpi', metric: 'spend', entity: 'all', valueEvidenceId: 'ev_1', badgeEvidenceIds: ['ev_3', 'ev_4'] },
    { type: 'kpi', metric: 'cpa', entity: 'all', valueEvidenceId: 'ev_5', badgeEvidenceIds: ['ev_7', 'ev_8'] },
    { type: 'kpi', metric: 'roas', entity: 'all', valueEvidenceId: 'ev_9', badgeEvidenceIds: ['ev_11', 'ev_12'] },
  ])
  assert.deepEqual(buildEvidenceCards(loadScenario('sc_007')), [
    { type: 'deltas', evidenceIds: ['ev_3', 'ev_9'] },
  ])
  assert.deepEqual(buildEvidenceCards(loadScenario('sc_008')), [
    {
      type: 'kpi', metric: 'conversions', entity: 'meta|weekday=fri',
      valueEvidenceId: 'ev_1', badgeEvidenceIds: ['ev_2'],
    },
  ])
  assert.deepEqual(buildEvidenceCards(loadScenario('sc_004')), [])
  assert.deepEqual(buildEvidenceCards(loadScenario('sc_005')), [])
})

test('CA-2: el waterfall exige referencia, valor actual y dos contribuciones', () => {
  const response = loadScenario('sc_002')
  response.evidences.push({
    evidence_id: 'ev_test', metric: 'cpa.contrib_cpc', entity: 'cmp_07',
    period: '2026-W48/2026-W47', value: 1.25, unit: 'EUR',
  })

  assert.deepEqual(buildEvidenceCards(response), [{
    type: 'waterfall', referenceEvidenceId: 'ev_2',
    contributionEvidenceIds: ['ev_5', 'ev_test'], currentEvidenceId: 'ev_1',
    deltaEvidenceIds: ['ev_3'],
  }])

  const noContributions = {
    ...response,
    evidences: response.evidences.filter((evidence) => !evidence.metric.startsWith('cpa.contrib_')),
  }
  const cards = buildEvidenceCards(noContributions)
  assert.equal(cards.some((card) => card.type === 'waterfall' || card.type === 'contribution'), false)
})

test('CA-2: cada referencia de tarjeta existe en evidences y no copia valores', () => {
  const response = loadScenario('sc_002')
  const knownIds = new Set(response.evidences.map((evidence) => evidence.evidence_id))
  const cards = buildEvidenceCards(response)
  assert.ok(cards.length > 0, 'sin tarjetas la comprobación sería vacía')

  for (const card of cards) {
    assert.equal('value' in card, false)
    const ids = JSON.stringify(card).match(/ev_[A-Za-z0-9_]+/g) ?? []
    assert.ok(ids.every((id) => knownIds.has(id)), `ID ajeno a la respuesta: ${ids.join(', ')}`)
  }
})

test('T6.12: toda evidencia citada tiene tarjeta, incluidas las delta_abs sin pareja (sc_007 en vivo)', () => {
  for (const id of ['sc_001', 'sc_002', 'sc_003', 'sc_004', 'sc_005', 'sc_006', 'sc_007', 'sc_008']) {
    const response = loadLivePrecomputed(id)
    const used = new Set(JSON.stringify(buildEvidenceCards(response)).match(/ev_[A-Za-z0-9_]+/g) ?? [])
    const missing = response.evidences.map((evidence) => evidence.evidence_id).filter((evidenceId) => !used.has(evidenceId))
    assert.deepEqual(missing, [], `${id}: evidencias sin tarjeta`)
  }
  const cards = buildEvidenceCards(loadLivePrecomputed('sc_007'))
  assert.deepEqual(cards.find((card) => card.type === 'deltas'), { type: 'deltas', evidenceIds: ['ev_11', 'ev_19'] })
})
