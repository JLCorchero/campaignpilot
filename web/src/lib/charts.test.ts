// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { ringArc } from './charts.ts'

test('CA-4 (T6.12): ringArc calcula circunferencia y dashOffset con acotación [0, 1]', () => {
  const r = 40
  const expectedCirc = 2 * Math.PI * r

  const cases: ReadonlyArray<{ fraction: number; expectedOffset: number; label: string }> = [
    { fraction: 0, expectedOffset: expectedCirc, label: 'fracción 0' },
    { fraction: 1, expectedOffset: 0, label: 'fracción 1' },
    { fraction: 0.771, expectedOffset: expectedCirc * (1 - 0.771), label: 'fracción 0.771' },
    { fraction: 1.2, expectedOffset: 0, label: 'fracción > 1 acotada a 1' },
    { fraction: -0.1, expectedOffset: expectedCirc, label: 'fracción < 0 acotada a 0' },
    { fraction: Number.NaN, expectedOffset: expectedCirc, label: 'fracción NaN tratada como 0' },
  ]

  for (const c of cases) {
    const arc = ringArc(c.fraction, r)
    assert.ok(Math.abs(arc.circumference - expectedCirc) < 1e-9, `circumference (${c.label})`)
    assert.ok(Math.abs(arc.dashOffset - c.expectedOffset) < 1e-9, `dashOffset (${c.label})`)
  }
})

test('CA-4 (T6.12): ringArc lanza error si radius no es positivo', () => {
  assert.throws(() => ringArc(0.5, 0))
  assert.throws(() => ringArc(0.5, -10))
})
