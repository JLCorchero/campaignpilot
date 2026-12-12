const STRATUM_LABELS: Record<string, string> = {
  simple: 'Causa única',
  healthy: 'Semana sana',
  confounded: 'Causas mezcladas',
  adversarial: 'Inyección de instrucciones',
  edge: 'Caso límite',
  open: 'Pregunta abierta',
}

export function stratumLabel(stratum: string): string {
  return STRATUM_LABELS[stratum] ?? stratum
}
