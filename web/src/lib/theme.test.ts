// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { resolveInitialTheme, THEME_STORAGE_KEY } from './theme.ts'

const cases: Array<{
  name: string
  stored: string | null
  prefersDark: boolean | null
  expected: 'dark' | 'light'
}> = [
  { name: 'el valor guardado light prevalece sobre sistema oscuro', stored: 'light', prefersDark: true, expected: 'light' },
  { name: 'el valor guardado dark prevalece sobre sistema claro', stored: 'dark', prefersDark: false, expected: 'dark' },
  { name: 'ignora el valor guardado azul y usa sistema oscuro', stored: 'azul', prefersDark: true, expected: 'dark' },
  { name: 'ignora el valor guardado vacío y usa sistema claro', stored: '', prefersDark: false, expected: 'light' },
  { name: 'sin valor guardado sigue sistema oscuro', stored: null, prefersDark: true, expected: 'dark' },
  { name: 'sin valor guardado sigue sistema claro', stored: null, prefersDark: false, expected: 'light' },
  { name: 'sin almacenamiento ni preferencia usa dark-first', stored: null, prefersDark: null, expected: 'dark' },
]

for (const entry of cases) {
  test(`CA-3: ${entry.name}`, () => {
    assert.equal(resolveInitialTheme(entry.stored, entry.prefersDark), entry.expected)
  })
}

test('CA-3: usa la clave de almacenamiento pública acordada', () => {
  assert.equal(THEME_STORAGE_KEY, 'campaignpilot-theme')
})
