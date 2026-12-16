import { buildEvidenceCards } from './evidenceCards.ts'
import type { AskResponse } from './types.ts'

export interface Headline {
  metric: string
  entity: string
  referenceEvidenceId: string
  currentEvidenceId: string
  deltaEvidenceIds: string[]
}

/** Selecciona la pareja o waterfall protagonista de la respuesta para el gráfico principal. */
export function selectHeadline(response: AskResponse): Headline | null {
  const cards = buildEvidenceCards(response)
  const candidates: Headline[] = []

  for (const card of cards) {
    if (card.type === 'pair') {
      candidates.push({
        metric: card.metric,
        entity: card.entity,
        referenceEvidenceId: card.referenceEvidenceId,
        currentEvidenceId: card.currentEvidenceId,
        deltaEvidenceIds: card.deltaEvidenceIds,
      })
    } else if (card.type === 'waterfall') {
      const current = response.evidences.find((e) => e.evidence_id === card.currentEvidenceId)
      const reference = response.evidences.find((e) => e.evidence_id === card.referenceEvidenceId)
      const source = current ?? reference
      if (!source) continue
      candidates.push({
        metric: source.metric,
        entity: source.entity,
        referenceEvidenceId: card.referenceEvidenceId,
        currentEvidenceId: card.currentEvidenceId,
        deltaEvidenceIds: card.deltaEvidenceIds,
      })
    }
  }

  if (candidates.length === 0) return null

  const firstSeen = new Map<string, number>()
  let position = 0
  for (const line of response.segments ?? []) {
    for (const segment of line) {
      if (segment.evidence_id && !firstSeen.has(segment.evidence_id)) {
        firstSeen.set(segment.evidence_id, position)
      }
      position += 1
    }
  }

  let best = candidates[0]!
  let bestRank = Number.POSITIVE_INFINITY
  for (const candidate of candidates) {
    const refPos = firstSeen.get(candidate.referenceEvidenceId) ?? Number.POSITIVE_INFINITY
    const curPos = firstSeen.get(candidate.currentEvidenceId) ?? Number.POSITIVE_INFINITY
    const rank = Math.min(refPos, curPos)
    if (rank < bestRank) {
      bestRank = rank
      best = candidate
    }
  }

  return best
}
