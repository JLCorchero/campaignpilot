import { useCallback, useEffect, useLayoutEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  ArrowUpRight,
  Check,
  CheckCircle2,
  CircleHelp,
  Clipboard,
  LoaderCircle,
  Moon,
  Radio,
  RefreshCw,
  ShieldCheck,
  Sun,
} from 'lucide-react'
import { AgentJourney } from '@/components/AgentJourney'
import { BenchmarkView } from '@/components/BenchmarkView'
import { BrandMark } from '@/components/BrandMark'
import { EvidencePanel } from '@/components/EvidencePanel'
import { HeadlineChart } from '@/components/HeadlineChart'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { AI_TRANSPARENCY_NOTICE } from '@/lib/aiNotice'
import { ApiError, getScenarios, postAsk, waitForHealth } from '@/lib/api'
import { actionClipboardText } from '@/lib/actions'
import { auditStamp } from '@/lib/auditStamp'
import { findEvidence, getStatusLabel } from '@/lib/format'
import { selectHeadline } from '@/lib/headline'
import { segmentDisplay } from '@/lib/segmentDisplay'
import { isSubmitShortcut } from '@/lib/shortcuts'
import { stratumLabel } from '@/lib/scenarioLabels'
import { resolveInitialTheme, THEME_STORAGE_KEY } from '@/lib/theme'
import type { AnswerStatus, AskMode, AskResponse, Scenario, Segment } from '@/lib/types'
import './App.css'

type ServerState = 'waking' | 'ready' | 'error'
type AppView = 'analyst' | 'benchmark'
type ResultTab = 'evidence' | 'journey'
type Theme = 'dark' | 'light'

const STATUS_KEYS = new Set<AnswerStatus>([
  'answered',
  'no_anomaly',
  'insufficient_data',
  'out_of_scope',
])

function readStoredTheme(): string | null {
  try {
    return window.localStorage.getItem(THEME_STORAGE_KEY)
  } catch {
    return null
  }
}

function evidenceDescription(evidence: NonNullable<ReturnType<typeof findEvidence>>): string {
  return `${evidence.metric} · ${evidence.entity} · ${evidence.period} · ${evidence.evidence_id}`
}

function EvidenceText({ text, evidenceId, evidences, highlightedEvidenceId, pinnedEvidenceId, showMarkers, onEvidenceHover, onEvidenceClick }: {
  text: string
  evidenceId: string | null
  evidences: AskResponse['evidences']
  highlightedEvidenceId: string | null
  pinnedEvidenceId: string | null
  showMarkers: boolean
  onEvidenceHover: (evidenceId: string | null) => void
  onEvidenceClick: (evidenceId: string) => void
}) {
  const evidence = findEvidence(evidences, evidenceId)
  if (!evidence || !evidenceId) return <>{text}</>
  const displayText = segmentDisplay({ text, evidence_id: evidenceId }, showMarkers)
  const isPinned = pinnedEvidenceId === evidenceId

  return (
    <button
      type="button"
      className={`evidence-highlight${highlightedEvidenceId === evidenceId ? ' is-linked' : ''}${showMarkers ? ' marker-text' : ''}`}
      aria-label={`${displayText}. Evidencia: ${evidenceDescription(evidence)}. ${isPinned ? 'Fijada; pulsa para soltar.' : 'Pulsa para fijar.'}`}
      aria-pressed={isPinned}
      title={`${evidenceId} · ${evidenceDescription(evidence)}`}
      onMouseEnter={() => onEvidenceHover(evidenceId)}
      onMouseLeave={() => onEvidenceHover(null)}
      onFocus={() => onEvidenceHover(evidenceId)}
      onBlur={() => onEvidenceHover(null)}
      onClick={() => onEvidenceClick(evidenceId)}
    >
      {showMarkers
        ? <code>{displayText}</code>
        : displayText}
    </button>
  )
}

function AnswerLines({ response, highlightedEvidenceId, pinnedEvidenceId, showMarkers, onEvidenceHover, onEvidenceClick }: {
  response: AskResponse
  highlightedEvidenceId: string | null
  pinnedEvidenceId: string | null
  showMarkers: boolean
  onEvidenceHover: (evidenceId: string | null) => void
  onEvidenceClick: (evidenceId: string) => void
}) {
  const segmentLines = response.segments ?? []
  const hasSegments = segmentLines.some((line) => line.length > 0)
  if (!hasSegments) {
    return <div className="answer-copy">{response.text_lines.map((line, index) => <p key={`${index}-${line}`}>{line}</p>)}</div>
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
              highlightedEvidenceId={highlightedEvidenceId}
              pinnedEvidenceId={pinnedEvidenceId}
              showMarkers={showMarkers}
              onEvidenceHover={onEvidenceHover}
              onEvidenceClick={onEvidenceClick}
            />
          ))}
        </p>
      ))}
    </div>
  )
}

function getErrorMessage(error: unknown): { message: string; suggestPrecomputed: boolean } {
  if (error instanceof ApiError) {
    return { message: error.message, suggestPrecomputed: error.status === 429 || error.status === 503 }
  }
  return {
    message: error instanceof Error ? error.message : 'Ha ocurrido un error inesperado.',
    suggestPrecomputed: false,
  }
}

function StatusMark({ status, error = false }: { status?: AnswerStatus; error?: boolean }) {
  if (error) return <AlertCircle size={15} aria-hidden="true" />
  if (status === 'answered' || status === 'no_anomaly') return <ShieldCheck size={15} aria-hidden="true" />
  if (status === 'insufficient_data' || status === 'out_of_scope') return <CircleHelp size={15} aria-hidden="true" />
  return <AlertCircle size={15} aria-hidden="true" />
}

function App() {
  const [serverState, setServerState] = useState<ServerState>('waking')
  const [startupError, setStartupError] = useState('')
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [scenarioId, setScenarioId] = useState('')
  const [question, setQuestion] = useState('')
  const [mode, setMode] = useState<AskMode>('precomputed')
  const [response, setResponse] = useState<AskResponse | null>(null)
  const [submittedQuestion, setSubmittedQuestion] = useState('')
  const [requestError, setRequestError] = useState('')
  const [suggestPrecomputed, setSuggestPrecomputed] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [hoveredEvidenceId, setHoveredEvidenceId] = useState<string | null>(null)
  const [pinnedEvidenceId, setPinnedEvidenceId] = useState<string | null>(null)
  const [showMarkers, setShowMarkers] = useState(false)
  const [activeView, setActiveView] = useState<AppView>('analyst')
  const [activeTab, setActiveTab] = useState<ResultTab>('evidence')
  const [copiedAction, setCopiedAction] = useState<number | null>(null)
  const [theme, setTheme] = useState<Theme>(() => resolveInitialTheme(readStoredTheme(), null))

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

  useLayoutEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    document.documentElement.style.colorScheme = theme
  }, [theme])

  useEffect(() => {
    if (!pinnedEvidenceId) return
    const releaseOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setPinnedEvidenceId(null)
    }
    window.addEventListener('keydown', releaseOnEscape)
    return () => window.removeEventListener('keydown', releaseOnEscape)
  }, [pinnedEvidenceId])

  const selectedScenario = useMemo(
    () => scenarios.find((scenario) => scenario.scenario_id === scenarioId),
    [scenarioId, scenarios],
  )
  const highlightedEvidenceId = pinnedEvidenceId ?? hoveredEvidenceId

  function clearResult() {
    setResponse(null)
    setRequestError('')
    setSubmittedQuestion('')
    setHoveredEvidenceId(null)
    setPinnedEvidenceId(null)
    setCopiedAction(null)
  }

  async function runAnalysis(nextScenarioId: string, nextQuestion: string, nextMode: AskMode) {
    if (!nextScenarioId || !nextQuestion.trim() || nextQuestion.length > 500) return
    setIsSubmitting(true)
    setRequestError('')
    setSuggestPrecomputed(false)
    setResponse(null)
    setSubmittedQuestion(nextQuestion)
    setHoveredEvidenceId(null)
    setPinnedEvidenceId(null)
    try {
      setResponse(await postAsk({ scenario_id: nextScenarioId, question: nextQuestion, mode: nextMode }))
    } catch (error) {
      const formatted = getErrorMessage(error)
      setRequestError(formatted.message)
      setSuggestPrecomputed(formatted.suggestPrecomputed)
    } finally {
      setIsSubmitting(false)
    }
  }

  function chooseScenario(nextScenario: Scenario) {
    setScenarioId(nextScenario.scenario_id)
    setQuestion(nextScenario.question)
    clearResult()
    if (mode === 'precomputed') void runAnalysis(nextScenario.scenario_id, nextScenario.question, 'precomputed')
  }

  function submitQuestion(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void runAnalysis(scenarioId, question, mode)
  }

  function toggleTheme() {
    const nextTheme: Theme = theme === 'dark' ? 'light' : 'dark'
    setTheme(nextTheme)
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, nextTheme)
    } catch {
      // La preferencia sigue activa en esta sesión aunque el navegador bloquee el almacenamiento.
    }
  }

  function toggleEvidencePin(evidenceId: string) {
    setPinnedEvidenceId((current) => current === evidenceId ? null : evidenceId)
  }

  async function copyAction(action: string, index: number) {
    try {
      await navigator.clipboard.writeText(actionClipboardText(action))
      setCopiedAction(index)
    } catch {
      setCopiedAction(null)
    }
  }

  function handleViewTabKeyDown(event: React.KeyboardEvent<HTMLDivElement>) {
    if (
      event.key !== 'ArrowLeft'
      && event.key !== 'ArrowRight'
      && event.key !== 'Home'
      && event.key !== 'End'
    ) {
      return
    }
    event.preventDefault()
    let nextView: AppView
    if (event.key === 'Home') {
      nextView = 'analyst'
    } else if (event.key === 'End') {
      nextView = 'benchmark'
    } else {
      nextView = activeView === 'analyst' ? 'benchmark' : 'analyst'
    }
    setActiveView(nextView)
    document.getElementById(`app-tab-${nextView}`)?.focus()
  }

  function handleTabKeyDown(event: React.KeyboardEvent<HTMLDivElement>) {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
    event.preventDefault()
    const nextTab: ResultTab = activeTab === 'evidence' ? 'journey' : 'evidence'
    setActiveTab(nextTab)
    document.getElementById(`result-tab-${nextTab}`)?.focus()
  }

  const responseStatus = response && STATUS_KEYS.has(response.status) ? response.status : undefined
  const headline = useMemo(() => (response ? selectHeadline(response) : null), [response])
  const serverLabel = serverState === 'ready' ? 'Servidor disponible' : serverState === 'error' ? 'Servidor no disponible' : 'Arranque en frío · hasta 90 s'

  return (
    <div className="app-shell">
      <a className="skip-link" href="#contenido">Saltar al contenido</a>
      <header className="topbar">
        <a
          className="brand"
          href="#inicio"
          aria-label="CampaignPilot, inicio"
          onClick={() => setActiveView('analyst')}
        >
          <span className="brand-mark"><BrandMark size={19} /></span>
          <span className="brand-name">Campaign<span>Pilot</span></span>
        </a>
        <span className="topbar-product">AUDITORÍA DE CAMPAÑAS</span>
        <div className="view-tabs" data-active={activeView} role="tablist" aria-label="Vistas principales" onKeyDown={handleViewTabKeyDown}>
          <button
            type="button"
            id="app-tab-analyst"
            role="tab"
            aria-selected={activeView === 'analyst'}
            aria-controls="app-panel-analyst"
            tabIndex={activeView === 'analyst' ? 0 : -1}
            onClick={() => setActiveView('analyst')}
          >
            Analista
          </button>
          <button
            type="button"
            id="app-tab-benchmark"
            role="tab"
            aria-selected={activeView === 'benchmark'}
            aria-controls="app-panel-benchmark"
            tabIndex={activeView === 'benchmark' ? 0 : -1}
            onClick={() => setActiveView('benchmark')}
          >
            Benchmark
          </button>
        </div>
        <div className="topbar-controls">
          <div className={`server-state state-${serverState}`} role="status" aria-live="polite">
            {serverState === 'waking' ? <LoaderCircle className="spin" size={14} aria-hidden="true" /> : serverState === 'ready' ? <CheckCircle2 size={14} aria-hidden="true" /> : <AlertCircle size={14} aria-hidden="true" />}
            <span>{serverLabel}</span>
          </div>
          <div className="mode-switch" role="group" aria-label="Modo de análisis">
            <button type="button" className={mode === 'precomputed' ? 'is-active' : ''} aria-pressed={mode === 'precomputed'} onClick={() => setMode('precomputed')}>
              <Check size={14} aria-hidden="true" /><span>Precalculado</span>
            </button>
            <button type="button" className={mode === 'live' ? 'is-active' : ''} aria-pressed={mode === 'live'} onClick={() => setMode('live')}>
              <Radio size={14} aria-hidden="true" /><span>En vivo</span>
            </button>
          </div>
          <Button type="button" variant="outline" size="icon" className="theme-toggle" onClick={toggleTheme} aria-label={`Cambiar a tema ${theme === 'dark' ? 'claro' : 'oscuro'}`} title={`Tema ${theme === 'dark' ? 'oscuro' : 'claro'}`}>
            {theme === 'dark' ? <Sun size={17} aria-hidden="true" /> : <Moon size={17} aria-hidden="true" />}
          </Button>
        </div>
      </header>

      <div className="ai-notice-bar" role="note" aria-label="Aviso de transparencia de IA">
        <ShieldCheck size={15} aria-hidden="true" />
        <span>{AI_TRANSPARENCY_NOTICE}</span>
      </div>

      <main id="contenido" tabIndex={-1}>
      <div
        id="app-panel-analyst"
        role="tabpanel"
        aria-labelledby="app-tab-analyst"
        hidden={activeView !== 'analyst'}
      >
      {(serverState === 'waking' || serverState === 'error') && (
        <div className={`startup-banner ${serverState === 'error' ? 'is-error' : ''}`} role={serverState === 'error' ? 'alert' : 'status'}>
          {serverState === 'waking' ? <LoaderCircle className="spin" size={16} aria-hidden="true" /> : <AlertCircle size={16} aria-hidden="true" />}
          <span>{serverState === 'waking' ? 'El espacio gratuito puede tardar hasta 90 segundos en arrancar.' : startupError}</span>
          {serverState === 'error' && <Button type="button" variant="outline" size="sm" onClick={() => { setServerState('waking'); setStartupError(''); void connect() }}><RefreshCw size={14} aria-hidden="true" /> Reintentar</Button>}
        </div>
      )}

      <div className="workspace-grid" id="inicio">
        <aside className="control-column" aria-label="Consulta de campañas">
          <section className="panel scenario-panel" aria-labelledby="scenario-title">
            <header className="panel-heading">
              <span className="panel-index">01</span>
              <div><p className="eyebrow">SELECCIÓN DE CONTEXTO</p><h1 id="scenario-title">Escenarios</h1></div>
              <span className="scenario-count">{scenarios.length.toString().padStart(2, '0')}</span>
            </header>
            <div className="scenario-feed" role="group" aria-label="Feed de escenarios">
              {scenarios.map((scenario, index) => (
                <button
                  type="button"
                  key={scenario.scenario_id}
                  className={`scenario-item${scenarioId === scenario.scenario_id ? ' is-selected' : ''}`}
                  aria-pressed={scenarioId === scenario.scenario_id}
                  disabled={serverState !== 'ready' || isSubmitting}
                  onClick={() => chooseScenario(scenario)}
                >
                  <span className="scenario-number" aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
                  <span className="scenario-content">
                    <span className="scenario-item-meta"><span className="scenario-id">{scenario.scenario_id}</span><span className="stratum-chip">{stratumLabel(scenario.stratum)}</span></span>
                    <span className="scenario-question">{scenario.question}</span>
                  </span>
                </button>
              ))}
              {scenarios.length === 0 && <p className="feed-empty">{serverState === 'ready' ? 'No hay escenarios disponibles.' : 'Cargando escenarios…'}</p>}
            </div>
          </section>

          <section className="panel question-panel" aria-labelledby="question-title">
            <header className="panel-heading compact-heading">
              <span className="panel-index">02</span>
              <div><p className="eyebrow">CONSULTA</p><h2 id="question-title">Pregunta de análisis</h2></div>
            </header>
            <form onSubmit={submitQuestion} className="question-form">
              <div className="field-label-row"><label className="field-label" htmlFor="campaign-question">Tu pregunta</label><span className={question.length >= 500 ? 'char-count over-limit' : 'char-count'}>{question.length}<span> / 500</span></span></div>
              <Textarea
                id="campaign-question"
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (isSubmitShortcut(event)) {
                    event.preventDefault()
                    void runAnalysis(scenarioId, question, mode)
                  }
                }}
                maxLength={500}
                placeholder="Ej.: ¿Por qué ha subido el CPA en Meta esta semana?"
                rows={4}
                disabled={serverState !== 'ready'}
              />
              <div className="submit-row">
                <Button type="submit" size="lg" className="submit-button" disabled={serverState !== 'ready' || isSubmitting || !scenarioId || !question.trim()}>
                  {isSubmitting ? <><LoaderCircle className="spin" size={16} aria-hidden="true" /> Analizando…</> : <>Lanzar análisis <ArrowUpRight size={16} aria-hidden="true" /></>}
                </Button>
                <span className="shortcut-hint" aria-label="Atajo de teclado: Command o Control más Enter">⌘/Ctrl + Enter</span>
              </div>
              <p className="mode-footnote"><CircleHelp size={14} aria-hidden="true" />{mode === 'live' ? 'En vivo consume cuota diaria; el envío siempre es manual.' : 'Precalculado muestra la respuesta guardada del escenario. Para usar tu propia pregunta, cambia a En vivo.'}</p>
            </form>
          </section>
        </aside>

        <section className="result-column" aria-label="Resultado del análisis" aria-live="polite">
          {isSubmitting && <div className="panel loading-panel" role="status"><LoaderCircle className="spin" size={21} aria-hidden="true" /><span>Consultando herramientas y verificando evidencias…</span></div>}
          {requestError && !isSubmitting && (
            <div className="panel request-error" role="alert">
              <div className="status-heading status-error"><StatusMark error /><div><span className="eyebrow">ANÁLISIS INTERRUMPIDO</span><h3>No se pudo completar</h3></div></div>
              <p>{requestError}</p>
              {suggestPrecomputed && <Button type="button" variant="outline" onClick={() => setMode('precomputed')}>Usar modo precalculado <ArrowUpRight size={14} aria-hidden="true" /></Button>}
            </div>
          )}
          {!response && !requestError && !isSubmitting && (
            <div className="panel empty-result">
              <span className="empty-mark"><BrandMark size={22} /></span>
              <p className="eyebrow">LISTO PARA ANALIZAR</p>
              <h3>El diagnóstico aparecerá aquí</h3>
              <p>Selecciona un escenario para iniciar el análisis precalculado, o cambia a modo en vivo y envía tu pregunta manualmente.</p>
              <div className="empty-proof"><CheckCircle2 size={15} aria-hidden="true" /> Respuestas verificadas y enlazadas a evidencia</div>
            </div>
          )}

          {response && !isSubmitting && (
            <div className="result-stack">
              <article className="panel diagnosis-panel">
                <header className="diagnosis-header">
                  <div className="diagnosis-title-row">
                    <div className="diagnosis-title-group">
                      <h2>{response.scenario_id}</h2>
                      <span className="diagnosis-stratum">{stratumLabel(selectedScenario?.stratum ?? 'Escenario')}</span>
                    </div>
                    {responseStatus && (
                      <span className={`status-label status-${responseStatus === 'answered' || responseStatus === 'no_anomaly' ? 'verified' : 'caution'}`}>
                        <StatusMark status={responseStatus} />
                        {getStatusLabel(responseStatus)}
                      </span>
                    )}
                  </div>
                  <p className="diagnosis-compact-line" aria-label="Sello de auditoría">
                    {auditStamp(response)
                      .filter((item) => item.label !== 'Estado')
                      .map((item, index) => (
                        <span key={item.label}>
                          {index > 0 && <span className="diagnosis-compact-sep" aria-hidden="true"> · </span>}
                          <span>{item.label}: <strong>{item.value}</strong></span>
                        </span>
                      ))}
                  </p>
                </header>
                <div className="diagnosis-body">
                  {response.degraded_reason && <div className="degraded-note"><AlertCircle size={15} aria-hidden="true" /><span>{response.degraded_reason}</span></div>}
                  {headline && (
                    <HeadlineChart
                      response={response}
                      headline={headline}
                      highlightedEvidenceId={highlightedEvidenceId}
                      pinnedEvidenceId={pinnedEvidenceId}
                      onEvidenceHover={setHoveredEvidenceId}
                      onEvidenceClick={toggleEvidencePin}
                    />
                  )}
                  <div className="answer-tools">
                    <span className="answer-tools-label">RESPUESTA</span>
                    <button type="button" className={`marker-toggle${showMarkers ? ' is-active' : ''}`} aria-pressed={showMarkers} onClick={() => setShowMarkers((current) => !current)}>
                      <span className="marker-glyph">{'{ev_N}'}</span>{showMarkers ? 'Ocultar marcadores' : 'Mostrar marcadores'}
                    </button>
                  </div>
                  <AnswerLines
                    response={response}
                    highlightedEvidenceId={highlightedEvidenceId}
                    pinnedEvidenceId={pinnedEvidenceId}
                    showMarkers={showMarkers}
                    onEvidenceHover={setHoveredEvidenceId}
                    onEvidenceClick={toggleEvidencePin}
                  />
                  {pinnedEvidenceId && <p className="pin-hint" role="status">Evidencia {pinnedEvidenceId} fijada. Pulsa de nuevo o Esc para soltar.</p>}
                  {response.actions.length > 0 && (
                    <div className="actions-block">
                      <div className="actions-heading"><p className="eyebrow">SIGUIENTE PASO SUGERIDO</p><span>Solo recomendación</span></div>
                      <ul className="action-list">
                        {response.actions.map((action, index) => (
                          <li className="action-item" key={`${index}-${action}`}>
                            <span className="action-icon" aria-hidden="true"><ArrowUpRight size={15} /></span>
                            <span className="action-text">{action.replace(/\s*\(requiere aprobación humana\)\s*/i, '')}</span>
                            <span className="human-decision"><CircleHelp size={13} aria-hidden="true" />Requiere decisión humana</span>
                            <Button type="button" variant="outline" size="sm" className="copy-action" onClick={() => void copyAction(action, index)} aria-label={copiedAction === index ? 'Acción copiada' : 'Copiar acción'}>
                              {copiedAction === index ? <Check size={14} aria-hidden="true" /> : <Clipboard size={14} aria-hidden="true" />}
                              {copiedAction === index ? 'Copiada' : 'Copiar acción'}
                            </Button>
                          </li>
                        ))}
                      </ul>
                      <span className="sr-only" aria-live="polite">{copiedAction !== null ? 'Acción copiada al portapapeles.' : ''}</span>
                    </div>
                  )}
                </div>
              </article>

              <div className="result-tabs" data-active={activeTab} role="tablist" aria-label="Detalles del análisis" onKeyDown={handleTabKeyDown}>
                <button type="button" id="result-tab-evidence" role="tab" aria-selected={activeTab === 'evidence'} aria-controls="result-panel-evidence" tabIndex={activeTab === 'evidence' ? 0 : -1} onClick={() => setActiveTab('evidence')}>
                  Evidencias <span>{response.evidences.length.toString().padStart(2, '0')}</span>
                </button>
                <button type="button" id="result-tab-journey" role="tab" aria-selected={activeTab === 'journey'} aria-controls="result-panel-journey" tabIndex={activeTab === 'journey' ? 0 : -1} onClick={() => setActiveTab('journey')}>
                  Recorrido del agente
                </button>
              </div>
              <div id="result-panel-evidence" role="tabpanel" aria-labelledby="result-tab-evidence" hidden={activeTab !== 'evidence'}>
                <EvidencePanel
                  response={response}
                  highlightedEvidenceId={highlightedEvidenceId}
                  pinnedEvidenceId={pinnedEvidenceId}
                  onEvidenceHover={setHoveredEvidenceId}
                  onEvidenceClick={toggleEvidencePin}
                />
              </div>
              <div id="result-panel-journey" role="tabpanel" aria-labelledby="result-tab-journey" hidden={activeTab !== 'journey'}>
                <AgentJourney
                  response={response}
                  question={submittedQuestion || question}
                  highlightedEvidenceId={highlightedEvidenceId}
                  pinnedEvidenceId={pinnedEvidenceId}
                  onEvidenceHover={setHoveredEvidenceId}
                  onEvidenceClick={toggleEvidencePin}
                />
              </div>
            </div>
          )}
        </section>
      </div>
      </div>

      <div
        id="app-panel-benchmark"
        role="tabpanel"
        aria-labelledby="app-tab-benchmark"
        hidden={activeView !== 'benchmark'}
      >
        {activeView === 'benchmark' && <BenchmarkView />}
      </div>
      </main>

      <footer className="site-footer"><span><strong>CampaignPilot</strong><span className="footer-divider">/</span> Análisis de campañas pagadas</span><span>Datos sintéticos · Solo recomienda; no ejecuta</span></footer>
    </div>
  )
}

export default App
