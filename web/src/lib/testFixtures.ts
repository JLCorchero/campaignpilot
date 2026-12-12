// @ts-expect-error El tsconfig de la UI excluye tipos Node; Node 26 ejecuta el test nativamente.
import { readFileSync } from 'node:fs'
import type { AskResponse } from './types'

export function loadScenario(scenarioId: string): AskResponse {
  const url = new URL(`../../../eval/precomputed/${scenarioId}.json`, import.meta.url)
  return JSON.parse(readFileSync(url, 'utf8')) as AskResponse
}
