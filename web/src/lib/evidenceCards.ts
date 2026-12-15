import type { AskResponse, Evidence } from './types'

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
      deltaEvidenceIds: string[]
    }

function metricParts(metric: string): { base: string; derivation: string } {
  const [base = '', derivation = ''] = metric.split('.', 2)
  return { base, derivation }
}

function periodOrder(period: string): { granularity: 'week' | 'day'; rank: number } | undefined {
  const week = /^(\d{4})-W(\d{2})$/.exec(period)
  if (week) return { granularity: 'week', rank: Number(week[1]) * 100 + Number(week[2]) }
  const day = /^(\d{4})-(\d{2})-(\d{2})$/.exec(period)
  if (day) return { granularity: 'day', rank: Number(`${day[1]}${day[2]}${day[3]}`) }
  return undefined
}

function sameEntity(evidence: Evidence, entity: string): boolean {
  return evidence.entity === entity
}

function matchingDeltas(evidences: Evidence[], metric: string, entity: string, currentPeriod: string, referencePeriod: string): string[] {
  const pairPeriods = new Set([`${currentPeriod}/${referencePeriod}`, `${referencePeriod}/${currentPeriod}`])
  return evidences
    .filter((evidence) => {
      const parts = metricParts(evidence.metric)
      return parts.base === metric && parts.derivation.startsWith('delta_') && sameEntity(evidence, entity) &&
        pairPeriods.has(evidence.period)
    })
    .map((evidence) => evidence.evidence_id)
}

export function buildEvidenceCards(response: AskResponse): EvidenceCard[] {
  const evidences = response.evidences
  const baseValues = evidences.filter((evidence) => !evidence.metric.includes('.'))
  const groups = new Map<string, Evidence[]>()
  for (const evidence of baseValues) {
    const key = `${evidence.metric}\u0000${evidence.entity}`
    groups.set(key, [...(groups.get(key) ?? []), evidence])
  }

  const cards: EvidenceCard[] = []
  const pairedIds = new Set<string>()

  for (const group of groups.values()) {
    const orderedPeriods = [...new Set(group.map((evidence) => evidence.period))]
      .map((period) => ({ period, order: periodOrder(period) }))
      .filter((item): item is { period: string; order: NonNullable<ReturnType<typeof periodOrder>> } => item.order !== undefined)
    const granularity = orderedPeriods[0]?.order.granularity
    const periods = orderedPeriods
      .filter((item) => item.order.granularity === granularity)
      .sort((left, right) => left.order.rank - right.order.rank)
    if (periods.length < 2) continue

    const referencePeriod = periods[periods.length - 2]?.period
    const currentPeriod = periods[periods.length - 1]?.period
    const reference = group.find((evidence) => evidence.period === referencePeriod)
    const current = group.find((evidence) => evidence.period === currentPeriod)
    if (!reference || !current) continue

    const deltas = matchingDeltas(evidences, current.metric, current.entity, current.period, reference.period)
    const contributions = evidences.filter((evidence) => {
      const parts = metricParts(evidence.metric)
      const periodMatches = evidence.period === `${current.period}/${reference.period}` ||
        evidence.period === `${reference.period}/${current.period}`
      return parts.base === current.metric && parts.derivation.startsWith('contrib_') &&
        sameEntity(evidence, current.entity) && periodMatches
    })
    pairedIds.add(reference.evidence_id)
    pairedIds.add(current.evidence_id)
    deltas.forEach((evidenceId) => pairedIds.add(evidenceId))

    if (contributions.length >= 2) {
      cards.push({
        type: 'waterfall',
        referenceEvidenceId: reference.evidence_id,
        contributionEvidenceIds: contributions.map((evidence) => evidence.evidence_id),
        currentEvidenceId: current.evidence_id,
        deltaEvidenceIds: deltas,
      })
      contributions.forEach((evidence) => pairedIds.add(evidence.evidence_id))
    } else {
      cards.push({
        type: 'pair',
        metric: current.metric,
        entity: current.entity,
        referenceEvidenceId: reference.evidence_id,
        currentEvidenceId: current.evidence_id,
        deltaEvidenceIds: deltas,
      })
      if (contributions.length === 1) {
        const contribution = contributions[0]
        if (contribution) {
          cards.push({ type: 'contribution', evidenceId: contribution.evidence_id })
          pairedIds.add(contribution.evidence_id)
        }
      }
    }
  }

  const countPairs = new Set<string>()
  for (const conversion of baseValues.filter((evidence) => evidence.metric === 'conversions')) {
    const orders = baseValues.find((evidence) => evidence.metric === 'shop_orders' &&
      evidence.entity === conversion.entity && evidence.period === conversion.period)
    if (!orders) continue
    const key = `${conversion.entity}\u0000${conversion.period}`
    if (countPairs.has(key)) continue
    countPairs.add(key)
    pairedIds.add(conversion.evidence_id)
    pairedIds.add(orders.evidence_id)
    cards.push({ type: 'counts', firstEvidenceId: conversion.evidence_id, secondEvidenceId: orders.evidence_id })
  }

  for (const evidence of baseValues) {
    if (pairedIds.has(evidence.evidence_id)) continue
    const badges = evidences.filter((candidate) => {
      const { base, derivation } = metricParts(candidate.metric)
      return base === evidence.metric && (derivation.startsWith('delta_') || derivation === 'share') &&
        candidate.entity === evidence.entity && (candidate.period === evidence.period || candidate.period.includes(evidence.period))
    })
    pairedIds.add(evidence.evidence_id)
    badges.forEach((badge) => pairedIds.add(badge.evidence_id))
    cards.push({
      type: 'kpi',
      metric: evidence.metric,
      entity: evidence.entity,
      valueEvidenceId: evidence.evidence_id,
      badgeEvidenceIds: badges.map((badge) => badge.evidence_id),
    })
  }

  const deltas = evidences.filter((evidence) => {
    const { derivation } = metricParts(evidence.metric)
    return (derivation === 'delta_pct' || derivation === 'delta_abs') && !pairedIds.has(evidence.evidence_id)
  })
  if (deltas.length > 0) cards.push({ type: 'deltas', evidenceIds: deltas.map((evidence) => evidence.evidence_id) })

  for (const evidence of evidences) {
    const { derivation } = metricParts(evidence.metric)
    if (derivation.startsWith('contrib_') && !pairedIds.has(evidence.evidence_id)) {
      cards.push({ type: 'contribution', evidenceId: evidence.evidence_id })
    }
  }

  return cards
}
