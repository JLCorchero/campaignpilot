// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { buildJourney } from './journey.ts'
import { loadScenario } from './testFixtures.ts'

test('CA-6: conserva intentos de síntesis, abstención y evidencias citadas', () => {
  const sc004 = buildJourney(loadScenario('sc_004'))
  assert.deepEqual(sc004.verifier.map((attempt) => attempt.verdict), ['no_verificado', 'sin_evidencias'])
  assert.equal(sc004.answer.status, 'insufficient_data')
  assert.equal(sc004.answer.degradedReason, 'sin_evidencias')

  const sc005 = buildJourney(loadScenario('sc_005'))
  assert.deepEqual(sc005.verifier.map((attempt) => attempt.verdict), ['no_verificado', 'verificado'])
  assert.equal(sc005.verifier[1]?.retried, true)
  assert.equal(sc005.answer.status, 'insufficient_data')

  const sc003 = buildJourney(loadScenario('sc_003'))
  assert.deepEqual(sc003.tools.map((step) => step.tool), ['check_tracking'])
  assert.deepEqual(sc003.evidence.evidenceIds, ['ev_1', 'ev_4', 'ev_7', 'ev_8', 'ev_9'])
})

test('CA-7: precalculado omite latencias (null) y live redondea latencias a milisegundos', () => {
  const precomputed = buildJourney(loadScenario('sc_003'))
  const latencyLabels = [
    precomputed.question.latencyLabel,
    ...precomputed.tools.map((step) => step.latencyLabel),
    precomputed.evidence.latencyLabel,
    ...precomputed.verifier.map((attempt) => attempt.latencyLabel),
    precomputed.answer.latencyLabel,
  ]
  assert.ok(latencyLabels.length > 0)
  assert.ok(latencyLabels.every((label) => label === null))

  const liveResponse = { ...loadScenario('sc_003'), mode: 'live' as const }
  const live = buildJourney(liveResponse)
  const liveLabels = [
    live.question.latencyLabel,
    ...live.tools.map((step) => step.latencyLabel),
    live.evidence.latencyLabel,
    ...live.verifier.map((attempt) => attempt.latencyLabel),
    live.answer.latencyLabel,
  ]
  assert.ok(liveLabels.every((label) => typeof label === 'string' && /^\d+ ms$/.test(label)))
  assert.ok(liveLabels.includes('35 ms'), '34,856 ms debe redondearse a 35 ms')
  assert.ok(liveLabels.every((label) => label !== '1.276769005926326 ms'))
})

test('CA-7: marca como error el paso de herramienta que tiene error_type', () => {
  const response = loadScenario('sc_003')
  response.trace[0]!.error_type = 'ToolError'
  const journey = buildJourney(response)
  assert.equal(journey.tools[0]?.error, 'ToolError')
})
