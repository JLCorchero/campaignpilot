import { ArrowDown, ArrowUp } from 'lucide-react'
import { useMemo } from 'react'
import { buildEvidenceCards, type EvidenceCard } from '@/lib/evidenceCards'
import { barFractions } from '@/lib/bars'
import { evidenceLabel } from '@/lib/format'
import type { AskResponse, Evidence } from '@/lib/types'

interface EvidencePanelProps {
  response: AskResponse
  highlightedEvidenceId: string | null
  pinnedEvidenceId: string | null
  onEvidenceHover: (evidenceId: string | null) => void
  onEvidenceClick: (evidenceId: string) => void
}

function evidenceFor(response: AskResponse, evidenceId: string): Evidence | undefined {
  return response.evidences.find((evidence) => evidence.evidence_id === evidenceId)
}

function evidenceIds(card: EvidenceCard): string[] {
  switch (card.type) {
    case 'pair': return [card.referenceEvidenceId, card.currentEvidenceId, ...card.deltaEvidenceIds]
    case 'counts': return [card.firstEvidenceId, card.secondEvidenceId]
    case 'kpi': return [card.valueEvidenceId, ...card.badgeEvidenceIds]
    case 'deltas': return card.evidenceIds
    case 'contribution': return [card.evidenceId]
    case 'waterfall': return [card.referenceEvidenceId, ...card.contributionEvidenceIds, card.currentEvidenceId, ...card.deltaEvidenceIds]
  }
}

function cardHeading(response: AskResponse, card: EvidenceCard): string {
  const first = evidenceFor(response, evidenceIds(card)[0] ?? '')
  if (!first) return 'Evidencia citada'
  // Semanas sueltas, sin repetir el par «actual/referencia» de los derivados; orden cronológico.
  const weeks = [...new Set(evidenceIds(card).flatMap((id) => {
    const evidence = evidenceFor(response, id)
    return evidence ? evidence.period.split('/') : []
  }))].sort()
  const periods = weeks.length === 2 ? [`${weeks[0]} → ${weeks[1]}`] : weeks
  const metric = first.metric.split('.')[0]?.replaceAll('_', ' ') ?? first.metric
  const label = card.type === 'counts' ? 'Conversiones y pedidos de tienda' : card.type === 'deltas' ? 'Variaciones citadas' : metric
  return `${label} · ${first.entity} · ${periods.join(' · ')}`
}

function EvidenceValue({ response, evidenceId, onHover, onClickEvidence, highlighted, pinned }: {
  response: AskResponse
  evidenceId: string
  onHover: (evidenceId: string | null) => void
  onClickEvidence: (evidenceId: string) => void
  highlighted: boolean
  pinned: boolean
}) {
  const evidence = evidenceFor(response, evidenceId)
  const label = evidenceLabel(response, evidenceId)
  if (!evidence || !label) return null
  const description = `${evidence.evidence_id}: ${evidence.metric}, ${evidence.entity}, ${evidence.period}, ${label}`

  const hasDirection = evidence.metric.includes('.delta_') || evidence.metric.includes('.contrib_')
  return (
    <button
      type="button"
      className={`evidence-value${highlighted ? ' is-linked' : ''}${pinned ? ' is-pinned' : ''}`}
      title={description}
      aria-label={description}
      aria-pressed={pinned}
      onMouseEnter={() => onHover(evidenceId)}
      onMouseLeave={() => onHover(null)}
      onFocus={() => onHover(evidenceId)}
      onBlur={() => onHover(null)}
      onClick={() => onClickEvidence(evidenceId)}
    >
      {hasDirection && (evidence.value < 0 ? <ArrowDown size={13} aria-hidden="true" /> : <ArrowUp size={13} aria-hidden="true" />)}
      {label}
    </button>
  )
}

function EvidenceBar({ response, evidenceId, label, color, onHover, onClickEvidence, highlighted, pinned, fraction }: {
  response: AskResponse
  evidenceId: string
  label: string
  color: 'reference' | 'current' | 'neutral'
  onHover: (evidenceId: string | null) => void
  onClickEvidence: (evidenceId: string) => void
  highlighted: boolean
  pinned: boolean
  fraction?: number
}) {
  const evidence = evidenceFor(response, evidenceId)
  if (!evidence) return null
  const bar = barFractions([evidence.value])[0]
  if (!bar) return null
  return (
    <div className="evidence-bar-row">
        <div className="evidence-bar-caption"><span>{label}</span><EvidenceValue response={response} evidenceId={evidenceId} onHover={onHover} onClickEvidence={onClickEvidence} highlighted={highlighted} pinned={pinned} /></div>
      {/* Sin otra cifra con la que comparar, una barra llena no aporta información: solo la etiqueta. */}
      {fraction !== undefined && (
        <div className="evidence-bar-track" aria-hidden="true">
          <span className={`evidence-bar-fill ${color}${bar.negative ? ' is-negative' : ''}`} style={{ width: `${fraction * 100}%` }} />
        </div>
      )}
    </div>
  )
}

function EvidenceCardView({ response, card, index, highlightedEvidenceId, pinnedEvidenceId, onEvidenceHover, onEvidenceClick }: {
  response: AskResponse
  card: EvidenceCard
  index: number
  highlightedEvidenceId: string | null
  pinnedEvidenceId: string | null
  onEvidenceHover: (evidenceId: string | null) => void
  onEvidenceClick: (evidenceId: string) => void
}) {
  const title = cardHeading(response, card)
  const ids = evidenceIds(card)
  const shared = {
    response,
    onHover: onEvidenceHover,
    onClickEvidence: onEvidenceClick,
    highlightedEvidenceId,
    pinnedEvidenceId,
  }

  return (
    <article
      className={`evidence-card${ids.includes(highlightedEvidenceId ?? '') ? ' is-linked' : ''}${ids.includes(pinnedEvidenceId ?? '') ? ' is-pinned' : ''}`}
      style={{ animationDelay: `${index * 45}ms` }}
      title={ids.join(' · ')}
    >
      <header className="evidence-card-heading">
      <span className="evidence-card-mark" aria-hidden="true" />
        <h3>{title}</h3>
      </header>

      {card.type === 'pair' && (
        <div className="evidence-chart" aria-label={`${title}: comparación temporal`}>
          {(() => {
            const reference = evidenceFor(response, card.referenceEvidenceId)
            const current = evidenceFor(response, card.currentEvidenceId)
            const fractions = barFractions([reference?.value ?? 0, current?.value ?? 0])
            return <>
              <EvidenceBar {...shared} evidenceId={card.referenceEvidenceId} label="Semana de referencia" color="reference" highlighted={highlightedEvidenceId === card.referenceEvidenceId} pinned={pinnedEvidenceId === card.referenceEvidenceId} fraction={fractions[0]?.fraction} />
              <EvidenceBar {...shared} evidenceId={card.currentEvidenceId} label="Semana analizada" color="current" highlighted={highlightedEvidenceId === card.currentEvidenceId} pinned={pinnedEvidenceId === card.currentEvidenceId} fraction={fractions[1]?.fraction} />
            </>
          })()}
          {card.deltaEvidenceIds.length > 0 && <div className="evidence-badges"><span>Variación citada</span>{card.deltaEvidenceIds.map((id) => <EvidenceValue key={id} {...shared} evidenceId={id} highlighted={highlightedEvidenceId === id} pinned={pinnedEvidenceId === id} />)}</div>}
        </div>
      )}

      {card.type === 'counts' && (() => {
        const first = evidenceFor(response, card.firstEvidenceId)
        const second = evidenceFor(response, card.secondEvidenceId)
        if (!first || !second) return null
        const fractions = barFractions([first.value, second.value])
        return (
          <div className="evidence-chart" aria-label={`${title}: comparación de conteos`}>
            {[{ evidence: first, label: 'Conversiones de plataforma', color: 'current' as const }, { evidence: second, label: 'Pedidos de tienda', color: 'reference' as const }].map((item, barIndex) => (
              <div className="evidence-bar-row" key={item.evidence.evidence_id}>
                <div className="evidence-bar-caption"><span>{item.label}</span><EvidenceValue {...shared} evidenceId={item.evidence.evidence_id} highlighted={highlightedEvidenceId === item.evidence.evidence_id} pinned={pinnedEvidenceId === item.evidence.evidence_id} /></div>
                <div className="evidence-bar-track" aria-hidden="true"><span className={`evidence-bar-fill ${item.color}`} style={{ width: `${(fractions[barIndex]?.fraction ?? 0) * 100}%` }} /></div>
              </div>
            ))}
          </div>
        )
      })()}

      {card.type === 'kpi' && (
        <div className="evidence-kpi">
          <EvidenceValue {...shared} evidenceId={card.valueEvidenceId} highlighted={highlightedEvidenceId === card.valueEvidenceId} pinned={pinnedEvidenceId === card.valueEvidenceId} />
          <div className="evidence-badges" aria-label="Variaciones y cuotas citadas">
            {card.badgeEvidenceIds.map((id) => <EvidenceValue key={id} {...shared} evidenceId={id} highlighted={highlightedEvidenceId === id} pinned={pinnedEvidenceId === id} />)}
          </div>
        </div>
      )}

      {card.type === 'deltas' && (
        <div className="diverging-list">
          {card.evidenceIds.map((id, index) => {
            const evidence = evidenceFor(response, id)
            if (!evidence) return null
            const bar = barFractions(card.evidenceIds.map((evidenceId) => evidenceFor(response, evidenceId)?.value ?? 0))[index]
            if (!bar) return null
            return (
              <div className="diverging-row" key={id}>
                <span className="diverging-name">{evidence.metric.split('.')[0]?.replaceAll('_', ' ')}</span>
                <div className="diverging-track" aria-hidden="true">
                  <span className={`diverging-fill${bar.negative ? ' negative' : ' positive'}`} style={{ width: `${bar.fraction * 50}%`, left: bar.negative ? `${50 - bar.fraction * 50}%` : '50%' }} />
                </div>
                <EvidenceValue {...shared} evidenceId={id} highlighted={highlightedEvidenceId === id} pinned={pinnedEvidenceId === id} />
              </div>
            )
          })}
        </div>
      )}

      {card.type === 'contribution' && (
        <div className="single-contribution">
          <span className="contribution-label">contribución citada</span>
          <EvidenceBar {...shared} evidenceId={card.evidenceId} label="Impacto" color="current" highlighted={highlightedEvidenceId === card.evidenceId} pinned={pinnedEvidenceId === card.evidenceId} />
        </div>
      )}

      {card.type === 'waterfall' && <Waterfall response={response} card={card} highlightedEvidenceId={highlightedEvidenceId} pinnedEvidenceId={pinnedEvidenceId} onEvidenceHover={onEvidenceHover} onEvidenceClick={onEvidenceClick} />}
    </article>
  )
}

function Waterfall({ response, card, highlightedEvidenceId, pinnedEvidenceId, onEvidenceHover, onEvidenceClick }: {
  response: AskResponse
  card: Extract<EvidenceCard, { type: 'waterfall' }>
  highlightedEvidenceId: string | null
  pinnedEvidenceId: string | null
  onEvidenceHover: (evidenceId: string | null) => void
  onEvidenceClick: (evidenceId: string) => void
}) {
  const ids = [card.referenceEvidenceId, ...card.contributionEvidenceIds, card.currentEvidenceId]
  const values = ids.map((id) => evidenceFor(response, id)?.value ?? 0)
  const contributions = card.contributionEvidenceIds.map((id) => evidenceFor(response, id)?.value ?? 0)
  const cumulative = [values[0] ?? 0]
  for (const contribution of contributions) cumulative.push((cumulative.at(-1) ?? 0) + contribution)
  const points = [values[0] ?? 0, ...cumulative.slice(1), values.at(-1) ?? 0]
  const normalized = barFractions(points).map((bar) => bar.negative ? -bar.fraction : bar.fraction)
  const min = Math.min(0, ...normalized)
  const max = Math.max(0, ...normalized)
  const range = max - min || 1
  const top = 14
  const bottom = 116
  const y = (value: number) => bottom - ((value - min) / range) * (bottom - top)
  const zeroY = y(0)
  const barWidth = 42
  const gap = 34
  const width = Math.max(300, ids.length * (barWidth + gap) + 10)
  const drawIds = ids
  const rects = drawIds.map((id, index) => {
    const evidence = evidenceFor(response, id)
    if (!evidence) return null
    const isReference = index === 0
    const isCurrent = index === drawIds.length - 1
    const start = isReference || isCurrent ? 0 : (cumulative[index - 1] ?? 0)
    const end = isReference ? evidence.value : isCurrent ? evidence.value : (cumulative[index] ?? evidence.value)
    const yStart = y(start)
    const yEnd = y(end)
    const x = 14 + index * (barWidth + gap)
    return { id, evidence, x, y: Math.min(yStart, yEnd), height: Math.max(2, Math.abs(yEnd - yStart)), isReference, isCurrent }
  })

  return (
    <div className="waterfall-wrap">
      <svg className="waterfall-svg" viewBox={`0 0 ${width} 160`} role="img" aria-label={`${cardHeading(response, card)}. Cascada construida solo con la referencia, las contribuciones citadas y el valor actual.`}>
        <line x1="8" x2={width - 8} y1={zeroY} y2={zeroY} className="waterfall-baseline" />
        {rects.map((rect, index) => {
          if (!rect) return null
          const fill = rect.isReference ? 'reference' : rect.isCurrent ? 'current' : 'contribution'
          return (
            <g key={rect.id}>
              {!rect.isCurrent && index < rects.length - 2 && <line x1={rect.x + barWidth} x2={rect.x + barWidth + gap} y1={y(normalized[index] ?? 0)} y2={y(normalized[index] ?? 0)} className="waterfall-connector" />}
              <rect x={rect.x} y={rect.y} width={barWidth} height={rect.height} rx="3" className={`waterfall-bar ${fill}`} />
              <text x={rect.x + barWidth / 2} y={rect.y - 4} textAnchor="middle" className="waterfall-value">{evidenceLabel(response, rect.id)}</text>
              <text x={rect.x + barWidth / 2} y="139" textAnchor="middle" className="waterfall-label">{rect.isReference ? 'Referencia' : rect.isCurrent ? 'Actual' : 'Contribución'}</text>
              <title>{`${rect.evidence.evidence_id} · ${rect.evidence.metric} · ${rect.evidence.entity} · ${rect.evidence.period}`}</title>
            </g>
          )
        })}
      </svg>
      <div className="waterfall-evidence-list" aria-label="Evidencias de la cascada">
        {ids.map((id) => <EvidenceValue key={id} response={response} evidenceId={id} onHover={onEvidenceHover} onClickEvidence={onEvidenceClick} highlighted={highlightedEvidenceId === id} pinned={pinnedEvidenceId === id} />)}
      </div>
      {card.deltaEvidenceIds.length > 0 && <div className="evidence-badges"><span>Variación citada</span>{card.deltaEvidenceIds.map((id) => <EvidenceValue key={id} response={response} evidenceId={id} onHover={onEvidenceHover} onClickEvidence={onEvidenceClick} highlighted={highlightedEvidenceId === id} pinned={pinnedEvidenceId === id} />)}</div>}
    </div>
  )
}

export function EvidencePanel({ response, highlightedEvidenceId, pinnedEvidenceId, onEvidenceHover, onEvidenceClick }: EvidencePanelProps) {
  const cards = useMemo(() => buildEvidenceCards(response), [response])
  if (cards.length === 0) return null

  return (
    <section className="evidence-panel" aria-labelledby="evidence-panel-title">
      <header className="visual-panel-header">
        <div><p className="visual-eyebrow">LIBRO DE EVIDENCIAS</p><h2 id="evidence-panel-title">Evidencias citadas</h2></div>
        <span className="evidence-panel-note">Cada cifra está enlazada a su evidencia</span>
      </header>
      <div className="evidence-grid">
        {cards.map((card, index) => <EvidenceCardView key={`${card.type}-${index}`} response={response} card={card} index={index} highlightedEvidenceId={highlightedEvidenceId} pinnedEvidenceId={pinnedEvidenceId} onEvidenceHover={onEvidenceHover} onEvidenceClick={onEvidenceClick} />)}
      </div>
    </section>
  )
}
