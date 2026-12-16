// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { isSubmitShortcut, type SubmitShortcutEvent } from './shortcuts.ts'

const CASES: Array<{ name: string; event: SubmitShortcutEvent; expected: boolean }> = [
  { name: 'Enter + Cmd', event: { key: 'Enter', metaKey: true }, expected: true },
  { name: 'Enter + Ctrl', event: { key: 'Enter', ctrlKey: true }, expected: true },
  { name: 'Enter + Cmd + Ctrl', event: { key: 'Enter', metaKey: true, ctrlKey: true }, expected: true },
  { name: 'Enter sin modificadores', event: { key: 'Enter' }, expected: false },
  { name: 'Enter + Cmd + Shift', event: { key: 'Enter', metaKey: true, shiftKey: true }, expected: false },
  { name: 'Enter + Ctrl + Shift', event: { key: 'Enter', ctrlKey: true, shiftKey: true }, expected: false },
  { name: 'Enter + Cmd + Alt', event: { key: 'Enter', metaKey: true, altKey: true }, expected: false },
  { name: 'Enter + Ctrl + Alt', event: { key: 'Enter', ctrlKey: true, altKey: true }, expected: false },
  { name: 'Enter + Cmd durante composición IME', event: { key: 'Enter', metaKey: true, isComposing: true }, expected: false },
  { name: 'Enter + Ctrl durante composición IME', event: { key: 'Enter', ctrlKey: true, isComposing: true }, expected: false },
  { name: 'Otra tecla + Cmd', event: { key: 'a', metaKey: true }, expected: false },
  { name: 'Escape + Ctrl', event: { key: 'Escape', ctrlKey: true }, expected: false },
]

test('CA-5 (T6.11): isSubmitShortcut acepta solo Enter con Cmd/Ctrl sin Shift, Alt ni composición', () => {
  for (const item of CASES) {
    assert.equal(isSubmitShortcut(item.event), item.expected, item.name)
  }
})
