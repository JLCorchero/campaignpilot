import { useId } from 'react'
import { evidenceLabel } from '@/lib/format'
import type { Headline } from '@/lib/headline'
import { metricLabel } from '@/lib/metricLabels'
import type { AskResponse, Evidence } from '@/lib/types'

interface HeadlineChartProps {
  response: AskResponse
  headline: Headline
  highlightedEvidenceId: string | null
  pinnedEvidenceId: string | null
  onEvidenceHover: (evidenceId: string | null) => void
  onEvidenceClick: (evidenceId: string) => void
}

function findEv(response: AskResponse, evidenceId: string): Evidence | undefined {
  return response.evidences.find((item) => item.evidence_id === evidenceId)
}

export function HeadlineChart({
  response,
  headline,
  highlightedEvidenceId,
  pinnedEvidenceId,
  onEvidenceHover,
  onEvidenceClick,
}: HeadlineChartProps) {
  const gradId = useId()
  const titleId = useId()
  const descId = useId()

  const refEv = findEv(response, headline.referenceEvidenceId)
  const curEv = findEv(response, headline.currentEvidenceId)
  if (!refEv || !curEv) return null

  const refLabel = evidenceLabel(response, refEv.evidence_id)
  const curLabel = evidenceLabel(response, curEv.evidence_id)
  const title = metricLabel(headline.metric)

  const width = 480
  const height = 96
  const padLeft = 68
  const padRight = 68
  const innerWidth = width - padLeft - padRight
  const axisY = 58

  const minVal = Math.min(refEv.value, curEv.value)
  const maxVal = Math.max(refEv.value, curEv.value)
  const span = maxVal - minVal

  const xFor = (value: number): number => {
    if (span === 0) return padLeft + innerWidth / 2
    return padLeft + ((value - minVal) / span) * innerWidth
  }

  const refX = xFor(refEv.value)
  const curX = xFor(curEv.value)
  const lineStartX = Math.min(refX, curX)
  const lineEndX = Math.max(refX, curX)
  const deltaX = refX - curX

  const refHighlighted = highlightedEvidenceId === refEv.evidence_id
  const curHighlighted = highlightedEvidenceId === curEv.evidence_id
  const refPinned = pinnedEvidenceId === refEv.evidence_id
  const curPinned = pinnedEvidenceId === curEv.evidence_id

  function handlePointKeyDown(event: React.KeyboardEvent, evidenceId: string) {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      onEvidenceClick(evidenceId)
    }
  }

  return (
    <section className="headline-chart" aria-labelledby={titleId}>
      <div className="headline-chart-top">
        <div className="headline-chart-title">
          <h3 id={titleId}>{title}</h3>
          <span className="headline-chart-entity">{headline.entity}</span>
        </div>
        {headline.deltaEvidenceIds.length > 0 && (
          <div className="headline-delta-pills" aria-label="Variaciones">
            {headline.deltaEvidenceIds.map((id) => {
              const label = evidenceLabel(response, id)
              if (!label) return null
              const isLinked = highlightedEvidenceId === id
              const isPinned = pinnedEvidenceId === id
              return (
                <button
                  key={id}
                  type="button"
                  className={`headline-delta-pill${isLinked ? ' is-linked' : ''}${isPinned ? ' is-pinned' : ''}`}
                  aria-pressed={isPinned}
                  onMouseEnter={() => onEvidenceHover(id)}
                  onMouseLeave={() => onEvidenceHover(null)}
                  onFocus={() => onEvidenceHover(id)}
                  onBlur={() => onEvidenceHover(null)}
                  onClick={() => onEvidenceClick(id)}
                >
                  {label}
                </button>
              )
            })}
          </div>
        )}
      </div>

      <svg
        className="headline-dumbbell-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="group"
        aria-labelledby={titleId}
        aria-describedby={descId}
      >
        <title>{`${title} en ${headline.entity}: ${refLabel} en ${refEv.period} frente a ${curLabel} en ${curEv.period}`}</title>
        <desc id={descId}>
          {`Gráfico de mancuerna comparando ${refEv.period} (${refLabel}) y ${curEv.period} (${curLabel}).`}
        </desc>
        <defs>
          <linearGradient id={gradId} x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="var(--bar-reference)" />
            <stop offset="100%" stopColor="var(--accent)" />
          </linearGradient>
        </defs>

        <line
          x1={padLeft - 24}
          y1={axisY}
          x2={width - padRight + 24}
          y2={axisY}
          className="headline-axis"
        />

        {span > 0 && (
          <line
            x1={lineStartX}
            y1={axisY}
            x2={lineEndX}
            y2={axisY}
            stroke={`url(#${gradId})`}
            strokeWidth={4}
            strokeLinecap="round"
          />
        )}

        <g
          className={`headline-point is-reference${refHighlighted ? ' is-linked' : ''}${refPinned ? ' is-pinned' : ''}`}
          role="button"
          tabIndex={0}
          aria-label={`Referencia ${refEv.period}: ${refLabel}. ${refPinned ? 'Fijada; pulsa para soltar.' : 'Pulsa para fijar.'}`}
          aria-pressed={refPinned}
          onMouseEnter={() => onEvidenceHover(refEv.evidence_id)}
          onMouseLeave={() => onEvidenceHover(null)}
          onFocus={() => onEvidenceHover(refEv.evidence_id)}
          onBlur={() => onEvidenceHover(null)}
          onClick={() => onEvidenceClick(refEv.evidence_id)}
          onKeyDown={(event) => handlePointKeyDown(event, refEv.evidence_id)}
        >
          <circle cx={refX} cy={axisY} r={16} fill="transparent" />
          <circle
            cx={refX}
            cy={axisY}
            r={6.5}
            className="headline-dot-ref"
          />
          <text x={refX} y={axisY - 16} textAnchor="middle" className="headline-point-value">
            {refLabel}
          </text>
          <text x={refX} y={axisY + 22} textAnchor="middle" className="headline-point-period">
            {refEv.period}
          </text>
        </g>

        <g
          className={`headline-point is-current${curHighlighted ? ' is-linked' : ''}${curPinned ? ' is-pinned' : ''}`}
          style={{ '--headline-dx': `${deltaX}px` } as React.CSSProperties}
          role="button"
          tabIndex={0}
          aria-label={`Actual ${curEv.period}: ${curLabel}. ${curPinned ? 'Fijada; pulsa para soltar.' : 'Pulsa para fijar.'}`}
          aria-pressed={curPinned}
          onMouseEnter={() => onEvidenceHover(curEv.evidence_id)}
          onMouseLeave={() => onEvidenceHover(null)}
          onFocus={() => onEvidenceHover(curEv.evidence_id)}
          onBlur={() => onEvidenceHover(null)}
          onClick={() => onEvidenceClick(curEv.evidence_id)}
          onKeyDown={(event) => handlePointKeyDown(event, curEv.evidence_id)}
        >
          <circle cx={curX} cy={axisY} r={16} fill="transparent" />
          <circle
            cx={curX}
            cy={axisY}
            r={7.5}
            className="headline-dot-cur"
          />
          <text x={curX} y={axisY - 18} textAnchor="middle" className="headline-point-value is-current">
            {curLabel}
          </text>
          <text x={curX} y={axisY + 22} textAnchor="middle" className="headline-point-period">
            {curEv.period}
          </text>
        </g>
      </svg>

      <ul className="sr-only">
        <li>{`${refEv.period}: ${refLabel}`}</li>
        <li>{`${curEv.period}: ${curLabel}`}</li>
      </ul>
    </section>
  )
}
