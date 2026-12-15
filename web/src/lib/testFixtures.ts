// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import { readFileSync } from 'node:fs'
import type { AskResponse } from './types'

/**
 * Fixtures congeladas: los 8 precalculados de la Fase 4, previos a T6.7.
 * Fijan casos concretos (abstención degradada, reintento del verificador…) que los
 * precalculados vivos ya no tienen; los vivos se comprueban con `loadLivePrecomputed`.
 */
export function loadScenario(scenarioId: string): AskResponse {
  const url = new URL(`./fixtures/precomputed/${scenarioId}.json`, import.meta.url)
  return JSON.parse(readFileSync(url, 'utf8')) as AskResponse
}

/** Precalculado vivo que sirve la API (`eval/precomputed/`). */
export function loadLivePrecomputed(scenarioId: string): AskResponse {
  const url = new URL(`../../../eval/precomputed/${scenarioId}.json`, import.meta.url)
  return JSON.parse(readFileSync(url, 'utf8')) as AskResponse
}
