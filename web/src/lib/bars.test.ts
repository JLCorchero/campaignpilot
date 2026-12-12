// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { barFractions } from './bars.ts'

test('CA-5: normaliza al máximo absoluto y conserva la dirección negativa', () => {
  assert.deepEqual(barFractions([16.58, 41.2, -8.24]), [
    { fraction: 16.58 / 41.2, negative: false },
    { fraction: 1, negative: false },
    { fraction: 8.24 / 41.2, negative: true },
  ])
})

test('CA-5: ceros y lista vacía no producen NaN ni valores fuera de escala', () => {
  assert.deepEqual(barFractions([0, 0]), [
    { fraction: 0, negative: false },
    { fraction: 0, negative: false },
  ])
  assert.deepEqual(barFractions([]), [])
  for (const { fraction } of barFractions([-100, 1, 0])) {
    assert.ok(Number.isFinite(fraction))
    assert.ok(fraction >= 0 && fraction <= 1)
  }
})
