// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { segmentDisplay } from './segmentDisplay.ts'
import { loadScenario } from './testFixtures.ts'
import type { Segment } from './types'

test('CA-2: muestra el texto, o el marcador exacto solo para segmentos con evidencia', () => {
  const evidenced: Segment = { text: '41,20 €', evidence_id: 'ev_1' }
  const literal: Segment = { text: 'importe 2026-W48', evidence_id: null }

  assert.equal(segmentDisplay(evidenced, false), evidenced.text)
  assert.equal(segmentDisplay(evidenced, true), '{ev_1}')
  assert.equal(segmentDisplay(literal, false), literal.text)
  assert.equal(segmentDisplay(literal, true), literal.text)
})

test('CA-2: los segmentos reales de sc_002 conservan literales y sustituyen cifras por marcadores', () => {
  const segments = loadScenario('sc_002').segments?.flat() ?? []
  const evidenceSegments = segments.filter((segment) => segment.evidence_id !== null)
  const displayed = segments.map((segment) => segmentDisplay(segment, true))
  const joined = displayed.join('')
  const markerCount = joined.match(/\{ev_\d+\}/g)?.length ?? 0

  assert.ok(evidenceSegments.length > 0, 'sc_002 no aporta segmentos con evidencia')
  assert.equal(markerCount, evidenceSegments.length)
  for (const segment of evidenceSegments) {
    const expectedMarker = `{${segment.evidence_id}}`
    const output = segmentDisplay(segment, true)
    assert.equal(output, expectedMarker)
    assert.doesNotMatch(output.replace(/\{ev_\d+\}/g, ''), /\d/)
  }

  for (const segment of segments.filter((candidate) => candidate.evidence_id === null)) {
    assert.equal(segmentDisplay(segment, true), segment.text)
  }
})
