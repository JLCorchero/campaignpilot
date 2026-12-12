import type { AskResponse } from './types'

export interface JourneyToolStep {
  tool: string
  argsSummary: string
  verdict: string | null
  error: string | null
  latencyLabel: string
}

export interface JourneyVerifierAttempt {
  verdict: string | null
  retried: boolean
  latencyLabel: string
}

export interface Journey {
  question: { latencyLabel: string }
  tools: JourneyToolStep[]
  evidence: { evidenceIds: string[]; latencyLabel: string }
  verifier: JourneyVerifierAttempt[]
  answer: {
    status: AskResponse['status']
    degradedReason: string | null
    actionCount: number
    latencyLabel: string
  }
}

export function buildJourney(_response: AskResponse): Journey {
  return {
    question: { latencyLabel: '' },
    tools: [],
    evidence: { evidenceIds: [], latencyLabel: '' },
    verifier: [],
    answer: {
      status: 'insufficient_data',
      degradedReason: null,
      actionCount: 0,
      latencyLabel: '',
    },
  }
}
