import { useCallback, useEffect, useMemo, useState } from 'react'
import { Activity, AlertCircle, ArrowUpRight, Check, ChevronDown, CircleHelp, LoaderCircle, Radio, RefreshCw, ShieldCheck, Sparkles } from 'lucide-react'
import { ApiError, getScenarios, postAsk, waitForHealth } from '@/lib/api'
import { findEvidence, formatTraceValue, getStatusLabel, getStatusTone } from '@/lib/format'
import type { AnswerStatus, AskMode, AskResponse, Scenario, Segment } from '@/lib/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import './App.css'

type ServerState = 'waking' | 'ready' | 'error'

const MODE_LABELS: Record<AskMode, string> = {
  precomputed: 'Precalculado',
  live: 'En vivo (límite diario)',
}

const STATUS_KEYS = new Set<AnswerStatus>([
  'answered',
  'no_anomaly',
  'insufficient_data',
  'out_of_scope',
])

function evidenceDescription(evidence: NonNullable<ReturnType<typeof findEvidence>>): string {
  return `${evidence.metric} · ${evidence.entity} · ${evidence.period} · ${evidence.evidence_id}`
}

function EvidenceText({ text, evidenceId, evidences }: {
  text: string
  evidenceId: string | null
  evidences: AskResponse['evidences']
}) {
  const evidence = findEvidence(evidences, evidenceId)
  if (!evidence) return <>{text}</>

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className="evidence-highlight" tabIndex={0} aria-label={`${text}. Evidencia: ${evidenceDescription(evidence)}`}>
          {text}
        </span>
      </TooltipTrigger>
      <TooltipContent side="top" className="evidence-tooltip">
        <strong>{evidence.evidence_id}</strong>
        <span>{evidence.metric}</span>
        <span>{evidence.entity}</span>
        <span>{evidence.period}</span>
      </TooltipContent>
    </Tooltip>
  )
}

function AnswerLines({ response }: { response: AskResponse }) {
  const segmentLines = response.segments ?? []
  const hasSegments = segmentLines.some((line) => line.length > 0)

  if (!hasSegments) {
    return (
      <div className="answer-copy">
        {response.text_lines.map((line, index) => <p key={`${index}-${line}`}>{line}</p>)}
      </div>
    )
  }

  return (
    <div className="answer-copy">
      {segmentLines.map((line: Segment[], index) => (
        <p key={`segment-${index}`}>
          {line.map((segment, partIndex) => (
            <EvidenceText
              key={`${segment.evidence_id ?? 'text'}-${partIndex}`}
              text={segment.text}
              evidenceId={segment.evidence_id}
              evidences={response.evidences}
            />
          ))}
        </p>
      ))}
    </div>
  )
}

function TracePanel({ trace }: { trace: AskResponse['trace'] }) {
  return (
    <Collapsible className="trace-panel">
      <CollapsibleTrigger className="trace-trigger">
        <span className="trace-trigger-label"><Activity size={17} aria-hidden="true" /> Traza del agente</span>
        <span className="trace-trigger-meta">{trace.length} pasos <ChevronDown size={16} aria-hidden="true" /></span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        {trace.length === 0 ? (
          <p className="trace-empty">No hay pasos de traza para esta respuesta.</p>
        ) : (
          <div className="trace-table-wrap">
            <table className="trace-table">
              <thead>
                <tr>
                  <th scope="col">Paso</th>
                  <th scope="col">Tipo</th>
                  <th scope="col">Herramienta</th>
                  <th scope="col">Veredicto</th>
                  <th scope="col">Latencia</th>
                  <th scope="col">Tokens</th>
                </tr>
              </thead>
              <tbody>
                {trace.map((step, index) => {
                  const hasError = Boolean(step.error_type) || step.verdict === 'error' || (step.http_status !== null && step.http_status >= 400)
                  return (
                    <tr className={hasError ? 'trace-error' : undefined} key={`${step.step}-${step.tool ?? step.kind}-${index}`}>
                      <td>{step.step}</td>
                      <td>{step.kind}</td>
                      <td>
                        <span className="trace-tool">{step.tool ?? '—'}</span>
                        {step.args !== null && <span className="trace-args">{formatTraceValue(step.args)}</span>}
                      </td>
                      <td>{step.verdict ?? step.error_type ?? '—'}</td>
                      <td>{step.latency_ms === null ? '—' : `${step.latency_ms.toFixed(0)} ms`}</td>
                      <td>{step.tokens_in ?? '—'} / {step.tokens_out ?? '—'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </CollapsibleContent>
    </Collapsible>
  )
}

function getErrorMessage(error: unknown): { message: string; suggestPrecomputed: boolean } {
  if (error instanceof ApiError) {
    return {
      message: error.message,
      suggestPrecomputed: error.status === 429 || error.status === 503,
    }
  }
  return {
    message: error instanceof Error ? error.message : 'Ha ocurrido un error inesperado.',
    suggestPrecomputed: false,
  }
}

function App() {
  const [serverState, setServerState] = useState<ServerState>('waking')
  const [startupError, setStartupError] = useState('')
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [scenarioId, setScenarioId] = useState('')
  const [question, setQuestion] = useState('')
  const [mode, setMode] = useState<AskMode>('precomputed')
  const [response, setResponse] = useState<AskResponse | null>(null)
  const [requestError, setRequestError] = useState('')
  const [suggestPrecomputed, setSuggestPrecomputed] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const connect = useCallback(async (signal?: AbortSignal) => {
    try {
      await waitForHealth(signal)
      const availableScenarios = await getScenarios(signal)
      setScenarios(availableScenarios)
      setServerState('ready')
      setScenarioId((current) => current || availableScenarios[0]?.scenario_id || '')
      setQuestion((current) => current || availableScenarios[0]?.question || '')
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      setServerState('error')
      setStartupError(error instanceof Error ? error.message : 'No se pudo conectar con el servidor.')
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    // La carga inicial sincroniza la UI con la API y actualiza el estado al resolver.
    // oxlint-disable-next-line react/set-state-in-effect
    void connect(controller.signal)
    return () => controller.abort()
  }, [connect])

  const selectedScenario = useMemo(
    () => scenarios.find((scenario) => scenario.scenario_id === scenarioId),
    [scenarioId, scenarios],
  )

  function chooseScenario(value: string) {
    setScenarioId(value)
    const nextScenario = scenarios.find((scenario) => scenario.scenario_id === value)
    if (nextScenario) setQuestion(nextScenario.question)
    setResponse(null)
    setRequestError('')
  }

  async function submitQuestion(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!scenarioId || !question.trim() || question.length > 500) return

    setIsSubmitting(true)
    setRequestError('')
    setSuggestPrecomputed(false)
    setResponse(null)
    try {
      setResponse(await postAsk({ scenario_id: scenarioId, question, mode }))
    } catch (error) {
      const formatted = getErrorMessage(error)
      setRequestError(formatted.message)
      setSuggestPrecomputed(formatted.suggestPrecomputed)
    } finally {
      setIsSubmitting(false)
    }
  }

  const responseStatus = response && STATUS_KEYS.has(response.status)
    ? response.status
    : undefined

  return (
    <TooltipProvider delayDuration={150}>
      <main className="app-shell">
        <div className="ambient ambient-one" aria-hidden="true" />
        <div className="ambient ambient-two" aria-hidden="true" />
        <div className="content-wrap">
          <header className="topbar">
            <a className="brand" href="#inicio" aria-label="CampaignPilot, inicio">
              <span className="brand-mark"><Activity size={20} strokeWidth={2.4} aria-hidden="true" /></span>
              <span>Campaign<span>Pilot</span></span>
            </a>
            <div className="topbar-note"><span className="online-dot" /> Demo analítica <span className="topbar-separator">/</span> ES</div>
          </header>

          <section className="hero" id="inicio">
            <div className="hero-kicker"><Sparkles size={14} aria-hidden="true" /> INTELIGENCIA PARA TU INVERSIÓN</div>
            <h1>Entiende qué mueve<br /><span>tus campañas.</span></h1>
            <p className="hero-subtitle">Agente analista de campañas: cada cifra sale de una herramienta y la comprueba un verificador.</p>
            <div className="trust-notice" role="note">
              <ShieldCheck size={17} aria-hidden="true" />
              <span><strong>Entorno seguro.</strong> Datos sintéticos; el agente analiza y recomienda, nunca actúa sobre tus campañas.</span>
            </div>
          </section>

          <div className="workspace-grid">
            <section className="question-column" aria-label="Consulta de campañas">
              {serverState === 'waking' && (
                <div className="server-banner" role="status" aria-live="polite">
                  <span className="loader-icon"><LoaderCircle size={18} /></span>
                  <div><strong>Despertando el servidor (30-60 s)…</strong><span>La demo gratuita puede tardar un momento en arrancar.</span></div>
                </div>
              )}
              {serverState === 'error' && (
                <div className="server-error" role="alert">
                  <AlertCircle size={20} aria-hidden="true" />
                  <div><strong>No se pudo conectar con CampaignPilot</strong><p>{startupError}</p>
                    <Button type="button" variant="outline" onClick={() => { setServerState('waking'); setStartupError(''); void connect() }}><RefreshCw size={15} /> Reintentar</Button>
                  </div>
                </div>
              )}

              <Card className="question-card">
                <CardHeader className="question-header">
                  <div className="step-indicator">01 <span>·</span> PREGUNTA</div>
                  <CardTitle>¿Qué está pasando?</CardTitle>
                  <CardDescription>Elige un escenario de ejemplo o escribe tu propia pregunta.</CardDescription>
                </CardHeader>
                <CardContent>
                  <form onSubmit={submitQuestion} className="question-form">
                    <div className="field-group">
                      <label className="field-label" id="scenario-label">Escenario</label>
                      <Select value={scenarioId} onValueChange={chooseScenario} disabled={serverState !== 'ready' || scenarios.length === 0}>
                        <SelectTrigger aria-labelledby="scenario-label" className="scenario-select">
                          <SelectValue placeholder={serverState === 'ready' ? 'Selecciona un escenario' : 'Conectando…'} />
                        </SelectTrigger>
                        <SelectContent>
                          {scenarios.map((scenario) => (
                            <SelectItem key={scenario.scenario_id} value={scenario.scenario_id}>
                              <span className="scenario-option"><span>{scenario.scenario_id}</span><span>{scenario.question}</span></span>
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      {selectedScenario && <div className="scenario-meta"><Badge variant="secondary">{selectedScenario.stratum}</Badge><span>{selectedScenario.question}</span></div>}
                    </div>

                    <div className="field-group">
                      <div className="field-label-row"><label className="field-label" htmlFor="campaign-question">Tu pregunta</label><span className={question.length > 500 ? 'char-count over-limit' : 'char-count'}>{question.length}<span> / 500</span></span></div>
                      <Textarea
                        id="campaign-question"
                        value={question}
                        onChange={(event) => setQuestion(event.target.value)}
                        maxLength={500}
                        placeholder="Ej.: ¿Por qué ha subido el CPA en Meta esta semana?"
                        rows={3}
                        disabled={serverState !== 'ready'}
                      />
                    </div>

                    <div className="form-footer">
                      <div className="field-group mode-field">
                        <label className="field-label" id="mode-label">Modo de análisis</label>
                        <Select value={mode} onValueChange={(value) => setMode(value as AskMode)}>
                          <SelectTrigger aria-labelledby="mode-label" className="mode-select"><SelectValue /></SelectTrigger>
                          <SelectContent>
                            <SelectItem value="precomputed"><span className="mode-option"><Check size={14} /> Precalculado</span></SelectItem>
                            <SelectItem value="live"><span className="mode-option"><Radio size={14} /> En vivo (límite diario)</span></SelectItem>
                          </SelectContent>
                        </Select>
                      </div>
                      <Button type="submit" size="lg" className="submit-button" disabled={serverState !== 'ready' || isSubmitting || !scenarioId || !question.trim()}>
                        {isSubmitting ? <><LoaderCircle className="spin" size={17} /> Analizando…</> : <>Analizar campaña <ArrowUpRight size={17} /></>}
                      </Button>
                    </div>
                    <p className="mode-footnote"><CircleHelp size={13} aria-hidden="true" /> El modo en vivo tiene un límite de uso diario. Las respuestas precalculadas están siempre disponibles.</p>
                  </form>
                </CardContent>
              </Card>
            </section>

            <section className="answer-column" aria-label="Resultado del análisis" aria-live="polite">
              {!response && !requestError && (
                <div className="answer-empty">
                  <div className="empty-graphic"><span className="empty-orbit orbit-a" /><span className="empty-orbit orbit-b" /><span className="empty-core"><Activity size={25} /></span></div>
                  <p className="empty-eyebrow">INSIGHTS CON EVIDENCIA</p>
                  <h2>Tu análisis aparecerá aquí</h2>
                  <p>Selecciona un escenario y lanza el análisis para descubrir qué hay detrás de tus métricas.</p>
                  <div className="empty-feature"><span><Check size={13} /></span> Diagnósticos verificados, sin cifras inventadas</div>
                </div>
              )}
              {isSubmitting && (
                <Card className="loading-card" role="status"><LoaderCircle className="spin" size={24} /><span>Revisando evidencias de campaña…</span></Card>
              )}
              {requestError && !isSubmitting && (
                <div className="request-error" role="alert">
                  <div className="error-icon"><AlertCircle size={21} /></div>
                  <div><strong>No se pudo completar el análisis</strong><p>{requestError}</p>
                    {suggestPrecomputed && <Button variant="outline" onClick={() => setMode('precomputed')}>Prueba el modo precalculado <ArrowUpRight size={14} /></Button>}
                  </div>
                </div>
              )}
              {response && !isSubmitting && (
                <div className="result-stack">
                  <Card className="result-card">
                    <CardHeader className="result-header">
                      <div className="result-overline"><span className="step-indicator">02 <span>·</span> RESULTADO</span><Badge variant="outline" className="mode-result"><span className={response.mode === 'live' ? 'mode-dot live' : 'mode-dot'} />{MODE_LABELS[response.mode]}</Badge></div>
                      <div className="result-title-row">
                        <CardTitle>Resumen del análisis</CardTitle>
                        {responseStatus && <Badge className={`status-badge ${getStatusTone(responseStatus)}`}>{getStatusLabel(responseStatus)}</Badge>}
                      </div>
                      <CardDescription>{response.scenario_id} <span className="dot-separator">·</span> {selectedScenario?.stratum ?? 'Escenario'}</CardDescription>
                    </CardHeader>
                    <CardContent>
                      {response.degraded_reason && <div className="degraded-note"><AlertCircle size={16} /><span>{response.degraded_reason}</span></div>}
                      <AnswerLines response={response} />
                      {response.actions.length > 0 && (
                        <div className="actions-block">
                          <p className="subsection-label">ACCIONES RECOMENDADAS</p>
                          <ul className="action-list">
                            {response.actions.map((action, index) => (
                              <li key={`${index}-${action}`}><span className="action-check"><Check size={14} /></span><span className="action-text">{action.replace(/\s*\(requiere aprobación humana\)\s*/i, '')}</span><Badge variant="secondary" className="approval-badge">requiere aprobación humana</Badge></li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                  <TracePanel trace={response.trace} />
                </div>
              )}
            </section>
          </div>

          <footer className="site-footer"><span>CampaignPilot <span className="footer-separator">·</span> Demo de análisis de campañas</span><span>Datos sintéticos <span className="footer-separator">·</span> Solo recomendaciones</span></footer>
        </div>
      </main>
    </TooltipProvider>
  )
}

export default App
