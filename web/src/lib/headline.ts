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
  void response
  return null
}
