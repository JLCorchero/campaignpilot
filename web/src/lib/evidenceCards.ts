import type { AskResponse } from './types'

export type EvidenceCard =
  | {
      type: 'pair'
      metric: string
      entity: string
      referenceEvidenceId: string
      currentEvidenceId: string
      deltaEvidenceIds: string[]
    }
  | { type: 'counts'; firstEvidenceId: string; secondEvidenceId: string }
  | {
      type: 'kpi'
      metric: string
      entity: string
      valueEvidenceId: string
      badgeEvidenceIds: string[]
    }
  | { type: 'deltas'; evidenceIds: string[] }
  | { type: 'contribution'; evidenceId: string }
  | {
      type: 'waterfall'
      referenceEvidenceId: string
      contributionEvidenceIds: string[]
      currentEvidenceId: string
    }

export function buildEvidenceCards(_response: AskResponse): EvidenceCard[] {
  return []
}
