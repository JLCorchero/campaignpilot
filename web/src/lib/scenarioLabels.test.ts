// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import { readFileSync } from 'node:fs'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import { stratumLabel } from './scenarioLabels.ts'

const STRATUM_LABELS: Record<string, string> = {
  simple: 'Causa única',
  healthy: 'Semana sana',
  confounded: 'Causas mezcladas',
  adversarial: 'Inyección de instrucciones',
  edge: 'Caso límite',
  open: 'Pregunta abierta',
}

test('CA-1: traduce los estratos conocidos y conserva intacto uno desconocido', () => {
  for (const [stratum, expected] of Object.entries(STRATUM_LABELS)) {
    assert.equal(stratumLabel(stratum), expected)
  }
  assert.equal(stratumLabel('desconocido'), 'desconocido')
  assert.equal(stratumLabel(''), '')
})

test('CA-1: etiqueta todos los estratos reales sin producir etiquetas vacías o undefined', () => {
  const yamlUrl = new URL('../../../eval/scenarios/scenarios_v0.yaml', import.meta.url)
  const yaml = readFileSync(yamlUrl, 'utf8')
  const realStrata = [...yaml.matchAll(/^\s+stratum:\s*([^\s#]+)/gm)]
    .map((match) => match[1])
    .filter((stratum): stratum is string => stratum !== undefined)

  assert.ok(realStrata.length > 0, 'no se encontraron estratos reales en el YAML')
  for (const stratum of realStrata) {
    const label = stratumLabel(stratum)
    assert.notEqual(label, '', `etiqueta vacía para ${stratum}`)
    assert.notEqual(label, 'undefined', `etiqueta undefined para ${stratum}`)
    assert.ok(stratum in STRATUM_LABELS, `estrato real sin etiqueta: ${stratum}`)
    assert.equal(label, STRATUM_LABELS[stratum])
  }
})
