import { useCallback, useEffect, useState } from 'react'
import { AlertCircle, CheckCircle2, Info, LoaderCircle, RefreshCw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  buildDeclarationItems,
  buildFrontierRows,
  buildKpiStrip,
  buildMainRows,
  buildRuleRows,
  declarationKindLabel,
  parseBenchmark,
  type BenchmarkData,
} from '@/lib/benchmark'

type BenchmarkLoadState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; data: BenchmarkData }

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
  const mainRows = buildMainRows(state.data)
  const ruleRows = buildRuleRows(state.data)
  const frontierRows = buildFrontierRows(state.data)
  const declarations = buildDeclarationItems(state.data)

  return (
    <section className="benchmark-view" aria-labelledby="benchmark-title">
      <header className="benchmark-header">
        <div>
          <p className="eyebrow">EVALUACIÓN REPRODUCIBLE</p>
          <h1 id="benchmark-title">Benchmark A / B / C</h1>
          {kpis.length > 0 && (
            <dl className="kpi-strip" aria-label="Cifras clave del perfil oficial">
              {kpis.map((kpi) => (
                <div key={kpi.id} className="kpi-item">
                  <dt>{kpi.label}</dt>
                  <dd>{kpi.value}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
        <span className="version-badge">
          <CheckCircle2 size={14} aria-hidden="true" />
          Describe la versión <code>bench-v1-final</code>
        </span>
      </header>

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
                <tr key={`${row.profile}-${row.system}`}>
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
                  <td className="mono-cell">{row.factualErrorRate}</td>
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
                  <td className="mono-cell">{row.factualErrorRate}</td>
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
                <span className="declaration-scope">{item.applies_to.join(', ')}</span>
              </div>
              <p>{item.text}</p>
            </li>
          ))}
        </ul>
      </section>
    </section>
  )
}
