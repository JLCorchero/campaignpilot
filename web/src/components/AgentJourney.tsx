import { AlertCircle, CheckCircle2, CircleDashed, Clock3, Wrench } from 'lucide-react'
import { buildJourney } from '@/lib/journey'
import { formatTraceValue, getStatusLabel } from '@/lib/format'
import type { AskResponse } from '@/lib/types'

interface AgentJourneyProps {
  response: AskResponse
  question: string
  highlightedEvidenceId: string | null
  pinnedEvidenceId: string | null
  onEvidenceHover: (evidenceId: string | null) => void
  onEvidenceClick: (evidenceId: string) => void
}

function Latency({ label }: { label: string | null }) {
  if (!label) return null
  return <span className="journey-latency"><Clock3 size={13} aria-hidden="true" />{label}</span>
}

function TechnicalDetails({ response, traceIndex }: { response: AskResponse; traceIndex: number }) {
  const step = response.trace[traceIndex]
  if (!step) return null
  return (
    <details className="journey-technical">
      <summary>Detalle técnico</summary>
      <dl>
        <div><dt>Argumentos completos</dt><dd><code>{formatTraceValue(step.args)}</code></dd></div>
        <div><dt>Proveedor / modelo</dt><dd>{step.provider ?? '—'} / {step.model ?? '—'}</dd></div>
        <div><dt>Tokens entrada / salida</dt><dd>{step.tokens_in ?? '—'} / {step.tokens_out ?? '—'}</dd></div>
        <div><dt>Veredicto</dt><dd>{step.verdict ?? '—'}</dd></div>
      </dl>
    </details>
  )
}

export function AgentJourney({ response, question, highlightedEvidenceId, pinnedEvidenceId, onEvidenceHover, onEvidenceClick }: AgentJourneyProps) {
  const journey = buildJourney(response)
  const toolTrace = response.trace.map((step, index) => ({ step, index })).filter(({ step }) => step.kind === 'tool')
  const synthesisTrace = response.trace.map((step, index) => ({ step, index })).filter(({ step }) => step.kind === 'synthesis')
  const hasRetried = journey.verifier.some((attempt) => attempt.retried)

  return (
    <section className="journey-panel" aria-labelledby="journey-panel-title">
      <header className="visual-panel-header journey-header">
        <div><p className="visual-eyebrow">TRAZABILIDAD</p><h2 id="journey-panel-title">Recorrido del agente</h2></div>
        <span className={`journey-mode${response.mode === 'precomputed' ? ' is-cached' : ''}`}>
          {response.mode === 'precomputed' ? 'Traza precalculada · caché' : 'Ejecución en vivo'}
        </span>
      </header>

      <ol className="journey-list">
        <li className="journey-step is-traversed">
          <span className="journey-node question-node" aria-hidden="true">?</span>
          <div className="journey-step-content">
            <div className="journey-step-heading"><h3>Pregunta</h3><Latency label={journey.question.latencyLabel} /></div>
            <p className="journey-question-text">{question || 'Pregunta analizada'}</p>
          </div>
        </li>

        <li className="journey-step is-traversed">
          <span className="journey-node tool-node" aria-hidden="true"><Wrench size={15} /></span>
          <div className="journey-step-content">
            <div className="journey-step-heading"><h3>Herramientas</h3><Latency label={journey.tools[0]?.latencyLabel ?? journey.evidence.latencyLabel} /></div>
            {journey.tools.length === 0 ? <p className="journey-muted">No se registraron llamadas a herramientas.</p> : (
              <ul className="journey-tool-list">
                {journey.tools.map((tool, index) => {
                  const trace = toolTrace[index]
                  return (
                    <li className={`journey-tool${tool.error ? ' has-error' : ''}`} key={`${tool.tool}-${index}`}>
                      <div className="journey-tool-title">
                        {tool.error ? <AlertCircle size={16} aria-hidden="true" /> : <Wrench size={14} aria-hidden="true" />}
                        <strong>{tool.tool}</strong>
                        <Latency label={tool.latencyLabel} />
                      </div>
                      {tool.error ? <p className="journey-error-text">Error de herramienta: {tool.error}</p> : <p className="journey-tool-verdict">Veredicto: {tool.verdict ?? 'sin veredicto'}</p>}
                      <pre className="journey-args">{tool.argsSummary}</pre>
                      {trace && <TechnicalDetails response={response} traceIndex={trace.index} />}
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </li>

        <li className="journey-step is-traversed">
          <span className="journey-node evidence-node" aria-hidden="true"><CheckCircle2 size={16} /></span>
          <div className="journey-step-content">
            <div className="journey-step-heading"><h3>Evidencias citadas y verificadas</h3><Latency label={journey.evidence.latencyLabel} /></div>
            {journey.evidence.evidenceIds.length === 0 ? <p className="journey-muted">La respuesta no cita evidencias.</p> : (
              <div className="journey-evidence-chips" aria-label="Evidencias citadas, sin atribución a una herramienta">
                {journey.evidence.evidenceIds.map((id) => (
                  <button
                    type="button"
                    className={`journey-evidence-chip${highlightedEvidenceId === id ? ' is-linked' : ''}${pinnedEvidenceId === id ? ' is-pinned' : ''}`}
                    key={id}
                    title={id}
                    aria-label={`Evidencia citada ${id}. ${pinnedEvidenceId === id ? 'Fijada; pulsa para soltar.' : 'Pulsa para fijar.'}`}
                    aria-pressed={pinnedEvidenceId === id}
                    onMouseEnter={() => onEvidenceHover(id)}
                    onMouseLeave={() => onEvidenceHover(null)}
                    onFocus={() => onEvidenceHover(id)}
                    onBlur={() => onEvidenceHover(null)}
                    onClick={() => onEvidenceClick(id)}
                  >{id}</button>
                ))}
              </div>
            )}
          </div>
        </li>

        <li className="journey-step is-traversed">
          <span className="journey-node verifier-node" aria-hidden="true"><CircleDashed size={17} /></span>
          <div className="journey-step-content">
            <div className="journey-step-heading"><h3>Verificador</h3><Latency label={journey.verifier[0]?.latencyLabel ?? journey.answer.latencyLabel} /></div>
            {journey.verifier.length === 0 ? <p className="journey-muted">No hay intentos de síntesis registrados.</p> : (
              <div className="verifier-attempts">
                {journey.verifier.map((attempt, index) => {
                  const trace = synthesisTrace[index]
                  const retryLabel = attempt.retried && attempt.verdict === 'verificado' ? 'verificado tras reintento' : attempt.verdict ?? 'sin veredicto'
                  return (
                    <div className={`verifier-attempt${attempt.retried ? ' is-retry' : ''}`} key={`verifier-${index}`}>
                      <span className={`verifier-seal${attempt.verdict === 'verificado' ? '' : ' is-rejected'}`}>
                        {attempt.verdict === 'verificado'
                          ? <CheckCircle2 size={15} aria-hidden="true" />
                          : <AlertCircle size={15} aria-hidden="true" />}
                        {retryLabel.replaceAll('_', ' ')}
                      </span>
                      <Latency label={attempt.latencyLabel} />
                      {trace && <TechnicalDetails response={response} traceIndex={trace.index} />}
                    </div>
                  )
                })}
              </div>
            )}
            {hasRetried && <p className="journey-retry-note">El verificador pidió una nueva síntesis antes de aceptar la respuesta.</p>}
          </div>
        </li>

        <li className="journey-step is-traversed answer-step">
          <span className="journey-node answer-node" aria-hidden="true"><CheckCircle2 size={16} /></span>
          <div className="journey-step-content">
            <div className="journey-step-heading"><h3>Respuesta</h3><Latency label={journey.answer.latencyLabel} /></div>
            <div className="journey-answer-meta"><span className={`journey-status status-${journey.answer.status}`}>{getStatusLabel(journey.answer.status)}</span><span>{journey.answer.actionCount} acciones recomendadas</span></div>
            {journey.answer.degradedReason && <p className="journey-degraded"><AlertCircle size={14} aria-hidden="true" />Motivo: {journey.answer.degradedReason}</p>}
            {journey.answer.status !== 'answered' && !journey.answer.degradedReason && <p className="journey-muted">Respuesta sin diagnóstico accionable.</p>}
          </div>
        </li>
      </ol>
    </section>
  )
}
