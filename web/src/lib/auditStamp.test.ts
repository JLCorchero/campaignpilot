// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { auditStamp } from './auditStamp.ts'
import { loadScenario } from './testFixtures.ts'

test('CA-1: el sello rotula estado, evidencias del libro, pasos de traza y modo, en ese orden', () => {
  assert.deepEqual(auditStamp(loadScenario('sc_003')), [
    { label: 'Estado', value: 'Diagnóstico' },
    { label: 'Evidencias en el libro', value: '5' },
    { label: 'Pasos de traza', value: '2' },
    { label: 'Modo', value: 'Precalculado' },
  ])
})

test('CA-1: sin evidencias el conteo es 0 y el estado es la abstención', () => {
  assert.deepEqual(auditStamp(loadScenario('sc_004')), [
    { label: 'Estado', value: 'Datos insuficientes' },
    { label: 'Evidencias en el libro', value: '0' },
    { label: 'Pasos de traza', value: '3' },
    { label: 'Modo', value: 'Precalculado' },
  ])
})

test('CA-2: el conteo sigue a los arrays reales (frontera: no es un literal) y el modo en vivo se rotula', () => {
  const response = { ...loadScenario('sc_003'), mode: 'live' as const }
  response.evidences = response.evidences.slice(0, 2)
  response.trace = [...response.trace, ...response.trace]
  const stamp = auditStamp(response)
  assert.equal(stamp.find((item) => item.label === 'Evidencias en el libro')?.value, '2')
  assert.equal(stamp.find((item) => item.label === 'Pasos de traza')?.value, '4')
  assert.equal(stamp.find((item) => item.label === 'Modo')?.value, 'En vivo')
})

test('CA-2: el sello nunca rotula las evidencias como «citadas»', () => {
  const stamp = auditStamp(loadScenario('sc_003'))
  assert.ok(stamp.length > 0, 'sin elementos la comprobación sería vacía')
  for (const item of stamp) {
    assert.equal(item.label.toLowerCase().includes('citad'), false)
  }
})
