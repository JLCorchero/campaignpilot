import type { AskResponse } from './types'
import { getStatusLabel } from './format.ts'

export interface AuditStampItem {
  label: string
  value: string
}

/** Sello de auditoría: resume el estado y los registros recibidos sin inferir cifras. */
export function auditStamp(response: AskResponse): AuditStampItem[] {
  return [
    { label: 'Estado', value: getStatusLabel(response.status) },
    { label: 'Evidencias en el libro', value: String(response.evidences.length) },
    { label: 'Pasos de traza', value: String(response.trace.length) },
    { label: 'Modo', value: response.mode === 'precomputed' ? 'Precalculado' : 'En vivo' },
  ]
}
