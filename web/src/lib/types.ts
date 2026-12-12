export type AskMode = 'precomputed' | 'live'

export type AnswerStatus =
  | 'answered'
  | 'no_anomaly'
  | 'insufficient_data'
  | 'out_of_scope'

export interface Scenario {
  scenario_id: string
  question: string
  stratum: string
}

export interface Evidence {
  evidence_id: string
  metric: string
  entity: string
  period: string
  value: number
  unit: string
}

export interface Segment {
  text: string
  evidence_id: string | null
}

export interface TraceStep {
  step: number
  kind: string
  tool: string | null
  args: unknown
  latency_ms: number | null
  tokens_in: number | null
  tokens_out: number | null
  verdict: string | null
  model: string | null
  provider: string | null
  error_type: string | null
  http_status: number | null
}

export interface AskResponse {
  scenario_id: string
  mode: AskMode
  status: AnswerStatus
  text_lines: string[]
  segments?: Segment[][]
  actions: string[]
  evidences: Evidence[]
  trace: TraceStep[]
  degraded_reason: string | null
}

export interface AskRequest {
  scenario_id: string
  question: string
  mode: AskMode
}

export interface HealthResponse {
  status: 'ok'
}
