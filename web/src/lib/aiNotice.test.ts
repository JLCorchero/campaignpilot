// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { AI_TRANSPARENCY_NOTICE } from './aiNotice.ts'

test('CA-4: el aviso del art. 50 informa de IA, cifras de herramientas y aprobación humana', () => {
  assert.ok(AI_TRANSPARENCY_NOTICE.trim().length > 0, 'El aviso no puede estar vacío')
  const normalized = AI_TRANSPARENCY_NOTICE.toLowerCase()
  assert.match(normalized, /sistema de ia|inteligencia artificial/, 'Debe indicar interacción con sistema de IA')
  assert.match(normalized, /herramientas? verificad/, 'Debe indicar que las cifras salen de herramientas verificadas')
  assert.match(normalized, /aprobación humana|supervisión humana/, 'Debe indicar que las acciones requieren aprobación humana')
})
