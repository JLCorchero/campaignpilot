// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import { readFileSync } from 'node:fs'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'

// Regresión de la auditoría de la Fase 6 (P1-1 y P2-3): se inspecciona el fuente de los componentes
// porque la suite de la UI no monta React.
function source(file: string): string {
  return readFileSync(new URL(`../components/${file}`, import.meta.url), 'utf8') as string
}

function svgBlocks(src: string): string[] {
  return src.split('<svg').slice(1).map((chunk) => chunk.split('</svg>')[0])
}

for (const file of ['BenchmarkView.tsx', 'HeadlineChart.tsx']) {
  test(`CA-1 (T6.13): en ${file}, un <svg> con hijos focalizables no declara role="img"`, () => {
    // Un hijo es focalizable si lleva tabIndex en el bloque o es un ParetoPointMark (tabIndex={0} dentro).
    const interactive = svgBlocks(source(file)).filter(
      (block) => block.includes('tabIndex') || block.includes('<ParetoPointMark'),
    )
    assert.ok(interactive.length > 0, 'el componente debe tener un gráfico interactivo')
    for (const block of interactive) {
      const openTag = block.slice(0, block.indexOf('>'))
      assert.doesNotMatch(openTag, /role="img"/)
      assert.match(openTag, /role="group"/)
      assert.match(openTag, /aria-labelledby=/)
    }
  })
}

test('CA-2 (T6.13): los puntos del Pareto no se anuncian como botón porque no se activan', () => {
  const src = source('BenchmarkView.tsx')
  const mark = src.slice(src.indexOf('function ParetoPointMark'), src.indexOf('</g>', src.indexOf('function ParetoPointMark')))
  assert.ok(mark.length > 0)
  assert.doesNotMatch(mark, /role="button"/)
  assert.match(mark, /role="img"/)
  assert.match(mark, /aria-label=/)
})

test('CA-2 (T6.13): los puntos de HeadlineChart sí son botones con activación por clic y teclado', () => {
  const src = source('HeadlineChart.tsx')
  const buttons = src.split('role="button"').length - 1
  assert.ok(buttons >= 2)
  assert.equal(src.split('onClick=').length - 1 >= buttons, true)
  assert.equal(src.split('onKeyDown=').length - 1 >= buttons, true)
})

test('CA-4 (T6.13): la barra superior no lleva el rótulo en inglés PAID MEDIA AUDIT', () => {
  const app = readFileSync(new URL('../App.tsx', import.meta.url), 'utf8') as string
  assert.doesNotMatch(app, /PAID MEDIA AUDIT/)
  assert.match(app, /className="topbar-product">AUDITORÍA DE CAMPAÑAS</)
})

test('CA-3 (T6.13): el resumen de las tablas plegadas no lleva los conteos escritos a mano', () => {
  const src = source('BenchmarkView.tsx')
  assert.doesNotMatch(src, /test n = 70, frontera n = 30 y 6 declaraciones/)
  assert.match(src, /detailsSummary\(/)
})
