// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import assert from 'node:assert/strict'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import { readFileSync } from 'node:fs'
// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import test from 'node:test'
import {
  buildDecisionCards,
  buildDeclarationItems,
  buildFrontierRows,
  buildKpiStrip,
  buildMainRows,
  buildParetoPoints,
  buildRuleRows,
  buildTestBars,
  declarationKindLabel,
  detailsSummary,
  paretoFrontierPath,
  paretoLayout,
  parseBenchmark,
  type BenchmarkData,
  type ParetoEntry,
  type ParetoPoint,
  type PositionedParetoPoint,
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
  assert.equal(kpis[0].context, 'Pipeline fijo C: 47,1 %')
  assert.equal(kpis[1].context, 'Text-to-SQL B: 6,6 %')
  assert.equal(kpis[2].context, 'IC95 [+17,1; +42,9] pp')
  assert.equal(kpis[3].context, 'B: 0,0150 $ · C: 0,0027 $')
})

test('buildKpiStrip omite las cifras que faltan en el JSON', () => {
  const parsed = parseBenchmark(loadBenchmarkRaw())
  if (!parsed.ok) throw new Error(parsed.error)
  const data: BenchmarkData = { ...parsed.data, main: {}, r1: {} }
  assert.deepEqual(buildKpiStrip(data), [])
})

test('CA-1 (T6.11): parseBenchmark y buildParetoPoints devuelven los 8 puntos reales en orden fijo', () => {
  const raw = loadBenchmarkRaw()
  const rawPareto = raw.pareto as ParetoEntry[]
  const data = loadBenchmarkData()
  assert.equal(data.pareto.length, 8)

  const points = buildParetoPoints(data)
  assert.equal(points.length, 8)
  assert.deepEqual(
    points.map((point) => `${point.profile}/${point.system}`),
    [
      'haiku/A',
      'haiku/B',
      'haiku/C',
      'gpt_oss/A',
      'gpt_oss/B',
      'gpt_oss/C',
      'opus/A',
      'opus/B',
    ],
  )

  for (const point of points) {
    const source = rawPareto.find((entry) => entry.profile === point.profile && entry.system === point.system)
    if (!source) throw new Error(`Falta entrada ${point.profile}/${point.system} en benchmark.json`)
    assert.equal(point.costUsd, source.cost_usd)
    assert.equal(point.taskRate, source.task_rate)
    assert.equal(point.dominated, source.dominated)
    assert.equal(point.official, point.profile === data.official_profile)
  }

  const haikuA = points[0]!
  assert.equal(haikuA.label, 'A · Claude Haiku 5.5')
  assert.equal(haikuA.costLabel, '0,1777 $')
  assert.equal(haikuA.taskLabel, '73,3 %')
  assert.equal(haikuA.official, true)
  assert.equal(haikuA.dominated, false)

  const opusA = points[6]!
  assert.equal(opusA.label, 'A · Claude Opus 5.5')
  assert.equal(opusA.costLabel, '6,1639 $')
  assert.equal(opusA.taskLabel, '86,7 %')
  assert.equal(opusA.official, false)
})

test('CA-1 (T6.11): parseBenchmark rechaza entradas pareto inválidas (fronteras negativas)', () => {
  const cases: Array<{ name: string; mutate: (pareto: Array<Record<string, unknown>>) => void }> = [
    { name: 'perfil desconocido', mutate: (pareto) => { pareto[0]!.profile = 'sonnet' } },
    { name: 'sistema desconocido', mutate: (pareto) => { pareto[0]!.system = 'D' } },
    { name: 'cost_usd negativo', mutate: (pareto) => { pareto[0]!.cost_usd = -0.001 } },
    { name: 'cost_usd cero (sin escala logarítmica)', mutate: (pareto) => { pareto[0]!.cost_usd = 0 } },
    { name: 'cost_usd NaN', mutate: (pareto) => { pareto[0]!.cost_usd = Number.NaN } },
    { name: 'task_rate negativo', mutate: (pareto) => { pareto[0]!.task_rate = -0.01 } },
    { name: 'task_rate > 1', mutate: (pareto) => { pareto[0]!.task_rate = 1.001 } },
    { name: 'task_rate Infinity', mutate: (pareto) => { pareto[0]!.task_rate = Number.POSITIVE_INFINITY } },
    { name: 'dominated no booleano', mutate: (pareto) => { pareto[0]!.dominated = 'true' } },
  ]

  for (const testCase of cases) {
    const raw = loadBenchmarkRaw()
    testCase.mutate(raw.pareto as Array<Record<string, unknown>>)
    assert.equal(parseBenchmark(raw).ok, false, `Debe rechazar: ${testCase.name}`)
  }

  const rawMissing = loadBenchmarkRaw()
  delete rawMissing.pareto
  assert.equal(parseBenchmark(rawMissing).ok, false, 'Debe rechazar pareto ausente')
})

test('CA-2 (T6.11): paretoLayout escala X en logaritmo (coste) e Y lineal dentro de la caja interior', () => {
  const sample: ParetoPoint[] = [
    {
      profile: 'gpt_oss',
      system: 'B',
      costUsd: 1,
      taskRate: 0,
      dominated: false,
      official: false,
      label: 'B · gpt-oss-120b',
      costLabel: '1,0000 $',
      taskLabel: '0,0 %',
    },
    {
      profile: 'haiku',
      system: 'A',
      costUsd: 10,
      taskRate: 0.5,
      dominated: false,
      official: true,
      label: 'A · Claude Haiku 5.5',
      costLabel: '10,0000 $',
      taskLabel: '50,0 %',
    },
    {
      profile: 'opus',
      system: 'A',
      costUsd: 100,
      taskRate: 1,
      dominated: false,
      official: false,
      label: 'A · Claude Opus 5.5',
      costLabel: '100,0000 $',
      taskLabel: '100,0 %',
    },
  ]

  const layout = paretoLayout(sample, {
    width: 500,
    height: 300,
    padding: { top: 20, right: 30, bottom: 40, left: 50 },
  })
  assert.equal(layout.points.length, 3)
  assert.equal(layout.points[0]!.x, 50)
  assert.equal(layout.points[0]!.y, 260)
  assert.equal(layout.points[1]!.x, 260)
  assert.equal(layout.points[1]!.y, 140)
  assert.equal(layout.points[2]!.x, 470)
  assert.equal(layout.points[2]!.y, 20)

  assert.deepEqual(
    layout.yTicks.map((tick) => tick.value),
    [0, 0.25, 0.5, 0.75, 1],
  )
  assert.deepEqual(
    layout.yTicks.map((tick) => tick.label),
    ['0 %', '25 %', '50 %', '75 %', '100 %'],
  )
  assert.equal(layout.yTicks[0]!.pos, 260)
  assert.equal(layout.yTicks[4]!.pos, 20)
  // Marcas del eje X en potencias de 10 dentro del rango (escala logarítmica).
  assert.deepEqual(
    layout.xTicks.map((tick) => tick.value),
    [1, 10, 100],
  )
  assert.deepEqual(
    layout.xTicks.map((tick) => tick.pos),
    [50, 260, 470],
  )
  assert.ok(layout.xTicks.length >= 2)
  assert.ok(layout.xTicks.every((tick) => Number.isFinite(tick.pos) && tick.label.length > 0))
})

test('CA-2 (T6.11): paretoLayout maneja costes iguales y lista vacía sin NaN', () => {
  const equalCosts: ParetoPoint[] = [
    {
      profile: 'haiku',
      system: 'A',
      costUsd: 2.5,
      taskRate: 0.8,
      dominated: false,
      official: true,
      label: 'A · Claude Haiku 5.5',
      costLabel: '2,5000 $',
      taskLabel: '80,0 %',
    },
    {
      profile: 'haiku',
      system: 'C',
      costUsd: 2.5,
      taskRate: 0.4,
      dominated: true,
      official: true,
      label: 'C · Claude Haiku 5.5',
      costLabel: '2,5000 $',
      taskLabel: '40,0 %',
    },
  ]
  const centered = paretoLayout(equalCosts, { width: 400, height: 200, padding: 20 })
  assert.equal(centered.points.length, 2)
  assert.equal(centered.points[0]!.x, 200)
  assert.equal(centered.points[1]!.x, 200)

  const empty = paretoLayout([], { width: 400, height: 200, padding: 20 })
  assert.deepEqual(empty.points, [])
  assert.deepEqual(empty.xTicks, [])
})

test('CA-3 (T6.11): buildDecisionCards devuelve R1, R2 y R3 con tono explícito e IC95 en pp', () => {
  const data = loadBenchmarkData()
  const cards = buildDecisionCards(data)
  assert.deepEqual(
    cards.map((card) => card.ruleId),
    ['R1', 'R2', 'R3'],
  )
  assert.equal(cards[0]!.verdict, 'A compensa')
  assert.equal(cards[0]!.ciFormatted, '+30,0 pp [+17,1; +42,9]')
  assert.equal(cards[0]!.tone, 'positive')

  assert.equal(cards[1]!.verdict, 'no se demuestra la no inferioridad de A')
  assert.equal(cards[1]!.ciFormatted, '+1,4 pp [−10,0; +12,9]')
  assert.equal(cards[1]!.tone, 'neutral')

  assert.equal(cards[2]!.verdict, 'no concluyente')
  assert.equal(cards[2]!.ciFormatted, '−10,0 pp [−23,3; +3,3]')
  assert.equal(cards[2]!.tone, 'neutral')
})

test('CA-3 (T6.11): buildDecisionCards asigna neutral a un veredicto desconocido y negative a veredicto negativo', () => {
  const raw = loadBenchmarkRaw()
  const r1 = raw.r1 as Record<string, { decision: { verdict: string } }>
  r1.haiku!.decision.verdict = 'veredicto_desconocido_a_proposito'
  const r3 = raw.r3 as { verdict: string }
  r3.verdict = 'refutada'

  const parsed = parseBenchmark(raw)
  assert.equal(parsed.ok, true)
  if (!parsed.ok) return

  const cards = buildDecisionCards(parsed.data)
  assert.equal(cards.length, 3)
  assert.equal(cards[0]!.verdict, 'veredicto_desconocido_a_proposito')
  assert.equal(cards[0]!.tone, 'neutral')
  assert.equal(cards[2]!.verdict, 'refutada')
  assert.equal(cards[2]!.tone, 'negative')
})

test('CA-3 (T6.12): buildTestBars devuelve A, B y C del perfil oficial con valores del JSON y referencia C', () => {
  const data = loadBenchmarkData()
  const officialMain = data.main[data.official_profile]!
  const result = buildTestBars(data)

  assert.deepEqual(
    result.bars.map((bar) => bar.system),
    ['A', 'B', 'C'],
  )
  assert.equal(result.bars[0]!.taskRate, officialMain.A!.task_rate)
  assert.equal(result.bars[0]!.taskLabel, '77,1 %')
  assert.equal(result.bars[0]!.factualErrorLabel, '0,0 %')
  assert.equal(result.bars[0]!.factualTone, 'verified')
  assert.equal(result.bars[0]!.costLabel, '0,0076 $')

  assert.equal(result.bars[1]!.taskRate, officialMain.B!.task_rate)
  assert.equal(result.bars[1]!.taskLabel, '75,7 %')
  assert.equal(result.bars[1]!.factualErrorLabel, '6,6 %')
  assert.equal(result.bars[1]!.factualTone, 'caution')
  assert.equal(result.bars[1]!.costLabel, '0,0150 $')

  assert.equal(result.bars[2]!.taskRate, officialMain.C!.task_rate)
  assert.equal(result.bars[2]!.taskLabel, '47,1 %')
  assert.equal(result.bars[2]!.factualErrorLabel, '0,0 %')
  assert.equal(result.bars[2]!.factualTone, 'verified')
  assert.equal(result.bars[2]!.costLabel, '0,0027 $')

  assert.deepEqual(result.reference, {
    system: 'C',
    taskRate: officialMain.C!.task_rate,
    label: '47,1 %',
  })
})

test('CA-3 (T6.12): buildTestBars maneja factual_error_rate null y ausencia de C', () => {
  const data = loadBenchmarkData()
  const copyNull = structuredClone(data)
  copyNull.main[copyNull.official_profile]!.B!.factual_error_rate = null
  const resNull = buildTestBars(copyNull)
  assert.equal(resNull.bars[1]!.factualTone, 'none')
  assert.equal(resNull.bars[1]!.factualErrorLabel, '—')

  const copyNoC = structuredClone(data)
  delete copyNoC.main[copyNoC.official_profile]!.C
  const resNoC = buildTestBars(copyNoC)
  assert.deepEqual(
    resNoC.bars.map((bar) => bar.system),
    ['A', 'B'],
  )
  assert.equal(resNoC.reference, null)
})

test('CA-5 (T6.12): buildKpiStrip deja context vacío si falta B o C de referencia', () => {
  const data = loadBenchmarkData()
  const copyNoB = structuredClone(data)
  delete copyNoB.main[copyNoB.official_profile]!.B
  const kpis = buildKpiStrip(copyNoB)
  const factualKpi = kpis.find((kpi) => kpi.id === 'factual_error_a')
  if (!factualKpi) throw new Error('Falta factual_error_a')
  assert.equal(factualKpi.context, '')
})

function makePositionedPoint(
  x: number,
  y: number,
  dominated: boolean,
): PositionedParetoPoint {
  return {
    profile: 'haiku',
    system: 'A',
    costUsd: 1,
    taskRate: 0.5,
    dominated,
    official: true,
    label: 'A · Claude Haiku 5.5',
    costLabel: '1,0000 $',
    taskLabel: '50,0 %',
    x,
    y,
  }
}

test('CA-6 (T6.12): paretoFrontierPath excluye dominados, ordena por x (desempate y) y cierra en baselineY', () => {
  const points: PositionedParetoPoint[] = [
    makePositionedPoint(300, 40, false),
    makePositionedPoint(150, 120, true), // dominado intercalado: no entra
    makePositionedPoint(50, 150, false),
    makePositionedPoint(150, 80, false),
    makePositionedPoint(150, 60, false), // mismo x=150, menor y primero
  ]
  const path = paretoFrontierPath(points, 200)
  assert.equal(
    path,
    'M 50.00 200.00 L 50.00 150.00 L 150.00 60.00 L 150.00 80.00 L 300.00 40.00 L 300.00 200.00 Z',
  )
})

test('CA-6 (T6.12): paretoFrontierPath devuelve null con menos de 2 puntos no dominados', () => {
  const single = [
    makePositionedPoint(50, 100, false),
    makePositionedPoint(120, 140, true),
    makePositionedPoint(200, 160, true),
  ]
  assert.equal(paretoFrontierPath(single, 200), null)
  assert.equal(paretoFrontierPath([], 200), null)
})

test('CA-3 (T6.13): detailsSummary lee n del test, n de la frontera y el número de declaraciones del JSON', () => {
  const data = loadBenchmarkData()
  assert.equal(detailsSummary(data), 'test n = 70, frontera n = 30 y 6 declaraciones')
  const variant: BenchmarkData = {
    ...data,
    main: { haiku: { A: { ...data.main.haiku.A!, n: 12 } } },
    frontier: { opus: { A: { ...data.frontier.opus.A!, n: 5 } } },
    declarations: data.declarations.slice(0, 1),
  }
  assert.equal(detailsSummary(variant), 'test n = 12, frontera n = 5 y 1 declaración')
})

test('CA-3 (T6.13): detailsSummary omite la frontera si no hay datos de frontera', () => {
  const data = loadBenchmarkData()
  assert.equal(detailsSummary({ ...data, frontier: {}, declarations: [] }), 'test n = 70 y 0 declaraciones')
})
