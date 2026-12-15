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

export interface BenchmarkData {
  official_profile: BenchmarkProfile
  main: Record<string, Partial<Record<BenchmarkSystem, BenchmarkMetrics>>>
  frontier: Record<string, Partial<Record<BenchmarkSystem, BenchmarkMetrics>>>
  r1: Record<string, R1Entry>
  r2: Record<string, R2Entry>
  r3: R3Entry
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

export function parseBenchmark(_raw: unknown): ParseBenchmarkResult {
  return { ok: false, error: 'Sin implementar' }
}

export function buildMainRows(_data: BenchmarkData): MainBenchmarkRow[] {
  return []
}

export function buildRuleRows(_data: BenchmarkData): RuleBenchmarkRow[] {
  return []
}

export function buildFrontierRows(_data: BenchmarkData): FrontierBenchmarkRow[] {
  return []
}

export function buildDeclarationItems(_data: BenchmarkData): BenchmarkDeclaration[] {
  return []
}
