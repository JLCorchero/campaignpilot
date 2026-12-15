import { useCallback, useEffect, useState } from 'react'
import { AlertCircle, CheckCircle2, CircleHelp, Info, LoaderCircle, RefreshCw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  buildDecisionCards,
  buildDeclarationItems,
  buildFrontierRows,
  buildKpiStrip,
  buildMainRows,
  buildParetoPoints,
  buildRuleRows,
  declarationKindLabel,
  paretoLayout,
  parseBenchmark,
  type BenchmarkData,
  type DecisionTone,
  type PositionedParetoPoint,
} from '@/lib/benchmark'

type BenchmarkLoadState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; data: BenchmarkData }

const TONE_META: Record<DecisionTone, { label: string; className: string }> = {
  positive: { label: 'Favorable', className: 'tone-positive' },
  negative: { label: 'Desfavorable', className: 'tone-negative' },
  neutral: { label: 'Sin demostrar', className: 'tone-neutral' },
}

function ToneIcon({ tone }: { tone: DecisionTone }) {
  if (tone === 'positive') return <CheckCircle2 size={14} aria-hidden="true" />
  if (tone === 'negative') return <AlertCircle size={14} aria-hidden="true" />
  return <CircleHelp size={14} aria-hidden="true" />
}

function diamondPoints(cx: number, cy: number, radius: number): string {
  return `${cx},${cy - radius} ${cx + radius},${cy} ${cx},${cy + radius} ${cx - radius},${cy}`
}

function ParetoPointMark({ point }: { point: PositionedParetoPoint }) {
  const fill = point.dominated
    ? 'var(--surface)'
    : point.official
      ? 'var(--accent)'
      : 'var(--bar-current)'
  const stroke = point.dominated
    ? 'var(--text-secondary)'
    : point.official
      ? 'var(--accent)'
      : 'var(--bar-current)'
  const labelAnchor = point.x > 390 ? 'end' : 'start'
  const labelDx = point.x > 390 ? -11 : 11
  const labelDy = point.y < 42 ? 14 : -8

  return (
    <g className={`pareto-point${point.official ? ' is-official' : ''}${point.dominated ? ' is-dominated' : ''}`}>
      <title>{`${point.label}: ${point.taskLabel} resuelta, coste ${point.costLabel}${point.dominated ? ' (dominado)' : ' (en frontera)'}`}</title>
      {point.official ? (
        <polygon
          points={diamondPoints(point.x, point.y, 7)}
          fill={fill}
          stroke={stroke}
          strokeWidth={2}
          strokeDasharray={point.dominated ? '3 2' : undefined}
        />
      ) : (
        <circle
          cx={point.x}
          cy={point.y}
          r={6}
          fill={fill}
          stroke={stroke}
          strokeWidth={2}
          strokeDasharray={point.dominated ? '3 2' : undefined}
        />
      )}
      {!point.dominated && (
        <text
          x={point.x + labelDx}
          y={point.y + labelDy}
          textAnchor={labelAnchor}
          className="pareto-point-label"
        >
          {point.label}
        </text>
      )}
    </g>
  )
}

function factualErrorClass(system: string, formatted: string): string {
  if (formatted === '0,0 %') return 'is-factual-ok'
  if (system === 'B' && formatted !== '—') return 'is-factual-warn'
  return ''
}

export function BenchmarkView() {
  const [state, setState] = useState<BenchmarkLoadState>({ status: 'loading' })

  const loadBenchmark = useCallback(async (signal?: AbortSignal) => {
    setState({ status: 'loading' })
    try {
      const response = await fetch('/benchmark.json', { signal })
      if (!response.ok) {
        setState({
          status: 'error',
          message: `No se pudo cargar /benchmark.json (HTTP ${response.status}).`,
        })
        return
      }
      const raw: unknown = await response.json()
      const parsed = parseBenchmark(raw)
      if (!parsed.ok) {
        setState({ status: 'error', message: parsed.error })
        return
      }
      setState({ status: 'ready', data: parsed.data })
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      setState({
        status: 'error',
        message: error instanceof Error ? error.message : 'Error inesperado al cargar el benchmark.',
      })
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    // La vista carga /benchmark.json al montarse y actualiza el estado al resolver.
    // oxlint-disable-next-line react/set-state-in-effect
    void loadBenchmark(controller.signal)
    return () => controller.abort()
  }, [loadBenchmark])

  if (state.status === 'loading') {
    return (
      <section className="benchmark-view" aria-label="Resultados del benchmark">
        <div className="panel loading-panel" role="status">
          <LoaderCircle className="spin" size={20} aria-hidden="true" />
          <span>Cargando resultados del benchmark…</span>
        </div>
      </section>
    )
  }

  if (state.status === 'error') {
    return (
      <section className="benchmark-view" aria-label="Resultados del benchmark">
        <div className="panel request-error" role="alert">
          <div className="status-heading status-error">
            <AlertCircle size={18} aria-hidden="true" />
            <div>
              <span className="eyebrow">BENCHMARK NO DISPONIBLE</span>
              <h2>No se pudieron cargar los resultados</h2>
            </div>
          </div>
          <p>{state.message}</p>
          <Button type="button" variant="outline" onClick={() => void loadBenchmark()}>
            <RefreshCw size={14} aria-hidden="true" /> Reintentar
          </Button>
        </div>
      </section>
    )
  }

  const kpis = buildKpiStrip(state.data)
  const paretoPoints = buildParetoPoints(state.data)
  const paretoBox = { width: 560, height: 320, padding: { top: 24, right: 28, bottom: 48, left: 56 } }
  const layout = paretoLayout(paretoPoints, paretoBox)
  const decisionCards = buildDecisionCards(state.data)
  const mainRows = buildMainRows(state.data)
  const ruleRows = buildRuleRows(state.data)
  const frontierRows = buildFrontierRows(state.data)
  const declarations = buildDeclarationItems(state.data)

  const innerLeft = paretoBox.padding.left
  const innerRight = paretoBox.width - paretoBox.padding.right
  const innerTop = paretoBox.padding.top
  const innerBottom = paretoBox.height - paretoBox.padding.bottom

  return (
    <section className="benchmark-view" aria-labelledby="benchmark-title">
      <header className="benchmark-header">
        <div>
          <p className="eyebrow">EVALUACIÓN REPRODUCIBLE</p>
          <h1 id="benchmark-title">Benchmark A / B / C</h1>
        </div>
        <span className="version-badge">
          <CheckCircle2 size={14} aria-hidden="true" />
          Describe la versión <code>bench-v1-final</code>
        </span>
      </header>

      {kpis.length > 0 && (
        <dl className="kpi-bento-strip" aria-label="Cifras clave del perfil oficial">
          {kpis.map((kpi) => (
            <div key={kpi.id} className="panel kpi-stat-tile">
              <dt>{kpi.label}</dt>
              <dd>{kpi.value}</dd>
            </div>
          ))}
        </dl>
      )}

      <div className="benchmark-bento-row">
        <article className="panel pareto-card" aria-labelledby="pareto-title">
          <header className="bento-card-header">
            <div>
              <p className="eyebrow">FRONTERA DE PARETO · n = 30</p>
              <h2 id="pareto-title">Coste frente a tarea resuelta</h2>
            </div>
            <div className="pareto-legend" aria-label="Leyenda de formas y estados">
              <span className="pareto-legend-item">
                <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
                  <polygon points="7,1 13,7 7,13 1,7" fill="var(--accent)" stroke="var(--accent)" strokeWidth="1.5" />
                </svg>
                Oficial
              </span>
              <span className="pareto-legend-item">
                <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
                  <circle cx="7" cy="7" r="5" fill="var(--bar-current)" stroke="var(--bar-current)" strokeWidth="1.5" />
                </svg>
                Descriptivo
              </span>
              <span className="pareto-legend-item">
                <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
                  <circle cx="7" cy="7" r="5" fill="var(--surface)" stroke="var(--text-secondary)" strokeWidth="1.5" strokeDasharray="2 2" />
                </svg>
                Dominado
              </span>
            </div>
          </header>

          <div className="pareto-svg-wrap">
            <svg
              className="pareto-svg"
              viewBox={`0 0 ${paretoBox.width} ${paretoBox.height}`}
              role="img"
              aria-labelledby="pareto-svg-title pareto-svg-desc"
            >
              <title id="pareto-svg-title">Frontera de Pareto: coste total frente a tasa de tarea resuelta</title>
              <desc id="pareto-svg-desc">
                Gráfico de dispersión con eje X logarítmico para el coste total en dólares y eje Y lineal para el porcentaje de tareas resueltas en el subconjunto de frontera (30 escenarios). Los rombos representan el perfil oficial y los puntos huecos con borde discontinuo indican configuraciones dominadas.
              </desc>

              {layout.yTicks.map((tick) => (
                <g key={`y-${tick.value}`}>
                  <line
                    x1={innerLeft}
                    y1={tick.pos}
                    x2={innerRight}
                    y2={tick.pos}
                    className="pareto-grid-line"
                  />
                  <text
                    x={innerLeft - 8}
                    y={tick.pos + 4}
                    textAnchor="end"
                    className="pareto-tick-label"
                  >
                    {tick.label}
                  </text>
                </g>
              ))}

              {layout.xTicks.map((tick) => (
                <g key={`x-${tick.value}`}>
                  <line
                    x1={tick.pos}
                    y1={innerTop}
                    x2={tick.pos}
                    y2={innerBottom}
                    className="pareto-grid-line"
                  />
                  <text
                    x={tick.pos}
                    y={innerBottom + 18}
                    textAnchor="middle"
                    className="pareto-tick-label"
                  >
                    {tick.label}
                  </text>
                </g>
              ))}

              <line x1={innerLeft} y1={innerTop} x2={innerLeft} y2={innerBottom} className="pareto-axis-line" />
              <line x1={innerLeft} y1={innerBottom} x2={innerRight} y2={innerBottom} className="pareto-axis-line" />

              <text
                x={(innerLeft + innerRight) / 2}
                y={paretoBox.height - 6}
                textAnchor="middle"
                className="pareto-axis-title"
              >
                Coste total en el subconjunto de frontera (30 escenarios, $)
              </text>
              <text
                x={14}
                y={(innerTop + innerBottom) / 2}
                textAnchor="middle"
                transform={`rotate(-90 14 ${(innerTop + innerBottom) / 2})`}
                className="pareto-axis-title"
              >
                Tarea resuelta
              </text>

              {layout.points.map((point) => (
                <ParetoPointMark key={`${point.profile}-${point.system}`} point={point} />
              ))}
            </svg>
          </div>

          <p className="pareto-note">
            <Info size={14} aria-hidden="true" />
            <span>B · gpt-oss: coste infravalorado por la caché (ver declaraciones)</span>
          </p>

          <details className="pareto-table-details">
            <summary>Tabla equivalente de la frontera de Pareto</summary>
            <div className="benchmark-table-wrap">
              <table className="benchmark-table">
                <thead>
                  <tr>
                    <th scope="col">Sistema y perfil</th>
                    <th scope="col">Coste total</th>
                    <th scope="col">Tarea resuelta</th>
                    <th scope="col">Estado</th>
                  </tr>
                </thead>
                <tbody>
                  {paretoPoints.map((point) => (
                    <tr key={`pareto-row-${point.profile}-${point.system}`}>
                      <th scope="row">{point.label}</th>
                      <td className="mono-cell">{point.costLabel}</td>
                      <td className="mono-cell">{point.taskLabel}</td>
                      <td>{point.dominated ? 'Dominado' : 'En frontera'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </article>

        <article className="panel decision-cards-panel" aria-labelledby="decisions-title">
          <header className="bento-card-header">
            <div>
              <p className="eyebrow">REGLAS PREREGISTRADAS</p>
              <h2 id="decisions-title">Veredictos de decisión</h2>
            </div>
          </header>
          <div className="decision-cards-list">
            {decisionCards.map((card) => {
              const toneMeta = TONE_META[card.tone]
              return (
                <div key={card.ruleId} className={`decision-card ${toneMeta.className}`}>
                  <div className="decision-card-top">
                    <span className="decision-rule-title">{card.title}</span>
                    <span className={`decision-tone-badge ${toneMeta.className}`}>
                      <ToneIcon tone={card.tone} />
                      {toneMeta.label}
                    </span>
                  </div>
                  <p className="decision-verdict">{card.verdict}</p>
                  <p className="decision-ci">{card.ciFormatted}</p>
                  {card.note && <p className="decision-note">{card.note}</p>}
                </div>
              )
            })}
          </div>
        </article>
      </div>

      <div className="panel benchmark-section">
        <div className="benchmark-table-wrap">
          <table className="benchmark-table">
            <caption>Evaluación principal sobre test (perfil oficial marcado y perfiles descriptivos)</caption>
            <thead>
              <tr>
                <th scope="col">Perfil</th>
                <th scope="col">Sistema</th>
                <th scope="col">n</th>
                <th scope="col">Tarea resuelta</th>
                <th scope="col">Error fáctico</th>
                <th scope="col">Coste / resuelta</th>
              </tr>
            </thead>
            <tbody>
              {mainRows.map((row) => (
                <tr
                  key={`${row.profile}-${row.system}`}
                  className={row.isOfficial && row.system === 'A' ? 'is-official-a' : undefined}
                >
                  <th scope="row">
                    <span className="profile-cell">
                      <span>{row.profileLabel}</span>
                      <span className={`role-chip ${row.isOfficial ? 'is-official' : 'is-descriptive'}`}>
                        {row.isOfficial ? 'Oficial' : 'Descriptivo'}
                      </span>
                    </span>
                  </th>
                  <td className="mono-cell">{row.system}</td>
                  <td className="mono-cell">{row.n}</td>
                  <td className="mono-cell">{row.taskRate}</td>
                  <td className={`mono-cell ${factualErrorClass(row.system, row.factualErrorRate)}`}>{row.factualErrorRate}</td>
                  <td className="mono-cell">{row.costPerSolved}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="panel benchmark-section">
        <div className="benchmark-table-wrap">
          <table className="benchmark-table">
            <caption>Reglas de decisión preregistradas (R1, R2 y R3 exploratoria)</caption>
            <thead>
              <tr>
                <th scope="col">Regla</th>
                <th scope="col">Veredicto</th>
                <th scope="col">Diferencia</th>
                <th scope="col">IC95</th>
                <th scope="col">Nota</th>
              </tr>
            </thead>
            <tbody>
              {ruleRows.map((row) => (
                <tr key={row.ruleId}>
                  <th scope="row">{row.title}</th>
                  <td>{row.verdict}</td>
                  <td className="mono-cell">{row.diffFormatted}</td>
                  <td className="mono-cell">{row.ciFormatted}</td>
                  <td>{row.note ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="panel benchmark-section">
        <div className="benchmark-table-wrap">
          <table className="benchmark-table">
            <caption>Subconjunto de frontera (n = 30): Claude Opus 5.5 frente a Claude Haiku 5.5</caption>
            <thead>
              <tr>
                <th scope="col">Perfil</th>
                <th scope="col">Sistema</th>
                <th scope="col">n</th>
                <th scope="col">Tarea resuelta</th>
                <th scope="col">Error fáctico</th>
                <th scope="col">Coste / resuelta</th>
              </tr>
            </thead>
            <tbody>
              {frontierRows.map((row) => (
                <tr key={`frontier-${row.profile}-${row.system}`}>
                  <th scope="row">
                    <span className="profile-cell">
                      <span>{row.profileLabel}</span>
                      <span className="role-chip is-descriptive">Descriptivo</span>
                    </span>
                  </th>
                  <td className="mono-cell">{row.system}</td>
                  <td className="mono-cell">{row.n}</td>
                  <td className="mono-cell">{row.taskRate}</td>
                  <td className={`mono-cell ${factualErrorClass(row.system, row.factualErrorRate)}`}>{row.factualErrorRate}</td>
                  <td className="mono-cell">{row.costPerSolved}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <section className="panel benchmark-declarations" aria-labelledby="declarations-title">
        <header className="declarations-header">
          <Info size={16} aria-hidden="true" />
          <div>
            <p className="eyebrow">TRANSPARENCIA DEL BENCHMARK</p>
            <h2 id="declarations-title">Declaraciones y alcance</h2>
          </div>
        </header>
        <ul className="declarations-list">
          {declarations.map((item) => (
            <li className="declaration-item" key={item.id}>
              <div className="declaration-meta">
                <span className="declaration-kind">{declarationKindLabel(item.kind)}</span>
                <span className="declaration-scope">{item.applies_to.includes('*') ? 'todo' : item.applies_to.join(', ')}</span>
              </div>
              <p>{item.text}</p>
            </li>
          ))}
        </ul>
      </section>
    </section>
  )
}
