// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import { readFileSync } from 'node:fs'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import {
  buildDeclarationItems,
  buildFrontierRows,
  buildKpiStrip,
  buildMainRows,
  buildRuleRows,
  declarationKindLabel,
  parseBenchmark,
  type BenchmarkData,
} from './benchmark.ts'

function loadBenchmarkRaw(): Record<string, unknown> {
  const url = new URL('../../../eval/reports/benchmark.json', import.meta.url)
  return JSON.parse(readFileSync(url, 'utf8')) as Record<string, unknown>
}

function loadBenchmarkData(): BenchmarkData {
  const parsed = parseBenchmark(loadBenchmarkRaw())
  assert.equal(parsed.ok, true, parsed.ok ? '' : parsed.error)
  if (!parsed.ok) throw new Error(parsed.error)
  return parsed.data
}

test('CA-2: parseBenchmark acepta el JSON real de eval/reports/benchmark.json', () => {
  const parsed = parseBenchmark(loadBenchmarkRaw())
  assert.equal(parsed.ok, true)
  if (parsed.ok) {
    assert.equal(parsed.data.official_profile, 'haiku')
    assert.ok(parsed.data.declarations.length > 0)
  }
})

test('CA-2: parseBenchmark rechaza un JSON sin main', () => {
  const raw = loadBenchmarkRaw()
  delete raw.main
  const parsed = parseBenchmark(raw)
  assert.equal(parsed.ok, false)
})

test('CA-2: parseBenchmark rechaza una tasa no numérica o no finita', () => {
  const raw = loadBenchmarkRaw()
  const main = raw.main as Record<string, Record<string, Record<string, unknown>>>
  main.haiku.A.task_rate = '77.1%'
  const parsedString = parseBenchmark(raw)
  assert.equal(parsedString.ok, false)

  const rawNaN = loadBenchmarkRaw()
  const mainNaN = rawNaN.main as Record<string, Record<string, Record<string, unknown>>>
  mainNaN.haiku.A.task_rate = Number.NaN
  const parsedNaN = parseBenchmark(rawNaN)
  assert.equal(parsedNaN.ok, false)
})

test('CA-2: parseBenchmark rechaza frontier mal formado', () => {
  const raw = loadBenchmarkRaw()
  raw.frontier = { opus: { A: { n: '30', task_rate: 0.8 } } }
  const parsed = parseBenchmark(raw)
  assert.equal(parsed.ok, false)

  const rawMissing = loadBenchmarkRaw()
  delete rawMissing.frontier
  assert.equal(parseBenchmark(rawMissing).ok, false)
})

test('CA-2: parseBenchmark rechaza declaraciones sin text', () => {
  const raw = loadBenchmarkRaw()
  const declarations = raw.declarations as Array<Record<string, unknown>>
  delete declarations[0].text
  const parsed = parseBenchmark(raw)
  assert.equal(parsed.ok, false)

  const rawEmptyText = loadBenchmarkRaw()
  const declarationsEmpty = rawEmptyText.declarations as Array<Record<string, unknown>>
  declarationsEmpty[0].text = '   '
  assert.equal(parseBenchmark(rawEmptyText).ok, false)
})

test('CA-2: parseBenchmark rechaza entradas no objeto o sin official_profile válido', () => {
  assert.equal(parseBenchmark(null).ok, false)
  assert.equal(parseBenchmark([]).ok, false)

  const raw = loadBenchmarkRaw()
  raw.official_profile = 'desconocido'
  assert.equal(parseBenchmark(raw).ok, false)
})

test('CA-1: cambiar cifras y official_profile en el fixture cambia las filas generadas (sin literales)', () => {
  const baseData = loadBenchmarkData()
  const mutatedRaw = loadBenchmarkRaw()
  mutatedRaw.official_profile = 'gpt_oss'
  const main = mutatedRaw.main as Record<string, Record<string, Record<string, unknown>>>
  main.haiku.A.task_rate = 0.5
  main.haiku.A.factual_error_rate = 0.123
  main.haiku.A.cost_per_solved = 0.0999
  const r1 = mutatedRaw.r1 as Record<string, { overall_ci: Record<string, number> }>
  r1.gpt_oss.overall_ci.diff = 0.25
  const frontier = mutatedRaw.frontier as Record<string, Record<string, Record<string, unknown>>>
  frontier.opus.A.task_rate = 0.9

  const mutatedParsed = parseBenchmark(mutatedRaw)
  assert.equal(mutatedParsed.ok, true)
  if (!mutatedParsed.ok) return

  const baseHaikuA = buildMainRows(baseData).find((row) => row.profile === 'haiku' && row.system === 'A')
  const mutatedHaikuA = buildMainRows(mutatedParsed.data).find((row) => row.profile === 'haiku' && row.system === 'A')
  if (!baseHaikuA || !mutatedHaikuA) throw new Error('Falta fila haiku/A')
  assert.notEqual(mutatedHaikuA.taskRate, baseHaikuA.taskRate)
  assert.equal(mutatedHaikuA.taskRate, '50,0 %')
  assert.equal(mutatedHaikuA.factualErrorRate, '12,3 %')
  assert.equal(mutatedHaikuA.costPerSolved, '0,0999 $')
  assert.equal(mutatedHaikuA.isOfficial, false)

  const mutatedGptA = buildMainRows(mutatedParsed.data).find((row) => row.profile === 'gpt_oss' && row.system === 'A')
  if (!mutatedGptA) throw new Error('Falta fila gpt_oss/A')
  assert.equal(mutatedGptA.isOfficial, true)

  const mutatedR1 = buildRuleRows(mutatedParsed.data).find((row) => row.ruleId === 'R1')
  if (!mutatedR1) throw new Error('Falta fila R1')
  assert.equal(mutatedR1.diffFormatted, '+25,0 pp')

  const mutatedOpusA = buildFrontierRows(mutatedParsed.data).find((row) => row.profile === 'opus' && row.system === 'A')
  if (!mutatedOpusA) throw new Error('Falta fila opus/A')
  assert.equal(mutatedOpusA.taskRate, '90,0 %')
})

test('CA-3: buildMainRows ordena oficial primero y formatea porcentajes, nulos y costes en es-ES', () => {
  const data = loadBenchmarkData()
  const rows = buildMainRows(data)
  assert.equal(rows.length, 6)
  assert.equal(rows[0].profile, 'haiku')
  assert.equal(rows[0].system, 'A')
  assert.equal(rows[0].isOfficial, true)
  assert.equal(rows[0].taskRate, '77,1 %')
  assert.equal(rows[0].factualErrorRate, '0,0 %')
  assert.equal(rows[0].costPerSolved, '0,0076 $')

  const gptOssB = rows.find((row) => row.profile === 'gpt_oss' && row.system === 'B')
  if (!gptOssB) throw new Error('Falta fila gpt_oss/B')
  assert.equal(gptOssB.isOfficial, false)
  assert.equal(gptOssB.taskRate, '14,3 %')
  assert.equal(gptOssB.factualErrorRate, '—')
})

test('CA-3: buildRuleRows produce R1, R2 y R3 con veredicto e IC95 en pp con signo y coma decimal', () => {
  const data = loadBenchmarkData()
  const rules = buildRuleRows(data)
  assert.deepEqual(
    rules.map((rule) => rule.ruleId),
    ['R1', 'R2', 'R3'],
  )
  assert.equal(rules[0].verdict, 'A compensa')
  assert.equal(rules[0].diffFormatted, '+30,0 pp')
  assert.equal(rules[0].ciFormatted, '[+17,1; +42,9] pp')

  assert.equal(rules[1].diffFormatted, '+1,4 pp')
  assert.equal(rules[1].ciFormatted, '[−10,0; +12,9] pp')

  assert.equal(rules[2].diffFormatted, '−10,0 pp')
  assert.equal(rules[2].ciFormatted, '[−23,3; +3,3] pp')
})

test('CA-3: buildFrontierRows compara opus y haiku en el subconjunto n = 30', () => {
  const data = loadBenchmarkData()
  const rows = buildFrontierRows(data)
  assert.ok(rows.length >= 4)
  assert.ok(rows.every((row) => row.n === 30))

  const opusA = rows.find((row) => row.profile === 'opus' && row.system === 'A')
  const haikuA = rows.find((row) => row.profile === 'haiku' && row.system === 'A')
  if (!opusA || !haikuA) throw new Error('Falta fila opus/A o haiku/A')
  assert.equal(opusA.taskRate, '86,7 %')
  assert.equal(opusA.factualErrorRate, '0,0 %')
  assert.equal(opusA.costPerSolved, '0,2371 $')
  assert.equal(haikuA.taskRate, '73,3 %')
})

test('CA-3: buildDeclarationItems devuelve las declaraciones del JSON en orden', () => {
  const data = loadBenchmarkData()
  const items = buildDeclarationItems(data)
  assert.equal(items.length, data.declarations.length)
  assert.equal(items[0].id, 'version_bench_v1_final')
  assert.ok(items.some((item) => item.id === 'cache_gpt_oss_b'))
})

test('declarationKindLabel muestra las etiquetas con tilde y deja pasar las desconocidas', () => {
  assert.equal(declarationKindLabel('distorsion'), 'Distorsión')
  assert.equal(declarationKindLabel('limitacion'), 'Limitación')
  assert.equal(declarationKindLabel('version'), 'Versión')
  assert.equal(declarationKindLabel('otro'), 'otro')
})

test('buildKpiStrip resume el perfil oficial sin calcular cifras nuevas', () => {
  const parsed = parseBenchmark(loadBenchmarkRaw())
  if (!parsed.ok) throw new Error(parsed.error)
  const kpis = buildKpiStrip(parsed.data)
  assert.deepEqual(
    kpis.map((kpi) => kpi.id),
    ['task_rate_a', 'factual_error_a', 'r1_diff', 'cost_a'],
  )
  assert.equal(kpis[0].value, '77,1 %')
  assert.equal(kpis[1].value, '0,0 %')
  assert.equal(kpis[2].value, '+30,0 pp')
  assert.equal(kpis[3].value, '0,0076 $')
  assert.ok(kpis.every((kpi) => kpi.label.length > 0))
})

test('buildKpiStrip omite las cifras que faltan en el JSON', () => {
  const parsed = parseBenchmark(loadBenchmarkRaw())
  if (!parsed.ok) throw new Error(parsed.error)
  const data: BenchmarkData = { ...parsed.data, main: {}, r1: {} }
  assert.deepEqual(buildKpiStrip(data), [])
})
