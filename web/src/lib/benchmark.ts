import { formatEsNumber } from './format.ts'

export type BenchmarkSystem = 'A' | 'B' | 'C'
export type BenchmarkProfile = 'haiku' | 'gpt_oss' | 'opus'

export interface BenchmarkMetrics {
  n: number
  task_rate: number
  factual_error_rate: number | null
  cost_per_solved: number | null
}

export interface ConfidenceInterval {
  diff: number
  lo: number
  hi: number
  n: number
}

export interface R1Entry {
  decision: { verdict: string }
  overall_ci: ConfidenceInterval
}

export interface R2Entry {
  verdict: string
  ci: ConfidenceInterval
  b_factual_error_rate: number | null
}

export interface R3Entry {
  verdict: string
  ci: ConfidenceInterval
  advertencia?: string
}

export interface BenchmarkDeclaration {
  id: string
  kind: string
  applies_to: string[]
  text: string
}

export interface ParetoEntry {
  profile: BenchmarkProfile
  system: BenchmarkSystem
  cost_usd: number
  task_rate: number
  dominated: boolean
}

export interface ParetoPoint {
  profile: BenchmarkProfile
  system: BenchmarkSystem
  costUsd: number
  taskRate: number
  dominated: boolean
  official: boolean
  label: string
  costLabel: string
  taskLabel: string
}

export interface ParetoPadding {
  top: number
  right: number
  bottom: number
  left: number
}

export interface ParetoBox {
  width: number
  height: number
  padding: number | ParetoPadding
}

export interface PositionedParetoPoint extends ParetoPoint {
  x: number
  y: number
}

export interface ParetoTick {
  value: number
  label: string
  pos: number
}

export interface ParetoLayout {
  points: PositionedParetoPoint[]
  xTicks: ParetoTick[]
  yTicks: ParetoTick[]
}

export type DecisionTone = 'positive' | 'negative' | 'neutral'

export interface DecisionCard {
  ruleId: 'R1' | 'R2' | 'R3'
  title: string
  verdict: string
  ciFormatted: string
  tone: DecisionTone
  note?: string
}

export interface BenchmarkData {
  official_profile: BenchmarkProfile
  main: Record<string, Partial<Record<BenchmarkSystem, BenchmarkMetrics>>>
  frontier: Record<string, Partial<Record<BenchmarkSystem, BenchmarkMetrics>>>
  r1: Record<string, R1Entry>
  r2: Record<string, R2Entry>
  r3: R3Entry
  pareto: ParetoEntry[]
  declarations: BenchmarkDeclaration[]
}

export type ParseBenchmarkResult =
  | { ok: true; data: BenchmarkData }
  | { ok: false; error: string }

export interface MainBenchmarkRow {
  profile: string
  profileLabel: string
  isOfficial: boolean
  n: number
  system: BenchmarkSystem
  taskRate: string
  factualErrorRate: string
  costPerSolved: string
}

export interface RuleBenchmarkRow {
  ruleId: 'R1' | 'R2' | 'R3'
  title: string
  verdict: string
  diffFormatted: string
  ciFormatted: string
  note?: string
}

export interface FrontierBenchmarkRow {
  profile: string
  profileLabel: string
  system: BenchmarkSystem
  n: number
  taskRate: string
  factualErrorRate: string
  costPerSolved: string
}

const VALID_PROFILES = new Set<BenchmarkProfile>(['haiku', 'gpt_oss', 'opus'])
const VALID_SYSTEMS: readonly BenchmarkSystem[] = ['A', 'B', 'C']
const VALID_SYSTEM_SET = new Set<string>(VALID_SYSTEMS)
const PROFILE_ORDER: readonly BenchmarkProfile[] = ['haiku', 'gpt_oss', 'opus']
const FRONTIER_ORDER: readonly BenchmarkProfile[] = ['opus', 'haiku']

const PROFILE_LABELS: Record<string, string> = {
  haiku: 'Claude Haiku 5.5',
  gpt_oss: 'gpt-oss-120b',
  opus: 'Claude Opus 5.5',
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0
}

function parseNullableFiniteNumber(value: unknown): number | null | undefined {
  if (value === null) return null
  if (isFiniteNumber(value)) return value
  return undefined
}

function parseMetrics(raw: unknown): BenchmarkMetrics | null {
  if (!isRecord(raw)) return null
  if (!isFiniteNumber(raw.n) || !Number.isInteger(raw.n) || raw.n < 0) return null
  if (!isFiniteNumber(raw.task_rate)) return null
  const factualErrorRate = parseNullableFiniteNumber(raw.factual_error_rate)
  if (factualErrorRate === undefined) return null
  const costPerSolved = parseNullableFiniteNumber(raw.cost_per_solved)
  if (costPerSolved === undefined) return null
  return {
    n: raw.n,
    task_rate: raw.task_rate,
    factual_error_rate: factualErrorRate,
    cost_per_solved: costPerSolved,
  }
}

function parseProfileSystems(
  raw: unknown,
  sectionName: string,
): Record<string, Partial<Record<BenchmarkSystem, BenchmarkMetrics>>> | string {
  if (!isRecord(raw)) return `La sección "${sectionName}" debe ser un objeto.`
  const profileKeys = Object.keys(raw)
  if (profileKeys.length === 0) return `La sección "${sectionName}" no puede estar vacía.`

  const result: Record<string, Partial<Record<BenchmarkSystem, BenchmarkMetrics>>> = {}
  for (const profile of profileKeys) {
    const systemsRaw = raw[profile]
    if (!isRecord(systemsRaw)) {
      return `El perfil "${profile}" en "${sectionName}" debe ser un objeto.`
    }
    const systemKeys = Object.keys(systemsRaw)
    if (systemKeys.length === 0) {
      return `El perfil "${profile}" en "${sectionName}" no tiene sistemas.`
    }
    const parsedSystems: Partial<Record<BenchmarkSystem, BenchmarkMetrics>> = {}
    for (const system of systemKeys) {
      if (!VALID_SYSTEM_SET.has(system)) {
        return `Sistema no válido "${system}" en "${sectionName}.${profile}".`
      }
      const metrics = parseMetrics(systemsRaw[system])
      if (!metrics) {
        return `Métricas no válidas en "${sectionName}.${profile}.${system}".`
      }
      parsedSystems[system as BenchmarkSystem] = metrics
    }
    result[profile] = parsedSystems
  }
  return result
}

function parseConfidenceInterval(raw: unknown): ConfidenceInterval | null {
  if (!isRecord(raw)) return null
  if (
    !isFiniteNumber(raw.diff)
    || !isFiniteNumber(raw.lo)
    || !isFiniteNumber(raw.hi)
    || !isFiniteNumber(raw.n)
  ) {
    return null
  }
  return { diff: raw.diff, lo: raw.lo, hi: raw.hi, n: raw.n }
}

function parseR1(raw: unknown): Record<string, R1Entry> | string {
  if (!isRecord(raw) || Object.keys(raw).length === 0) {
    return 'La sección "r1" debe ser un objeto no vacío.'
  }
  const result: Record<string, R1Entry> = {}
  for (const [profile, entry] of Object.entries(raw)) {
    if (!isRecord(entry) || !isRecord(entry.decision) || !isNonEmptyString(entry.decision.verdict)) {
      return `Veredicto R1 no válido para "${profile}".`
    }
    const overallCi = parseConfidenceInterval(entry.overall_ci)
    if (!overallCi) return `IC95 R1 no válido para "${profile}".`
    result[profile] = {
      decision: { verdict: entry.decision.verdict },
      overall_ci: overallCi,
    }
  }
  return result
}

function parseR2(raw: unknown): Record<string, R2Entry> | string {
  if (!isRecord(raw) || Object.keys(raw).length === 0) {
    return 'La sección "r2" debe ser un objeto no vacío.'
  }
  const result: Record<string, R2Entry> = {}
  for (const [profile, entry] of Object.entries(raw)) {
    if (!isRecord(entry) || !isNonEmptyString(entry.verdict)) {
      return `Veredicto R2 no válido para "${profile}".`
    }
    const ci = parseConfidenceInterval(entry.ci)
    if (!ci) return `IC95 R2 no válido para "${profile}".`
    const bFactualErrorRate = parseNullableFiniteNumber(entry.b_factual_error_rate)
    if (bFactualErrorRate === undefined) {
      return `Error fáctico R2 no válido para "${profile}".`
    }
    result[profile] = {
      verdict: entry.verdict,
      ci,
      b_factual_error_rate: bFactualErrorRate,
    }
  }
  return result
}

function parseR3(raw: unknown): R3Entry | string {
  if (!isRecord(raw) || !isNonEmptyString(raw.verdict)) {
    return 'La sección "r3" debe incluir un veredicto válido.'
  }
  const ci = parseConfidenceInterval(raw.ci)
  if (!ci) return 'IC95 no válido en "r3".'
  if (raw.advertencia !== undefined && typeof raw.advertencia !== 'string') {
    return 'La advertencia de "r3" debe ser texto.'
  }
  return {
    verdict: raw.verdict,
    ci,
    ...(raw.advertencia !== undefined ? { advertencia: raw.advertencia } : {}),
  }
}

function parseDeclarations(raw: unknown): BenchmarkDeclaration[] | string {
  if (!Array.isArray(raw)) return 'La sección "declarations" debe ser una lista.'
  const result: BenchmarkDeclaration[] = []
  for (let index = 0; index < raw.length; index += 1) {
    const item = raw[index]
    if (!isRecord(item)) return `La declaración #${index + 1} debe ser un objeto.`
    if (!isNonEmptyString(item.id) || !isNonEmptyString(item.kind) || !isNonEmptyString(item.text)) {
      return `La declaración #${index + 1} requiere id, kind y text no vacíos.`
    }
    if (!Array.isArray(item.applies_to) || !item.applies_to.every((entry) => typeof entry === 'string')) {
      return `La declaración "${item.id}" requiere applies_to como lista de textos.`
    }
    result.push({
      id: item.id,
      kind: item.kind,
      applies_to: item.applies_to.slice(),
      text: item.text,
    })
  }
  return result
}

export function parseBenchmark(raw: unknown): ParseBenchmarkResult {
  if (!isRecord(raw)) {
    return { ok: false, error: 'El JSON del benchmark debe ser un objeto.' }
  }
  if (typeof raw.official_profile !== 'string' || !VALID_PROFILES.has(raw.official_profile as BenchmarkProfile)) {
    return { ok: false, error: 'Falta un official_profile válido (haiku, gpt_oss u opus).' }
  }

  const main = parseProfileSystems(raw.main, 'main')
  if (typeof main === 'string') return { ok: false, error: main }

  const frontier = parseProfileSystems(raw.frontier, 'frontier')
  if (typeof frontier === 'string') return { ok: false, error: frontier }

  const r1 = parseR1(raw.r1)
  if (typeof r1 === 'string') return { ok: false, error: r1 }

  const r2 = parseR2(raw.r2)
  if (typeof r2 === 'string') return { ok: false, error: r2 }

  const r3 = parseR3(raw.r3)
  if (typeof r3 === 'string') return { ok: false, error: r3 }

  const declarations = parseDeclarations(raw.declarations)
  if (typeof declarations === 'string') return { ok: false, error: declarations }

  return {
    ok: true,
    data: {
      official_profile: raw.official_profile as BenchmarkProfile,
      main,
      frontier,
      r1,
      r2,
      r3,
      pareto: [],
      declarations,
    },
  }
}

function formatPercent(value: number): string {
  return formatEsNumber(value, 1, { powerOfTen: 2, suffix: ' %' })
}

function formatNullablePercent(value: number | null): string {
  if (value === null) return '—'
  return formatPercent(value)
}

function formatNullableCostUsd(value: number | null): string {
  if (value === null) return '—'
  return formatEsNumber(value, 4, { suffix: ' $' })
}

function formatSignedPp(value: number): string {
  return formatEsNumber(value, 1, { powerOfTen: 2, suffix: ' pp', explicitSign: true })
}

function formatCiPp(ci: ConfidenceInterval): string {
  const lo = formatEsNumber(ci.lo, 1, { powerOfTen: 2, explicitSign: true })
  const hi = formatEsNumber(ci.hi, 1, { powerOfTen: 2, explicitSign: true })
  return `[${lo}; ${hi}] pp`
}

function orderedProfiles(keys: string[], officialProfile?: string): string[] {
  const remaining = keys.filter((key) => key !== officialProfile)
  const orderedRemaining = [
    ...PROFILE_ORDER.filter((profile) => remaining.includes(profile)),
    ...remaining.filter((profile) => !PROFILE_ORDER.includes(profile as BenchmarkProfile)).sort(),
  ]
  return officialProfile && keys.includes(officialProfile)
    ? [officialProfile, ...orderedRemaining]
    : orderedRemaining
}

export function buildMainRows(data: BenchmarkData): MainBenchmarkRow[] {
  const rows: MainBenchmarkRow[] = []
  const profiles = orderedProfiles(Object.keys(data.main), data.official_profile)

  for (const profile of profiles) {
    const systems = data.main[profile]
    if (!systems) continue
    for (const system of VALID_SYSTEMS) {
      const metrics = systems[system]
      if (!metrics) continue
      rows.push({
        profile,
        profileLabel: PROFILE_LABELS[profile] ?? profile,
        isOfficial: profile === data.official_profile,
        n: metrics.n,
        system,
        taskRate: formatPercent(metrics.task_rate),
        factualErrorRate: formatNullablePercent(metrics.factual_error_rate),
        costPerSolved: formatNullableCostUsd(metrics.cost_per_solved),
      })
    }
  }
  return rows
}

export function buildRuleRows(data: BenchmarkData): RuleBenchmarkRow[] {
  const officialProfile = data.official_profile
  const r1Entry = data.r1[officialProfile] ?? Object.values(data.r1)[0]
  const r2Entry = data.r2[officialProfile] ?? Object.values(data.r2)[0]
  const rows: RuleBenchmarkRow[] = []

  if (r1Entry) {
    rows.push({
      ruleId: 'R1',
      title: `R1 · A frente a C (${PROFILE_LABELS[officialProfile] ?? officialProfile})`,
      verdict: r1Entry.decision.verdict,
      diffFormatted: formatSignedPp(r1Entry.overall_ci.diff),
      ciFormatted: formatCiPp(r1Entry.overall_ci),
    })
  }
  if (r2Entry) {
    rows.push({
      ruleId: 'R2',
      title: `R2 · A frente a B (${PROFILE_LABELS[officialProfile] ?? officialProfile})`,
      verdict: r2Entry.verdict,
      diffFormatted: formatSignedPp(r2Entry.ci.diff),
      ciFormatted: formatCiPp(r2Entry.ci),
      ...(r2Entry.b_factual_error_rate !== null
        ? { note: `Error fáctico de B: ${formatPercent(r2Entry.b_factual_error_rate)}` }
        : {}),
    })
  }
  rows.push({
    ruleId: 'R3',
    title: 'R3 · A (Claude Haiku 5.5) frente a B (Claude Opus 5.5)',
    verdict: data.r3.verdict,
    diffFormatted: formatSignedPp(data.r3.ci.diff),
    ciFormatted: formatCiPp(data.r3.ci),
    ...(data.r3.advertencia ? { note: data.r3.advertencia } : {}),
  })

  return rows
}

export function buildFrontierRows(data: BenchmarkData): FrontierBenchmarkRow[] {
  const rows: FrontierBenchmarkRow[] = []
  const keys = Object.keys(data.frontier)
  const profiles = FRONTIER_ORDER.filter((profile) => keys.includes(profile))

  for (const profile of profiles) {
    const systems = data.frontier[profile]
    if (!systems) continue
    for (const system of VALID_SYSTEMS) {
      const metrics = systems[system]
      if (!metrics) continue
      rows.push({
        profile,
        profileLabel: PROFILE_LABELS[profile] ?? profile,
        system,
        n: metrics.n,
        taskRate: formatPercent(metrics.task_rate),
        factualErrorRate: formatNullablePercent(metrics.factual_error_rate),
        costPerSolved: formatNullableCostUsd(metrics.cost_per_solved),
      })
    }
  }
  return rows
}

export function buildDeclarationItems(data: BenchmarkData): BenchmarkDeclaration[] {
  return data.declarations.slice()
}

const DECLARATION_KIND_LABELS: Record<string, string> = {
  oficial: 'Oficial',
  descriptivo: 'Descriptivo',
  distorsion: 'Distorsión',
  desglose: 'Desglose',
  version: 'Versión',
  limitacion: 'Limitación',
}

/** Etiqueta legible en español del tipo de declaración; si es desconocido, el propio valor. */
export function declarationKindLabel(kind: string): string {
  return DECLARATION_KIND_LABELS[kind] ?? kind
}

export interface BenchmarkKpi {
  id: 'task_rate_a' | 'factual_error_a' | 'r1_diff' | 'cost_a'
  label: string
  value: string
}

/** Cifras clave del perfil oficial, ya servidas por benchmark.json (solo se formatean). */
export function buildKpiStrip(data: BenchmarkData): BenchmarkKpi[] {
  const official = data.official_profile
  const label = PROFILE_LABELS[official] ?? official
  const metricsA = data.main[official]?.A
  const r1Entry = data.r1[official]
  const kpis: BenchmarkKpi[] = []
  if (metricsA) {
    kpis.push({ id: 'task_rate_a', label: `Tarea resuelta · A (${label})`, value: formatPercent(metricsA.task_rate) })
    kpis.push({ id: 'factual_error_a', label: 'Error fáctico · A', value: formatNullablePercent(metricsA.factual_error_rate) })
  }
  if (r1Entry) {
    kpis.push({ id: 'r1_diff', label: 'A frente a C (R1)', value: formatSignedPp(r1Entry.overall_ci.diff) })
  }
  if (metricsA) {
    kpis.push({ id: 'cost_a', label: 'Coste por tarea resuelta · A', value: formatNullableCostUsd(metricsA.cost_per_solved) })
  }
  return kpis
}

export function buildParetoPoints(_data: BenchmarkData): ParetoPoint[] {
  return []
}

export function paretoLayout(_points: readonly ParetoPoint[], _box: ParetoBox): ParetoLayout {
  return { points: [], xTicks: [], yTicks: [] }
}

export function buildDecisionCards(_data: BenchmarkData): DecisionCard[] {
  return []
}
