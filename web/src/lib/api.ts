import type {
  AskRequest,
  AskResponse,
  HealthResponse,
  Scenario,
} from './types'

const DEFAULT_API_URL = 'http://localhost:7860'
const HEALTH_RETRY_MS = 5_000
const HEALTH_TIMEOUT_MS = 90_000

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function getApiBaseUrl(): string {
  return (import.meta.env.VITE_API_URL || DEFAULT_API_URL).replace(/\/$/, '')
}

async function requestJson<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, init)
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw error
    }
    throw new Error('No se pudo conectar con el servidor. Comprueba tu conexión e inténtalo de nuevo.')
  }

  if (!response.ok) {
    let detail = `La solicitud ha fallado (${response.status}).`
    try {
      const body: unknown = await response.json()
      if (
        typeof body === 'object' &&
        body !== null &&
        'detail' in body
      ) {
        const value = body.detail
        detail = Array.isArray(value)
          ? value
              .map((item) =>
                typeof item === 'object' && item !== null && 'msg' in item
                  ? String(item.msg)
                  : String(item),
              )
              .join(' ')
          : String(value)
      }
    } catch {
      // Si el servidor no devuelve JSON, se conserva el mensaje por defecto.
    }
    throw new ApiError(response.status, detail)
  }

  return (await response.json()) as T
}

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/api/health', { signal })
}

export function getScenarios(signal?: AbortSignal): Promise<Scenario[]> {
  return requestJson<Scenario[]>('/api/scenarios', { signal })
}

export function postAsk(body: AskRequest): Promise<AskResponse> {
  return requestJson<AskResponse>('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

function wait(milliseconds: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('La espera se ha cancelado.', 'AbortError'))
      return
    }
    const timer = window.setTimeout(resolve, milliseconds)
    signal?.addEventListener(
      'abort',
      () => {
        window.clearTimeout(timer)
        reject(new DOMException('La espera se ha cancelado.', 'AbortError'))
      },
      { once: true },
    )
  })
}

export async function waitForHealth(
  signal?: AbortSignal,
  retryMs = HEALTH_RETRY_MS,
  timeoutMs = HEALTH_TIMEOUT_MS,
): Promise<void> {
  const deadline = Date.now() + timeoutMs
  let lastError: unknown

  while (Date.now() < deadline) {
    if (signal?.aborted) {
      throw new DOMException('La comprobación se ha cancelado.', 'AbortError')
    }
    try {
      const response = await getHealth(signal)
      if (response.status === 'ok') return
      lastError = new Error('El servidor todavía no está disponible.')
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') throw error
      lastError = error
    }
    await wait(Math.min(retryMs, Math.max(0, deadline - Date.now())), signal)
  }

  throw new Error(
    lastError instanceof Error
      ? `No se pudo despertar el servidor en 90 segundos. ${lastError.message}`
      : 'No se pudo despertar el servidor en 90 segundos.',
  )
}
