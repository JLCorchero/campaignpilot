import type { AskResponse } from './types'

export interface AuditStampItem {
  label: string
  value: string
}

/** Sello de auditoría: solo conteos y estados que ya trae la respuesta, sin aritmética sobre cifras. */
export function auditStamp(_response: AskResponse): AuditStampItem[] {
  return []
}
