import { formatTraceValue } from './format.ts'
import type { AskResponse } from './types'

export interface JourneyToolStep {
  tool: string
  argsSummary: string
  verdict: string | null
  error: string | null
  latencyLabel: string | null
}

export interface JourneyVerifierAttempt {
  verdict: string | null
  retried: boolean
  latencyLabel: string | null
}

export interface Journey {
  question: { latencyLabel: string | null }
  tools: JourneyToolStep[]
  evidence: { evidenceIds: string[]; latencyLabel: string | null }
  verifier: JourneyVerifierAttempt[]
  answer: {
    status: AskResponse['status']
    degradedReason: string | null
    actionCount: number
    latencyLabel: string | null
  }
}

function latencyLabel(response: AskResponse, milliseconds: number | null | undefined): string | null {
  if (response.mode === 'precomputed') return 'caché'
  return `${Math.round(milliseconds ?? 0)} ms`
}

export function buildJourney(response: AskResponse): Journey {
  const toolTrace = response.trace.filter((step) => step.kind === 'tool')
  const synthesisTrace = response.trace.filter((step) => step.kind === 'synthesis')
  const toolLatency = toolTrace.reduce((sum, step) => sum + (step.latency_ms ?? 0), 0)
  const firstLatency = response.trace[0]?.latency_ms ?? 0
  const finalSynthesisLatency = synthesisTrace.at(-1)?.latency_ms ?? 0

  return {
    question: { latencyLabel: latencyLabel(response, firstLatency) },
    tools: toolTrace.map((step) => ({
      tool: step.tool ?? 'herramienta sin nombre',
      argsSummary: formatTraceValue(step.args),
      verdict: step.verdict,
      error: step.error_type ?? (step.verdict === 'error' || (step.http_status !== null && step.http_status >= 400)
        ? step.verdict ?? `HTTP ${step.http_status}`
        : null),
      latencyLabel: latencyLabel(response, step.latency_ms),
    })),
    evidence: {
      evidenceIds: response.evidences.map((evidence) => evidence.evidence_id),
      latencyLabel: latencyLabel(response, toolLatency),
    },
    verifier: synthesisTrace.map((step, index) => ({
      verdict: step.verdict,
      retried: index > 0,
      latencyLabel: latencyLabel(response, step.latency_ms),
    })),
    answer: {
      status: response.status,
      degradedReason: response.degraded_reason,
      actionCount: response.actions.length,
      latencyLabel: latencyLabel(response, finalSynthesisLatency),
    },
  }
}
