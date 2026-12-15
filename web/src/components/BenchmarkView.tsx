import { useCallback, useEffect, useId, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  CircleHelp,
  Coins,
  Info,
  LoaderCircle,
  RefreshCw,
  ShieldCheck,
  Target,
  TrendingUp,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  buildDecisionCards,
  buildDeclarationItems,
  buildFrontierRows,
  buildKpiStrip,
  buildMainRows,
  buildParetoPoints,
  buildTestBars,
  declarationKindLabel,
  paretoFrontierPath,
  paretoLayout,
  parseBenchmark,
  type BenchmarkData,
  type BenchmarkKpi,
  type DecisionTone,
  type FactualTone,
  type PositionedParetoPoint,
  type TestBar,
} from '@/lib/benchmark'
import { ringArc } from '@/lib/charts'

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

function KpiIcon({ id }: { id: BenchmarkKpi['id'] }) {
  if (id === 'task_rate_a') return <Target size={15} aria-hidden="true" />
  if (id === 'factual_error_a') return <ShieldCheck size={15} aria-hidden="true" />
  if (id === 'r1_diff') return <TrendingUp size={15} aria-hidden="true" />
  return <Coins size={15} aria-hidden="true" />
}

function FactualBadge({ tone, label }: { tone: FactualTone; label: string }) {
  if (tone === 'verified') {
    return (
      <span className="test-factual-badge is-verified">
        <CheckCircle2 size={12} aria-hidden="true" />
        <span>{label} error</span>
      </span>
    )
  }
  if (tone === 'caution') {
    return (
      <span className="test-factual-badge is-caution">
        <AlertCircle size={12} aria-hidden="true" />
        <span>{label} error</span>
      </span>
    )
  }
  return (
    <span className="test-factual-badge is-none">
      <CircleHelp size={12} aria-hidden="true" />
      <span>{label}</span>
    </span>
  )
}

const PARETO_LABEL_OFFSETS: Record<string, { dx: number; dy: number; anchor: 'start' | 'middle' | 'end' }> = {
  'haiku/A': { dx: 0, dy: -15, anchor: 'middle' },
  'gpt_oss/A': { dx: 11, dy: -9, anchor: 'start' },
  'gpt_oss/C': { dx: 12, dy: -14, anchor: 'start' },
  'opus/A': { dx: -12, dy: 4, anchor: 'end' },
  'opus/B': { dx: -12, dy: 14, anchor: 'end' },
}

function ParetoPointMark({
  point,
  isActive,
  onActivate,
  onDeactivate,
}: {
  point: PositionedParetoPoint
  isActive: boolean
  onActivate: () => void
  onDeactivate: () => void
}) {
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
  const key = `${point.profile}/${point.system}`
  const offset = PARETO_LABEL_OFFSETS[key] ?? {
    dx: point.x > 390 ? -11 : 11,
    dy: point.y < 42 ? 14 : -8,
    anchor: point.x > 390 ? ('end' as const) : ('start' as const),
  }

  return (
    <g
      className={`pareto-point${point.official ? ' is-official' : ''}${point.dominated ? ' is-dominated' : ''}${isActive ? ' is-active' : ''}`}
      tabIndex={0}
      role="button"
      aria-label={`${point.label}: ${point.taskLabel} resuelta, coste ${point.costLabel}, ${point.dominated ? 'dominado' : 'en frontera'}`}
      onMouseEnter={onActivate}
      onMouseLeave={onDeactivate}
      onFocus={onActivate}
      onBlur={onDeactivate}
    >
      <circle cx={point.x} cy={point.y} r={14} fill="transparent" />
      {point.official && (
        <polygon
          points={diamondPoints(point.x, point.y, 12)}
          className="pareto-official-halo"
        />
      )}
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
          x={point.x + offset.dx}
          y={point.y + offset.dy}
          textAnchor={offset.anchor}
          className="pareto-point-label"
        >
          {point.label}
        </text>
      )}
    </g>
  )
}

function TestOfficialCard({
  bars,
  reference,
}: {
  bars: TestBar[]
  reference: { system: 'C'; taskRate: number; label: string } | null
}) {
  const [activeSystem, setActiveSystem] = useState<string | null>(null)

  const barA = bars.find((bar) => bar.system === 'A')
  const radius = 38
  const arc = ringArc(barA?.taskRate ?? 0, radius)


  return (
    <article className="panel test-official-card" aria-labelledby="test-official-title">
      <header className="bento-card-header">
        <div>
          <p className="eyebrow">EVALUACIÓN PRINCIPAL · PERFIL OFICIAL</p>
          <h2 id="test-official-title">Test (n = 70) · perfil oficial</h2>
        </div>
      </header>

      <div className="test-official-body">
        {barA && (
          <div className="test-ring-block">
            <div className="test-ring-wrap">
              <svg className="test-ring-svg" viewBox="0 0 100 100" role="img" aria-label={`Tarea resuelta por A: ${barA.taskLabel}`}>
                <title>{`Tarea resuelta por A: ${barA.taskLabel}`}</title>
                <desc>{`Proporción de tareas resueltas por el sistema A (${barA.taskLabel}) en test, perfil oficial.`}</desc>
                <circle cx={50} cy={50} r={radius} className="test-ring-track" />
                <circle
                  cx={50}
                  cy={50}
                  r={radius}
                  className="test-ring-progress"
                  strokeDasharray={arc.circumference}
                  strokeDashoffset={arc.dashOffset}
                  style={{ '--ring-circ': `${arc.circumference}` } as React.CSSProperties}
                  transform="rotate(-90 50 50)"
                />
              </svg>
              <div className="test-ring-center" aria-hidden="true">
                <strong>{barA.taskLabel}</strong>
              </div>
            </div>
            <div className="test-ring-copy">
              <p className="test-ring-title">El agente A resuelve {barA.taskLabel} de las tareas</p>
              <p className="test-ring-sub">
                Error fáctico {barA.factualErrorLabel} · {barA.costLabel} por tarea resuelta
                {reference ? ` · pipeline fijo C: ${reference.label}` : ''}
              </p>
            </div>
          </div>
        )}

        <ul className="test-bars" aria-label="Tarea resuelta, error fáctico y coste por sistema">
          {bars.map((bar) => {
            const fraction = Math.min(1, Math.max(0, bar.taskRate))
            const refFraction = reference ? Math.min(1, Math.max(0, reference.taskRate)) : null
            const isActive = activeSystem === bar.system
            return (
              <li
                key={bar.system}
                className={`test-bar${bar.system === 'A' ? ' is-official' : ''}${isActive ? ' is-active' : ''}`}
                tabIndex={0}
                aria-label={`Sistema ${bar.system}: ${bar.taskLabel} de tareas resueltas, error fáctico ${bar.factualErrorLabel}, coste por resuelta ${bar.costLabel}`}
                onMouseEnter={() => setActiveSystem(bar.system)}
                onMouseLeave={() => setActiveSystem(null)}
                onFocus={() => setActiveSystem(bar.system)}
                onBlur={() => setActiveSystem(null)}
              >
                <span className="test-bar-sys">{bar.system}</span>
                <span className="test-bar-track" aria-hidden="true">
                  <span className="test-bar-fill" style={{ width: `${fraction * 100}%` }} />
                  {refFraction !== null && <span className="test-bar-ref" style={{ left: `${refFraction * 100}%` }} />}
                </span>
                <span className="test-bar-val">{bar.taskLabel}</span>
                <FactualBadge tone={bar.factualTone} label={bar.factualErrorLabel} />
                <span className="test-bar-cost">{bar.costLabel}</span>
              </li>
            )
          })}
        </ul>
        {reference && <p className="test-bars-legend"><span className="test-bar-ref-key" aria-hidden="true" /> Referencia: pipeline fijo C ({reference.label}) · la última columna es el coste por tarea resuelta</p>}
      </div>
    </article>
  )
}

function factualErrorClass(system: string, formatted: string): string {
  if (formatted === '0,0 %') return 'is-factual-ok'
  if (system === 'B' && formatted !== '—') return 'is-factual-warn'
  return ''
}

export function BenchmarkView() {
  const [state, setState] = useState<BenchmarkLoadState>({ status: 'loading' })
  const [activeParetoKey, setActiveParetoKey] = useState<string | null>(null)
  const paretoAreaGradId = useId()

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
  const testBars = buildTestBars(state.data)
  const paretoPoints = buildParetoPoints(state.data)
  const paretoBox = { width: 560, height: 320, padding: { top: 24, right: 28, bottom: 48, left: 56 } }
  const layout = paretoLayout(paretoPoints, paretoBox)
  const decisionCards = buildDecisionCards(state.data)
  const mainRows = buildMainRows(state.data)
  const frontierRows = buildFrontierRows(state.data)
  const declarations = buildDeclarationItems(state.data)

  const innerLeft = paretoBox.padding.left
  const innerRight = paretoBox.width - paretoBox.padding.right
  const innerTop = paretoBox.padding.top
  const innerBottom = paretoBox.height - paretoBox.padding.bottom
  const frontierAreaPath = paretoFrontierPath(layout.points, innerBottom)
  const activeParetoPoint = activeParetoKey
    ? layout.points.find((point) => `${point.profile}/${point.system}` === activeParetoKey)
    : undefined

  return (
    <section className="benchmark-view" aria-labelledby="benchmark-title">
      <header className="benchmark-header">
        <div className="benchmark-title-block">
          <p className="eyebrow">EVALUACIÓN REPRODUCIBLE</p>
          <div className="benchmark-title-row">
            <h1 id="benchmark-title">Benchmark A / B / C</h1>
            <span className="version-badge">
              <CheckCircle2 size={14} aria-hidden="true" />
              <code>bench-v1-final</code>
            </span>
          </div>
        </div>

        {kpis.length > 0 && (
          <dl className="kpi-inline-strip" aria-label="Cifras clave del perfil oficial">
            {kpis.map((kpi) => (
              <div key={kpi.id} className="kpi-inline-item">
                <span className="kpi-inline-icon">
                  <KpiIcon id={kpi.id} />
                </span>
                <div className="kpi-inline-copy">
                  <dt>{kpi.label}</dt>
                  <dd>{kpi.value}</dd>
                  {kpi.context && <span className="kpi-inline-context">{kpi.context}</span>}
                </div>
              </div>
            ))}
          </dl>
        )}
      </header>

      <div className="benchmark-bento-row">
        <TestOfficialCard bars={testBars.bars} reference={testBars.reference} />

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
              <defs>
                <linearGradient id={paretoAreaGradId} x1="0%" y1="0%" x2="0%" y2="100%">
                  <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.10" />
                  <stop offset="100%" stopColor="var(--accent)" stopOpacity="0.01" />
                </linearGradient>
              </defs>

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

              {frontierAreaPath && (
                <path d={frontierAreaPath} fill={`url(#${paretoAreaGradId})`} className="pareto-frontier-area" />
              )}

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

              {layout.points.map((point) => {
                const key = `${point.profile}/${point.system}`
                return (
                  <ParetoPointMark
                    key={key}
                    point={point}
                    isActive={activeParetoKey === key}
                    onActivate={() => setActiveParetoKey(key)}
                    onDeactivate={() => setActiveParetoKey((curr) => (curr === key ? null : curr))}
                  />
                )
              })}
            </svg>
          </div>

          <div className="pareto-footer-row">
            <p className="pareto-note">
              <Info size={14} aria-hidden="true" />
              <span>B · gpt-oss: coste infravalorado por la caché (ver declaraciones)</span>
            </p>
            <div className="pareto-tooltip" role="status" aria-live="polite">
              {activeParetoPoint
                ? `${activeParetoPoint.label}: ${activeParetoPoint.taskLabel} · ${activeParetoPoint.costLabel} (${activeParetoPoint.dominated ? 'dominado' : 'en frontera'})`
                : 'Pasa el ratón o el foco por un punto para ver su detalle'}
            </div>
          </div>
        </article>
      </div>

      <section className="decision-row-section" aria-labelledby="decisions-title">
        <header className="decision-row-header">
          <p className="eyebrow">REGLAS PREREGISTRADAS</p>
          <h2 id="decisions-title">Veredictos de decisión</h2>
        </header>
        <div className="decision-cards-grid">
          {decisionCards.map((card) => {
            const toneMeta = TONE_META[card.tone]
            return (
              <article key={card.ruleId} className={`panel decision-card ${toneMeta.className}`}>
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
              </article>
            )
          })}
        </div>
      </section>

      <details className="panel benchmark-details">
        <summary>Ver tablas completas y metodología — test n = 70, frontera n = 30 y 6 declaraciones</summary>
        <div className="benchmark-details-body">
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

          <div className="benchmark-table-wrap">
            <table className="benchmark-table">
              <caption>Tabla equivalente de la frontera de Pareto (n = 30)</caption>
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

          <section className="benchmark-declarations" aria-labelledby="declarations-title">
            <header className="declarations-header">
              <Info size={16} aria-hidden="true" />
              <div>
                <p className="eyebrow">TRANSPARENCIA DEL BENCHMARK</p>
                <h3 id="declarations-title">Declaraciones y alcance</h3>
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
        </div>
      </details>
    </section>
  )
}
