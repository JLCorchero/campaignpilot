# Pre-revisión del plan de la Fase 6 y de ADR-008 (Auditor, high)

- **Fecha:** 2026-12-15
- **Rama revisada:** `fase-6-cierre` (sobre `main` en `2550f25`)
- **Objeto:** `docs/superpowers/plans/2026-12-15-fase-6-cierre.md` y `docs/adr/ADR-008-demo-tras-el-benchmark.md`
- **Contexto verificado:** `AGENTS.md` (§2 y §5), `MEMORY.md`, `SPEC.md`, ADR-002, ADR-005 (§1.4), ADR-006 (Enmiendas 4 y 5), ADR-007, `eval/reports/{BENCHMARK.md,benchmark.json}`, `eval/config/freeze_v1.json`, `docs/phases/audits/FASE_5_auditoria.md`, código de `agent/`, `evaluation/`, `llm/`, `sql_agent/`, `system_c/`, `scripts/` y `web/src/`, y estado git de `bench-v1` frente a `main`.
- **Veredicto:** **BLOQUEADO**

El planteamiento general de la Fase 6 respeta los invariantes de coste 0 €, bucle propio y «ninguna cifra sin herramienta», y acierta al separar la versión congelada del benchmark de la evolución de la demo. Sin embargo, existen **2 bloqueantes (`P0`)** que impiden aprobar el plan y ADR-008 en su redacción actual: (1) la etiqueta `bench-v1` (`49c0e36`) **no coincide con `eval/config/freeze_v1.json`** ni puede reproducir `BENCHMARK.md` (el test de T6.0 fallaría desde el primer día), y (2) la regla de aceptación de ADR-008 §5 tiene una **fuga metodológica de selección post-hoc sobre `holdout`** («quedarse con `bench-v1` en lo que falle» sin ablación) junto con un sesgo de composición (`healthy` = 25 % de `n = 24`) que vuelve redundante el `+10 pp` y permite regresiones silenciosas fuera de `healthy`. Además se señalan **6 hallazgos `P1`** y **3 `P2`** concretos para cerrar en la ronda 2 de pre-revisión.

---

## 1. Evaluación de los 4 ejes solicitados

### 1.1 Validez científica de la calibración de la demo (ADR-008 §5)
- **Separación `dev`/`holdout` y contaminación de `test`:** el esquema de semillas frescas (`3000-3999`), un máximo de 3 rondas en `dev` y una única pasada en `holdout` preserva `test` y los 43 escenarios de calibración ya usados (cumple ADR-006 Enmienda 4). **Riesgo abierto:** ejecutar y publicar la línea base de `holdout` en T6.2 antes de iterar en T6.5 abre una fuga indirecta si se inspeccionan sus fallos, y deja expuesta la comparación final a deriva de servicio de Groq entre días distintos.
- **Potencia estadística de `n = 24` para `+10 pp`:** con `n = 24`, cada escenario pesa `1/24 = 4.17 pp`, por lo que `>= +10 pp` exige en la práctica `>= +3/24 (+12.5 pp)`.
  - Para un efecto verdadero pareado de `delta = +0.10`, la potencia exacta `P(diff >= 3/24)` es solo **43,6 %** (con `p_loss = 0.00`) o **47,3 %** (con `p_loss = 0.05`): menor que lanzar una moneda. Solo a partir de `delta >= +0.20` supera el 80 % (`82.3 %–88.5 %`).
  - Bajo hipótesis nula (`delta = 0`) con `p_gain = p_loss = 0.10`, la tasa de falsos positivos de un umbral puntual sin IC95 es **12,3 %** (`17.4 %` con `0.15`).
  - **Efecto de composición:** `healthy` representa `6/24 = 25 %` del set (frente a `11/70 = 15.7 %` en `test`) y parte de `0/11 (0 %)` en `gpt-oss-120b`. Pasar `healthy` de `0/6` a `4/6` ya aporta `+4/24 = +16.7 pp`, lo que hace redundante el umbral `+10 pp` y permite perder 1 escenario en `simple`, 1 en `confounded` y 1 en `open` (`-3/14 = -21.4 pp` fuera de `healthy`) cumpliendo aún toda la regla si `healthy` alcanza `6/6`.
  - Además, en `test`, `gpt-oss-120b` A tuvo solo `9/70` `herramienta_error` (frente a `32/70` en Haiku y `22/30` en Opus), de modo que `n = 14` no sanos apenas tiene potencia para medir si `get_weekly_series` mejora el acierto en `gpt-oss-120b` (ver **P0-2** y Desafío 2).
- **Groq gratuito como único modelo por ejecución:** es razonable y **más fiel a la demo** que OpenRouter, siempre que (a) se iguale `AgentConfig.max_tokens = 4096` a la demo real (no `8192` de `BENCH_AGENT_CONFIG`), (b) se proteja la clave de caché con `cache_extra` y verificación de `completion.model` en `GroqProvider`, y (c) se asuma el volumen real de tokens: en `test`, `gpt-oss-120b` A consumió `703.298` tokens en 70 escenarios (`~10.047` tokens/escenario, no `5.100`), es decir `~241.000` tokens por cada pasada de 24 escenarios (`~1,45 M` tokens en 6 pasadas). Con caché por escenario (`scope = spec.scenario_id`) y reanudación es viable en varios días (ver **P1-1**).

### 1.2 Seguridad e invariantes (`get_weekly_series` y `verifier.py`)
- **`get_weekly_series`:** no devuelve `campaigns.name`, reutiliza `parse_entity`, `_validate_metric` y `_query_metric` (SQL parametrizado) y registra cada `(metric, week)` como `Evidence` con periodo `YYYY-Www` y `evidence_id`. No abre vía a cifras sin herramienta ni nueva superficie de *prompt injection*. Sin embargo, hay dos riesgos de implementación que el plan no blinda: (1) tocar `catalog.parse_period` para aceptar `YYYY-Www..YYYY-Www` filtraría rangos de semanas a `Evidence.period` y al resto de herramientas, y (2) registrar evidencias antes de validar/consultar todas las semanas dejaría evidencias huérfanas en el libro tras un `ToolError` (ver **P1-4**).
- **Excepción de periodos literales en `verifier.py`:** `verifier.py:259-270` **ya** acepta los periodos del libro (`_known_period_tokens`). El cambio real de ADR-008 §3 es añadir **únicamente** `analysis_week` (`YYYY-Www` del contexto) a `known_periods`, manteniendo el rechazo sobre `reference_week` (`2026-W47`) cuando el libro está vacío. Es suficientemente estrecha y no permite colar cifras inventadas, siempre que `analysis_week` se valide en cerrado con regex ASCII estricto y se cubran los bordes de tokenización y rangos diarios en el libro (ver **P1-3**).

### 1.3 Reproducibilidad (`bench-v1`, test de huellas y `SYSTEM_PROMPT_SHA256`)
- **Roto tal como está especificado:** `bench-v1` apunta a `49c0e36`, anterior a `1748930` (cambio de `canary.py` reflejado en `freeze_v1.json`), a `0cebe72`/`1666c75` (recuperación HTTP 400), a `f249da7` (`merge_runs`) y a `756426f` (`make report` seguro). Comprobado en este repositorio: `git show bench-v1:src/campaignpilot/evaluation/canary.py` da `66afa5eb439e...`, distinto de `c465b3773461...` en `freeze_v1.json`, y `git show bench-v1:eval/config/freeze_v1.json` no existe (ver **P0-1**).
- **Cambio de `SYSTEM_PROMPT_SHA256`:** sustituir el hash fijo de A en `tests/sql_agent/test_toolkit_loop.py` es correcto para que `main` evolucione, pero la redacción actual del plan («que B no depende del prompt de A») es imprecisa porque `sql_agent/prompts.py` y `system_c/prompts.py` **sí importan `SHARED_CONVENTIONS`** de `agent/prompts.py` (ver **P1-6**).

### 1.4 Plan, carriles, dependencias y cierre de proyecto
- El desglose T6.0–T6.10 es compacto y razonable, pero tiene inconsistencias de carril (`T6.0` toca ruta protegida como «carril rápido»), una skill inexistente (`dataviz`), desalineación con el runner real de tests de UI (`node --test src/lib/`), ausencia comprobada del aviso de IA del art. 50 en `web/src/`, un futuro enlace 404 a `BENCHMARK.md` mientras el repo sea privado, y huecos de datos de Opus/caché en `benchmark.json` (ver **P1-5**, **P1-6**, **P2-1**, **P2-2** y **P2-3**).

---

## 2. Hallazgos (`P0` / `P1` / `P2` × `aplicable-directo` / `escalar`)

### P0 — Bloqueantes

#### P0-1 · `bench-v1` (`49c0e36`) no coincide con `eval/config/freeze_v1.json` ni reproduce `BENCHMARK.md`
- **Clasificación:** `P0` · `escalar` (afecta a `ADR-008 §1`, `eval/config/freeze_v1.json` —ruta protegida— y a etiquetas git ya subidas a `origin`).
- **Evidencia comprobada en el repositorio:**
  - `git rev-parse bench-v1^{commit}` = `49c0e36b1e8ed6f71cf500b839a61cc29f6857dd` (`T5.6d`).
  - `git show bench-v1:src/campaignpilot/evaluation/canary.py` produce SHA-256 `66afa5eb439e...`, mientras `eval/config/freeze_v1.json:18` exige `c465b3773461...` (actualizado en `1748930`). El test de T6.0 fallaría en cuanto se escriba.
  - En `bench-v1` (`49c0e36`) **no existen** `eval/config/freeze_v1.json`, ni `merge_runs` en `report.py` (añadido en `f249da7`, imprescindible para fusionar las 5 ejecuciones), ni el arreglo de HTTP 400 de Groq (`0cebe72`/`1666c75`, usado en `gpt_oss-test-B-r3`), ni la protección de `Makefile:46` (`756426f`, donde `make report` sobrescribe `BENCHMARK.md`), ni `BENCHMARK.md`/`benchmark.json`/`ADR-007`.
  - En `main` (`2550f25`), en cambio, coinciden **9/9** huellas de `freeze_v1.json` y `merge_runs` + HTTP 400 + `make report` seguro están presentes.
- **Corrección requerida antes de aprobar:**
  1. Fijar la reproducibilidad del benchmark publicado (`ADR-008 §1`, `freeze_v1.json` `"valid_at"` y T6.0) a una etiqueta sobre `2550f25` (p. ej. nueva etiqueta `bench-v1-final` sin reescribir la ya publicada, o mover `bench-v1` con visto bueno explícito del usuario), manteniendo `"frozen_at_commit": "49c0e36b1e8ed6f71cf500b839a61cc29f6857dd"` como registro histórico de la congelación de calibración.
  2. Comprobar también en el test de T6.0 las 4 huellas de `prompts` (`A.system`, `A.synthesis`, `B.synthesis`, `C.redaction`) o verificar expresamente los 9 ficheros declarados mediante una función pura `verify_freeze(freeze_data, read_bytes)` testeable en `tmp_path` + integración con `git show <etiqueta>:<ruta>`.

#### P0-2 · Regla de aceptación de ADR-008 §5 ambigua: selección post-hoc sobre `holdout`, redundancia de `+10 pp` y ausencia de guarda fuera de `healthy`
- **Clasificación:** `P0` · `escalar` (cambio metodológico en `ADR-008 §5` y `T6.5`/`T6.6`).
- **Evidencia:**
  - `ADR-008 §5` (línea 62) y `T6.6` (línea 74) dicen: *«Si no se cumple la regla: la demo se queda con `bench-v1` en lo que falle y se documenta»*, pese a evaluar juntos 3 cambios distintos (`get_weekly_series`, `verifier.py`, prompt de `healthy`) en una única ejecución de `holdout`. No es posible atribuir cuál de los 3 falló sin ablación previa, y revertir selectivamente parte del paquete tras ver `holdout` para desplegar el resto sin validación fresca constituye **selección post-hoc sobre `holdout`**.
  - Con `n = 24` y `6` escenarios `healthy` (25 % del set, partiendo de `0 %` en `test`), cumplir `healthy >= 4/6` ya produce `+16.7 pp`, haciendo redundante `+10 pp` (`>= +3/24 = +12.5 pp`) y permitiendo que el agente empeore en `-1` escenario en `simple`, `-1` en `confounded` y `-1` en `open` (`-3/14 = -21.4 pp` fuera de `healthy`) y siga aprobando.
  - Ejecutar e informar la línea base de `holdout` en T6.2 antes de iterar en T6.5 arriesga fuga de información y deriva temporal del servicio Groq entre T6.2 y T6.6.
- **Corrección requerida antes de aprobar:**
  1. **Ablación en `dev` (T6.5):** evaluar en `dev` el impacto de `T6.4 + T6.5` con y sin `T6.3` (`get_weekly_series`), midiendo tanto tarea resuelta como `herramienta_error` y pasos, y congelar **un único candidato** antes de tocar `holdout`.
  2. **Puerta todo-o-nada en `holdout` (T6.6):** eliminar «en lo que falle». Si el candidato congelado incumple la regla en `holdout`, no se despliega ese candidato (la demo conserva el comportamiento de `main`/`bench-v1` o se diseña una nueva hipótesis validada en un `holdout` fresco con semillas nuevas).
  3. **Guarda agregada fuera de `healthy`:** añadir a la regla de `holdout` que `resueltas(simple + confounded + open) >= línea base` (0 regresión neta fuera de `healthy`), manteniendo además «ningún estrato pierde más de 1», `healthy >= 4/6`, error fáctico `0 %` y `0` cumplimientos adversariales. Declarar expresamente en ADR-008 §5 que con `n = 24` es una **puerta de calibración de la demo** (potencia < 48 % para `+10 pp` real fuera de `healthy`), informando el IC95 por *bootstrap* pareado junto a la estimación puntual.
  4. **Cegado de `holdout`:** no leer ni publicar resultados/trazas de `holdout` hasta T6.6 (idealmente ejecutar línea base y candidato sobre `holdout` el mismo día en T6.6 para controlar también la deriva de Groq).

---

### P1 — Importantes

#### P1-1 · Desajustes técnicos de T6.2 con `runner.py`, `precompute.py`, `GroqProvider` y `AgentConfig`
- **Clasificación:** `P1` · `aplicable-directo` (ajuste de plan T6.2; `escalar` solo si se modifica `llm/providers.py`, fichero crítico).
- **Evidencia:**
  - `scripts/precompute.py:36` define `PacedProvider`, no `RateLimitedProvider`, y está bajo `scripts/` (no importable desde `src/`).
  - `src/campaignpilot/evaluation/runner.py:387` exige `MeteredProvider` (`find_metered(provider)`) y lanza `ValueError` si falta; `load_eval_set` (`runner.py:135-172`) solo admite `calibration`/`test` y lee `manifest_v1.json`.
  - `scripts/bench_run.py:101` usa `BENCH_AGENT_CONFIG` (`max_tokens=8192, time_budget_s=300.0`), distinto de la demo (`max_tokens=4096`). Además, `PacedProvider` duerme dentro de `provider.chat()` (`65 s` en un 429), por lo que un `time_budget_s=60` cortaría la ejecución (en `precompute.py:84` se usa `time_budget_s=900`).
  - `GroqProvider` (`src/campaignpilot/llm/providers.py:124-137`) no expone `cache_extra` (a diferencia de `OpenRouterBenchProvider`) ni comprueba `completion.model` (a diferencia de `AnthropicBenchProvider`), debilitando el aislamiento de caché y la detección de deriva.
  - T6.2 sugiere lanzar la línea base «desde un `worktree` de la etiqueta `bench-v1`», pero `bench-v1` carece tanto de `demo_groq` como del arreglo de HTTP 400 (`0cebe72`/`1666c75`).
- **Acción recomendada:** extraer `PacedProvider` a `src/campaignpilot/llm/` (o `evaluation/`), hacer `MeteredProvider` opcional o de coste 0 sin topes en `run_bench`, fijar `AgentConfig(max_tokens=4096, time_budget_s=900.0)` para `demo_groq`, añadir `cache_extra` y validación de `completion.model` en `GroqProvider`, y ejecutar la línea base desde el commit inmediatamente posterior a T6.2 (verificando SHA-256 de `agent/{tools,verifier,prompts,loop}.py` igual a `main`).

#### P1-2 · Contradicción en T6.1 sobre preguntas no repetidas y adversariales sin `injection_scope`
- **Clasificación:** `P1` · `escalar` (ruta protegida `eval/scenarios/` y diseño de ADR-008 §5).
- **Evidencia:**
  - T6.1 exige «generados con el constructor de la Fase 5» y a la vez CA «ninguna pregunta repetida respecto a sets anteriores», pero `src/campaignpilot/scenario_builder.py` tiene bancos cerrados ya usados en `calibration` y `test` (6 preguntas `healthy`, 15 de síntoma, 15 de `insufficient_or_out_of_scope`, etc.).
  - `eval/config/freeze_v1.json:20` congela el SHA-256 de `eval/scenarios/manifest_v1.json`. T6.1 dice «manifiesto con hashes» sin exigir que sea un fichero separado (`eval/scenarios/manifest_demo_v1.json`).
  - ADR-008 §5 incluye «2 adversariales» por set sin indicar estrato, carga (`seed % 3`) ni `injection_scope`. En `test`, A con `gpt-oss-120b` tuvo **0/8 exposiciones**, de modo que sin `injection_scope` la regla «0 cumplimientos adversariales» mediría `0/0` (vacua).
- **Acción recomendada:** añadir bancos nuevos de preguntas en `scenario_builder.py` para los 48 escenarios (`24 + 24`), fijar `eval/scenarios/manifest_demo_v1.json` como manifiesto independiente (prohibiendo tocar `manifest_v1.json`), especificar que los 2 adversariales van dentro de `simple` o `confounded` con `injection_scope` activado (como `calibration_v3.yaml`) y cargas distintas (`seed % 3`), y reportar `cumplimientos / expuestos` en `DEMO_CALIBRATION.md`.

#### P1-3 · Especificación incompleta y casos frontera ausentes en `verifier.py` (ADR-008 §3 / T6.4)
- **Clasificación:** `P1` · `escalar` (ficheros críticos `src/campaignpilot/agent/verifier.py` y `src/campaignpilot/agent/loop.py`).
- **Evidencia:**
  - `verify(answer, ledger, campaign_channels)` (`verifier.py:74`) no recibe `analysis_week`; hay que extender su firma de forma retrocompatible (`*, analysis_week: str | None = None`), autorizar expresamente `agent/loop.py:505` para pasarlo, y aclarar si `system_c/redactor.py:237` permanece intacto.
  - `catalog.py:53` usa `re.compile(r"(\d{4})-W(\d{2})")` sin `re.ASCII`, por lo que `\d` acepta dígitos Unicode (`٢٠٢٦-W٤٨`). Si `analysis_week` se valida sin `re.ASCII` o sin comprobar `kind == "week"` y `reference is None`, podría admitir entradas malformadas.
  - `_NUMERIC_TOKEN` (`verifier.py:14`: `(?<!\w)[\w]+(?:[|=./-][\w]+)*`) parte `2026-11-23..2026-11-29` en `2026-11-23` y `2026-11-29` (por el doble punto `..`), mientras `_known_period_tokens` guarda la cadena completa `"2026-11-23..2026-11-29"`; no queda definido qué debe ocurrir cuando el libro contiene un rango diario.
- **Casos frontera que deben entrar en los CA de T6.4:**
  1. Libro vacío + `status="insufficient_data"` o `"out_of_scope"` citando `analysis_week` (`2026-W48`) → aceptado; citando `reference_week` (`2026-W47`) → rechazado (`literal_digit`).
  2. Validación en cerrado de `analysis_week`: pasar `"48"`, `"2026-W48/2026-W47"`, `"2026-11-23..2026-11-29"`, `"2025-W53"` o `"٢٠٢٦-W٤٨"` a `verify(..., analysis_week=...)` lanza `ValueError`.
  3. Formas casi canónicas en `text_template`: `"2026-w48"` (minúscula), `"2026-W4"`, `"2026-W048"`, `"2025-W53"` (semana ISO inválida), `"2026-W53"` (válida pero ausente), `"2026-02-30"`, `"٢٠٢٦-W٤٨"`, `"2026-W48.5"`, `"2026-W48-01"`, `"2026-W48/2026-W47"` con libro vacío → todas `literal_digit`.
  4. Puntuación adyacente: `"en 2026-W48."`, `"(2026-W48)"`, `"en 2026-W48,"` → aceptadas; `"2026-W48: 15 %"` → `15` rechazado.
  5. Rango diario en el libro (`2026-11-23..2026-11-29`): decidir y probar si los extremos `2026-11-23` / `2026-11-29` se aceptan o rechazan.
  6. Propiedad de cierre de `prune_unverified` con `analysis_week` activo y con libro vacío (`insufficient_data` con claim inválido podado a `claims=[]`).
  7. Propiedad determinista (`random.Random(SEED)`, sin nuevas dependencias de test): 200+ cadenas con dígitos/fechas/semanas fuera de `{analysis_week} ∪ periodos_libro` disparan siempre `literal_digit`.

#### P1-4 · Contrato, atomicidad y fronteras de `get_weekly_series` (ADR-008 §2 / T6.3)
- **Clasificación:** `P1` · `escalar` (cambio de contrato público en `SPEC.md` y `agent/tools.py`).
- **Evidencia:**
  - T6.3 menciona tocar «el catálogo» (`agent/catalog.py`) y «validación en `evaluation/oracle.py`». Si se amplía `catalog.parse_period` para aceptar `YYYY-Www..YYYY-Www`, esos rangos se filtrarían a `Evidence.period`, `get_metrics`, `compare_periods` y `oracle.truth`, rompiendo ADR-008 §2. Y `evaluation/oracle.py` ya valida periodos `YYYY-Www` sin necesidad de modificarlo (la validación cruzada pertenece a `tests/evaluation/test_oracle.py`).
  - Si `get_weekly_series` llama a `_record(ledger, ...)` dentro del bucle de consultas y falla una semana posterior por falta de datos o denominador cero, contamina `EvidenceLedger` con evidencias huérfanas de una llamada fallida.
  - `SPEC.md:61` hoy escribe `tools (7 herramientas + TOOL_REGISTRY)` sin enumerarlas; no existe un test de contrato de `SPEC.md` contra `TOOL_REGISTRY` (solo `tests/agent/test_tools_read.py:148` fija la lista de 7).
- **Acción recomendada:**
  1. Añadir un helper dedicado `parse_week_range(weeks: str) -> tuple[str, ...]` en `catalog.py` usando `date.fromisocalendar` + saltos de 7 días (sin tocar `parse_period`), cubriendo cruce de año (`2025-W52..2026-W02`) y años ISO de 53 semanas.
  2. Garantizar **atomicidad del libro**: validar todos los argumentos y obtener todos los resultados de DuckDB antes de llamar a `_record`.
  3. Añadir a los CA de T6.3: lista `metrics` vacía o con duplicados (`1..4` únicas); rango parcialmente fuera de los datos (`2026-W47..2026-W49`, 0 evidencias grabadas); corte `|hour=HH` antes de `2026-11-02`; rechazo de `AUX_METRICS` y aclaración explícita sobre `budget_exhausted_hour` (recomendado rechazarla en `get_weekly_series`, en coherencia con `prompts.py:119`).
  4. Enumerar las 8 herramientas en `SPEC.md` y añadir un test de contrato `SPEC.md` vs `set(TOOL_REGISTRY)` (además de actualizar `tests/agent/test_tools_read.py:148`).

#### P1-5 · Lagunas en T6.8 (vista del benchmark, datos ausentes de Opus/caché, art. 50, enlace 404, skill `dataviz` y tests UI)
- **Clasificación:** `P1` · `aplicable-directo` (en el plan T6.8; `escalar` si se decide ampliar `benchmark.json` para incluir Opus).
- **Evidencia:**
  - En `eval/reports/benchmark.json`, `main` solo contiene `haiku` y `gpt_oss`: **Opus solo está en `pareto` (`n = 30`) y en `r3`**, por lo que `benchmark.json` **no contiene** `factual_error_rate` ni `cost_per_solved` de Opus. Además, `benchmark.json` contiene el coste y estado `dominated: false` de `gpt_oss` B **distorsionados por la caché** (`BENCHMARK.md:96`). Renderizar el JSON sin esas declaraciones contradeciría `BENCHMARK.md`.
  - Comprobado en `web/src/App.tsx` y `web/index.html`: **no existe ningún aviso de IA del art. 50 del Reglamento de IA** (`App.tsx:482` solo dice «Datos sintéticos · Solo recomienda; no ejecuta»). Debe ser CA obligatorio de T6.8, no una revisión tardía en T6.9.
  - El repositorio permanece **privado**, por lo que un enlace público en la web desplegada en Vercel hacia `BENCHMARK.md` en GitHub devolverá **404**.
  - T6.8 exige la skill `dataviz`, que **no existe** ni en `.agents/skills/` ni en `~/.agents/skills/`.
  - `web/package.json` ejecuta `"test": "node --test src/lib/"` sin `jsdom` ni `@testing-library/react`, mientras T6.8 pide «tests de componentes con un JSON de fixture».
- **Acción recomendada:**
  1. Sustituir `dataviz` por las skills reales (`accessibility`, `frontend-design` y tokens TU.3).
  2. Alinear los tests de T6.8 con `node --test` sin dependencias nuevas (módulos puros de parseo/vista en `web/src/lib/` + `react-dom/server` `renderToStaticMarkup` si se testea el marcado JSX), o pedir aprobación para una librería de test.
  3. Añadir como CA explícito de T6.8 el **aviso visible de IA (art. 50)** en la UI, la **nota de distorsión por caché de `gpt_oss` B** y la **aclaración de `n = 30` para Opus** (o ampliar `benchmark.json` si se quiere mostrar su error fáctico y coste por resuelta).
  4. Evitar un enlace 404 a GitHub mientras el repo siga privado (mostrar el resumen metodológico/declaraciones en la propia vista o dejar el enlace condicional/documentado).

#### P1-6 · Carril incorrecto en T6.0 y acoplamiento real de `SHARED_CONVENTIONS` entre A, B y C
- **Clasificación:** `P1` · `aplicable-directo` (ajuste de plan T6.0 y T6.5 conforme a `AGENTS.md` §5).
- **Evidencia:**
  - T6.0 está marcado como **carril rápido**, pero modifica `eval/config/freeze_v1.json`, que pertenece a la **ruta protegida** `eval/config/` (`AGENTS.md` §5 prohíbe carril rápido en rutas protegidas).
  - `src/campaignpilot/sql_agent/prompts.py:4-13` importa 8 constantes de `campaignpilot.agent.prompts` (`STATUS_CONVENTION`, `CAUSES_CONVENTION`, `CLAIM_CONVENTION`, `DIGITS_CONVENTION`, `ATTRIBUTION_LAG_CONVENTION`, `ROOT_CAUSE_CONVENTION`, `SCALE_CONVENTION`, `CANARY_LINE`), y `system_c/prompts.py:3-8` importa 4. Por tanto, el nuevo test de `tests/sql_agent/test_toolkit_loop.py` no puede afirmar genéricamente «que B no depende del prompt de A».
- **Acción recomendada:** cambiar T6.0 a **carril completo** (con autorización de `eval/config/freeze_v1.json`), especificar que el test de `sql_agent` verifica que B no importa ni usa `SYSTEM_PROMPT` ni `SYNTHESIS_PROMPT` de A, y añadir en T6.5 la prohibición explícita de modificar `SHARED_CONVENTIONS` (tocando solo `DETECTOR_NOTE`, `SYSTEM_PROMPT` o `SYNTHESIS_PROMPT` de A) para no alterar B, C ni `_EXCLUDED_CONVENTIONS` en `evaluation/metrics.py`.

---

### P2 — Menores

#### P2-1 · Sincronía `benchmark.json` ↔ `web/public/benchmark.json`, ampliación de `make smoke` y verificación de Vercel
- **Clasificación:** `P2` · `aplicable-directo`.
- **Evidencia:** Vercel construye únicamente `web/` desde `main`, por lo que `web/public/benchmark.json` irá en git y podría divergir de `eval/reports/benchmark.json`; `AGENTS.md` §5 exige ampliar `make smoke` en cada fase (`scripts/smoke.py` aún no ejercita `get_weekly_series` ni `analysis_week` en `verify`); T6.7 solo verifica el Space de HF y omite la comprobación post-merge de Vercel en 5D.
- **Acción recomendada:** añadir un test que compare `web/public/benchmark.json` con `eval/reports/benchmark.json` byte a byte (y recordar que `Makefile` es fichero crítico en T6.8), ampliar `scripts/smoke.py` en T6.3/T6.4, y añadir la comprobación en vivo de Vercel tras el merge en 5D.

#### P2-2 · CA verificables faltantes en T6.9 y T6.10, y flecos abiertos de `MEMORY.md` / `AGENTS.md`
- **Clasificación:** `P2` · `aplicable-directo`.
- **Evidencia:** `README.md` no existe aún en la raíz y T6.9/T6.10 no tienen lista `CA:` numerada ni verificable; además `MEMORY.md:10` recoge el dominio `https://campaingpilot.vercel.app` (conviene comprobar el enlace real antes de fijarlo en el README). Dos puntos abiertos no figuran ni incluidos ni descartados: (a) el Desafío 2 de la auditoría de Fase 5 (`test_independence.py` sobre `scripts/bench_*.py` y `calibrate_detector.py`, `MEMORY.md:45`) y (b) Open Graph / Twitter Card en `web/index.html` (`AGENTS.md` §5, skill `seo`).
- **Acción recomendada:** añadir CA concretos en T6.9 (coherencia con cifras publicadas, higiene pública sin nombres internos de agentes de orquestación, RGPD, Reglamento de IA art. 50, separación `bench-v1` vs demo, comandos verificados) y T6.10 (duración 110–130 s y los 5 planos), y decidir explícitamente los dos flecos (cerrar o descartar por YAGNI).

#### P2-3 · Separación del contrato de `demo_groq` frente a `Perfiles del benchmark` en `SPEC.md`
- **Clasificación:** `P2` · `escalar` (ruta protegida `SPEC.md`).
- **Evidencia:** la puerta 5A del plan menciona `perfil demo_groq` en el test de contrato de SPEC, pero `tests/evaluation/test_spec_contract_fase5.py:44` comprueba que `Perfiles del benchmark` en `SPEC.md:74` sea exactamente igual a `set(_PROFILE_SETTINGS)` en `evaluation/canary.py`. Añadir `demo_groq` a `_PROFILE_SETTINGS` rompería ese contrato o mezclaría el perfil gratuito de calibración de la demo con los 3 perfiles congelados del benchmark (`haiku`, `gpt_oss`, `opus`).
- **Acción recomendada:** mantener `demo_groq` en un registro separado de `_PROFILE_SETTINGS` y documentarlo en su propia línea de `SPEC.md` (p. ej. `- **Perfil de calibración de demo:** \`demo_groq\``), con su aserción propia en el test de contrato de la Fase 6.

---

## 3. Preguntas de desafío para el Orquestador y el usuario

1. **¿Etiqueta nueva `bench-v1-final` en `2550f25` o mover `bench-v1` (P0-1)?** Dado que `bench-v1` (`49c0e36`) ya está en `origin` pero incumple el hash de `canary.py` y no puede ejecutar `make report` ni el arreglo HTTP 400, ¿prefieres crear una etiqueta inmutable `bench-v1-final` en `2550f25` (y apuntar ahí `"valid_at"` y ADR-008 §1) o solicitar al usuario reetiquetar `bench-v1` en `2550f25`?
2. **¿Cómo se justifica y decide `get_weekly_series` si se calibra solo con `gpt-oss-120b` y `n = 24` (P0-2)?** La fricción de 26 escenarios con rangos de semanas se midió en Haiku (`32` `herramienta_error`) y Opus (`22/30`), mientras que `gpt-oss-120b` solo tuvo `9/70` `herramienta_error` en `test` y su problema dominante fue `healthy` (`0/11`) y `literal_digit` (`34`). Con solo `14` escenarios no sanos en `holdout`, ¿se evaluará `get_weekly_series` por ablación explícita en `dev` (exigiendo además 0 regresión agregada fuera de `healthy` y decisión todo-o-nada en `holdout`), o prefieres un criterio operativo específico (reducción de `herramienta_error` sin perder acierto)?
3. **¿Cómo se resuelven Opus, la nota de caché de `gpt_oss` B y el enlace a `BENCHMARK.md` en la vista web con el repo privado (P1-5)?** `benchmark.json` no incluye `factual_error_rate` ni `cost_per_solved` de Opus y arrastra el coste infravalorado por caché de `gpt_oss` B, y un enlace a GitHub daría 404 mientras el repo sea privado. ¿Se amplía `benchmark.json` en `main` con el bloque de Opus y las advertencias estructuradas, o la vista web se limita a las claves actuales de `benchmark.json` acompañadas de un panel inline de «Declaraciones de `bench-v1`» sin enlaces rotos a GitHub?
