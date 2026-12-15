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

const MINUS = '\u2212'
const PERCENT_BASES = new Set(['ctr', 'cvr'])
const ONE_DECIMAL_PERCENT_BASES = new Set(['tracking_ratio', 'budget_share'])

function roundScaled(value: number, decimals: number, powerOfTen = 0): bigint {
  if (!Number.isFinite(value) || value === 0) return 0n
  const [coefficient = '0', exponentText] = Math.abs(value).toString().toLowerCase().split('e')
  const [integerPart = '0', fractionPart = ''] = coefficient.split('.')
  const digits = BigInt(`${integerPart}${fractionPart}`)
  const exponent = exponentText ? Number(exponentText) : 0
  const shift = fractionPart.length - exponent - powerOfTen - decimals
  let rounded: bigint
  if (shift <= 0) {
    rounded = digits * (10n ** BigInt(-shift))
  } else {
    const divisor = 10n ** BigInt(shift)
    const quotient = digits / divisor
    const remainder = digits % divisor
    rounded = quotient + (remainder * 2n >= divisor ? 1n : 0n)
  }
  return value < 0 ? -rounded : rounded
}

function formatScaled(scaled: bigint, decimals: number): string {
  const absolute = scaled < 0n ? -scaled : scaled
  const raw = absolute.toString().padStart(decimals + 1, '0')
  const integerPart = decimals > 0 ? raw.slice(0, -decimals) : raw
  const fractionPart = decimals > 0 ? raw.slice(-decimals) : ''
  const groupedInteger = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0 }).format(BigInt(integerPart || '0'))
  return decimals > 0 ? `${groupedInteger},${fractionPart}` : groupedInteger
}

function signed(scaled: bigint, decimals: number, suffix: string, explicit: boolean): string {
  const sign = scaled < 0n ? MINUS : scaled > 0n && explicit ? '+' : ''
  return `${sign}${formatScaled(scaled, decimals)}${suffix}`
}

export function formatEsNumber(
  value: number,
  decimals: number,
  options: { powerOfTen?: number; suffix?: string; explicitSign?: boolean } = {},
): string {
  const { powerOfTen = 0, suffix = '', explicitSign = false } = options
  return signed(roundScaled(value, decimals, powerOfTen), decimals, suffix, explicitSign)
}

export function formatEvidence(evidence: Evidence): string {
  const [base, derivation = ''] = evidence.metric.split('.', 2)
  const explicit = derivation === 'delta_abs' || derivation.startsWith('contrib_')
  const value = evidence.value

  if (derivation === 'delta_pct') {
    return signed(roundScaled(value, 1, 2), 1, ' %', true)
  }
  if (derivation === 'share' || ONE_DECIMAL_PERCENT_BASES.has(base ?? '')) {
    return signed(roundScaled(value, 1, 2), 1, ' %', false)
  }
  if (PERCENT_BASES.has(base ?? '')) {
    if (explicit) {
      return signed(roundScaled(value, 2, 2), 2, ' pp', true)
    }
    return signed(roundScaled(value, 2, 2), 2, ' %', false)
  }
  if (evidence.unit === 'hour') {
    const roundedHour = roundScaled(value, 0)
    const hourSign = roundedHour < 0n ? '-' : ''
    const hour = (roundedHour < 0n ? -roundedHour : roundedHour).toString().padStart(2, '0')
    return `${hourSign}${hour}:00`
  }
  if (evidence.unit === 'EUR') {
    return signed(roundScaled(value, 2), 2, ' €', explicit)
  }
  if (evidence.unit === 'count') {
    return signed(roundScaled(value, 0), 0, '', explicit)
  }
  return signed(roundScaled(value, 2), 2, '', explicit)
}

export function evidenceLabel(response: AskResponse, evidenceId: string): string {
  const segment = response.segments?.flat().find((item) => item.evidence_id === evidenceId)
  if (segment) return segment.text
  const evidence = response.evidences.find((item) => item.evidence_id === evidenceId)
  return evidence ? formatEvidence(evidence) : ''
}
