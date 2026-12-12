// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { actionClipboardText } from './actions.ts'
import { loadScenario } from './testFixtures.ts'

test('CA-4: conserva la acción precalculada y añade la advertencia de decisión humana sin cifras nuevas', () => {
  const action = loadScenario('sc_002').actions[0]
  assert.ok(action, 'sc_002 debe incluir una acción precalculada')

  const clipboardText = actionClipboardText(action)
  assert.ok(clipboardText.includes(action), 'debe conservar el texto de acción enviado por el backend')
  assert.ok(clipboardText.includes('Requiere decisión humana: el agente no ejecuta cambios.'))

  const sourceDigits = new Set(action.match(/\d/g) ?? [])
  const resultDigits = clipboardText.match(/\d/g) ?? []
  assert.ok(resultDigits.every((digit) => sourceDigits.has(digit)), 'el texto copiado añadió cifras ajenas al origen')
})
