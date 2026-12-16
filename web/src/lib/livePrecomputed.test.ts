// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { auditStamp } from './auditStamp.ts'
import { buildEvidenceCards } from './evidenceCards.ts'
import { buildJourney } from './journey.ts'
import { loadLivePrecomputed } from './testFixtures.ts'

function cardEvidenceIds(card: object): string[] {
  return Object.entries(card)
    .filter(([key]) => /EvidenceIds?$|^evidenceIds?$/.test(key))
    .flatMap(([, value]) => (Array.isArray(value) ? value : [value]))
    .filter((value): value is string => typeof value === 'string')
}

const IDS = ['sc_001', 'sc_002', 'sc_003', 'sc_004', 'sc_005', 'sc_006', 'sc_007', 'sc_008']

test('los 8 precalculados vivos construyen recorrido, sello y tarjetas con evidencias existentes', () => {
  for (const id of IDS) {
    const response = loadLivePrecomputed(id)
    assert.equal(response.scenario_id, id)
    assert.equal(response.mode, 'precomputed')
    const journey = buildJourney(response)
    assert.equal(journey.answer.status, response.status, id)
    assert.ok(auditStamp(response).length > 0, id)
    const known = new Set(response.evidences.map((ev) => ev.evidence_id))
    for (const card of buildEvidenceCards(response)) {
      for (const ref of cardEvidenceIds(card)) {
        assert.ok(known.has(ref), `${id}: ${ref} no está en evidences`)
      }
    }
  }
})
