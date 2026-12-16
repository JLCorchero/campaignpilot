// Cifras reales. Fuentes:
// - CPA, conversiones y CVR semanales de Meta: mundo sintético de sc_007 en DuckDB
//   (eval/scenarios/scenarios_v0.yaml, materialize + load_world), canal meta.
// - Evidencias ev_N: eval/precomputed/sc_007.json.
// - Benchmark: web/public/benchmark.json (main = test n = 70; frontier = n = 30).

export const CPA_WEEKS = [
  {wk: 'W30', v: 21.88}, {wk: 'W31', v: 19.66}, {wk: 'W32', v: 20.2},
  {wk: 'W33', v: 22.37}, {wk: 'W34', v: 22.82}, {wk: 'W35', v: 21.87},
  {wk: 'W36', v: 24.89}, {wk: 'W37', v: 21.74}, {wk: 'W38', v: 21.97},
  {wk: 'W39', v: 22.23}, {wk: 'W40', v: 20.26}, {wk: 'W41', v: 21.57},
  {wk: 'W42', v: 21.3}, {wk: 'W43', v: 21.04}, {wk: 'W44', v: 21.09},
  {wk: 'W45', v: 21.19}, {wk: 'W46', v: 20.88}, {wk: 'W47', v: 22.7},
  {wk: 'W48', v: 60.24},
] as const;

export const CONV_WEEKS = [
  {wk: 'W40', v: 316}, {wk: 'W41', v: 298}, {wk: 'W42', v: 299},
  {wk: 'W43', v: 311}, {wk: 'W44', v: 304}, {wk: 'W45', v: 302},
  {wk: 'W46', v: 309}, {wk: 'W47', v: 282}, {wk: 'W48', v: 116},
] as const;

export const EV = {
  cpaNow: '60,24 €', // ev_1
  cpaPrev: '22,70 €', // ev_2
  convDelta: '−166', // ev_11
  cvrDelta: '−1,10 pp', // ev_19
  cpcNow: '0,47 €', // ev_13
  cpcPrev: '0,43 €', // ev_14
} as const;

// CVR semanal de Meta (DuckDB): 1,876 % y 0,774 %.
export const CVR = {prev: 1.876, now: 0.774} as const;

export const BENCH = {
  // main · Claude Haiku 5.5 · test n = 70
  bars: [
    {sys: 'A', label: 'Agente con herramientas', rate: 77.1, err: '0,0 %', ok: true},
    {sys: 'B', label: 'Text-to-SQL', rate: 75.7, err: '6,6 %', ok: false},
    {sys: 'C', label: 'Pipeline fijo', rate: 47.1, err: '0,0 %', ok: true},
  ],
  r1: {diff: '+30,0 pp', ci: 'IC95 [+17,1; +42,9]'},
  costA: '0,0076 $',
  // frontier · n = 30 · coste total de la ejecución (USD) y tarea resuelta (%)
  pareto: [
    // No dominado solo porque reutilizó la caché (declaración cache_gpt_oss_b): se pinta aparte.
    {id: 'gpt-oss · B', cost: 0.0278, rate: 13.3, front: false, cached: true},
    {id: 'gpt-oss · C', cost: 0.03, rate: 46.7, front: true},
    {id: 'Haiku · C', cost: 0.037, rate: 46.7, front: false},
    {id: 'gpt-oss · A', cost: 0.1052, rate: 43.3, front: false},
    {id: 'Haiku · A', cost: 0.1777, rate: 73.3, front: true},
    {id: 'Haiku · B', cost: 0.3339, rate: 73.3, front: false},
    {id: 'Opus · A', cost: 6.1639, rate: 86.7, front: true},
    {id: 'Opus · B', cost: 10.4105, rate: 83.3, front: false},
  ],
} as const;

export const C = {
  bg: '#11100F',
  surface: '#181614',
  raised: '#211E1B',
  line: '#2E2A26',
  text: '#F4EFE6',
  muted: '#A69D91',
  accent: '#FF5A1F',
  ok: '#22C55E',
  warn: '#EAB308',
  blue: '#3A8FD0',
} as const;

export const F = {
  serif: '"Instrument Serif", Georgia, serif',
  sans: 'Geist, sans-serif',
  mono: 'Menlo, ui-monospace, monospace',
} as const;

export const es = (v: number, d: number) => v.toFixed(d).replace('.', ',');
