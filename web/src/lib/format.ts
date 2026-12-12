import type { AnswerStatus, Evidence } from './types'
import type { AskResponse } from './types'

const STATUS_LABELS: Record<AnswerStatus, string> = {
  answered: 'Diagnóstico',
  no_anomaly: 'Sin anomalías',
  insufficient_data: 'Datos insuficientes',
  out_of_scope: 'Fuera de alcance',
}

export function getStatusLabel(status: AnswerStatus): string {
  return STATUS_LABELS[status]
}

export function getStatusTone(status: AnswerStatus): string {
  if (status === 'answered') return 'status-positive'
  if (status === 'no_anomaly') return 'status-neutral'
  return 'status-caution'
}

export function findEvidence(
  evidences: Evidence[],
  evidenceId: string | null,
): Evidence | undefined {
  if (!evidenceId) return undefined
  return evidences.find((evidence) => evidence.evidence_id === evidenceId)
}

export function formatTraceValue(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

export function formatEvidence(_evidence: Evidence): string {
  return ''
}

export function evidenceLabel(_response: AskResponse, _evidenceId: string): string {
  return ''
}
