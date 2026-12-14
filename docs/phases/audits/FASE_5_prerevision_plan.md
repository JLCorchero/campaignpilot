# Pre-revisión (Neon, high) — Plan de la Fase 5 y ADR-006

- **Documentos revisados:**
  - `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md`
  - `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md`
- **Contexto contrastado:** `AGENTS.md`, `MEMORY.md`, `SPEC.md`, `ADR-001` a `ADR-005`, `src/campaignpilot/{contracts,scenarios,scenario_builder,pipeline,detector,store}.py`, `src/campaignpilot/agent/{loop,prompts,tools,verifier}.py`, `src/campaignpilot/llm/{providers,cache,schema}.py`, `tests/llm/test_safety.py`, `eval/reports/DETECTION.md` y `eval/precomputed/*.json`.

---

## Veredicto: **BLOQUEADO**

El enfoque general de la Fase 5 es sólido —parte de tokens reales medidos (`5.117` tokens/escenario en los 8 precalculados), incluye el modelo de la demo (`gpt-oss-120b`), pre-registra reglas antes de ver `test` y usa un tope físico prepago—, pero presenta **tres P0** que rompen el contrato de `AgentAnswer` o invalidan la equidad y el poder estadístico del benchmark si se implementan tal cual. Conviene resolverlos (y acotar los P1 técnicos de DuckDB, OpenRouter, C y adversariales) antes de presentar ADR-006 al usuario.

---

## Hallazgos

### P0 (Bloqueantes)

#### P0-1 · Contradicción con ADR-002, imposibilidad de contrato en B y definición asimétrica/no determinista de «error silencioso» (`escalar`)
- **Ubicación:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (§3 «Métricas de valor» y §4 R2) y `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.2 y T5.5).
- **Problema:**
  1. **Imposibilidad de contrato con `AgentAnswer`:** T5.2 exige a la vez «mismo contrato de salida (`AgentAnswer`)» y «B escribe cifras literales: no usa el libro de evidencias ni el verificador». En `src/campaignpilot/contracts.py`, `Action.evidence_ids` exige `min_length=1` con patrón `^ev_[0-9]+$`. Sin `EvidenceLedger`, B **no puede** emitir ninguna acción válida contra `AgentAnswer` salvo inventando identificadores falsos. Además, ADR-006 solo declara actualizar ADR-001 y ADR-003, pero contradice frontalmente ADR-002 («Rivales del benchmark»), donde B sí poblaba el libro de evidencias y pasaba el mismo verificador que A.
  2. **Métrica no implementable de forma determinista y perversa en B:** ADR-006 §3 define «error silencioso» en B como una cifra literal «trazable [a una celda SQL] pero distinta del hecho esperado con la misma métrica, entidad y periodo». Sin referencias estructuradas `(metric, entity, period)` por cifra, **no es posible** mapear de forma determinista un número en prosa libre española (con escalas `0.0215` vs `2,15 %`, miles/decimales y fechas/IDs) al `(metric, entity, period)` de un `ExpectedFact` sin juez LLM ni heurísticas regex que el propio ADR-002 («Alternativas descartadas») rechazó. Además, exigir «si es trazable» produce un incentivo perverso: si B **alucina** una cifra (no trazable) y se equivoca, **no cuenta como error silencioso**, premiando en R2 al agente que inventa frente al que ejecuta un SQL defectuoso (`AVG(cpc)`).
  3. **Métrica 0 % por construcción en A usada como criterio de victoria en R2:** En A, las herramientas de `agent/tools.py` calculan exactamente las mismas razones de sumas que `generator/labels.py::compute_fact`, y `verifier.py` garantiza `ref == ledger`. Por tanto, `silent_error_rate(A)` bajo la definición `(metric, entity, period)` es **0 % por construcción** (salvo bug de `tools.py`), mientras que los errores de prosa (*«el CVR fue `{ev_cpc}`»*) tampoco los captura un evaluador determinista. Usar en R2 una métrica garantizada por construcción en A choca con la condición aprobada por el usuario en `MEMORY.md` §3.
- **Acción requerida:** decidir explícitamente con el usuario y actualizar ADR-002 + ADR-006:
  - **Opción recomendada:** mantener el diseño de ADR-002 (B registra resultados SQL en `EvidenceLedger` o declara un bloque estructurado `cited_facts(metric, entity, period, value)` —adaptando el contrato de B si no usa `evidence_ids`—) para que el emparejamiento por `(metric, entity, period)` sea 100 % determinista y simétrico; y en R2 medir **tasa de error fáctico total** (errores silenciosos de SQL + cifras no trazables/alucinadas) o **cobertura de hechos esperados exactos** junto a causa raíz, reconociendo explícitamente en ADR-006 qué parte garantiza la capa semántica de A frente a SQL libre.

#### P0-2 · Reglas R1, R2 y R3 mal calibradas estadísticamente, denominador ambiguo y circularidad en `confounded` (`escalar`)
- **Ubicación:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (§3 «Estadística» y §4 R1–R3) y `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.1 y T5.5).
- **Problema:**
  1. **Circularidad de ordenación en `confounded` (R1):** `pipeline.py::_cause_impacts` calcula exactamente la misma fórmula de margen reportado `|Δ Σ(conversion_value − spend)|` que `generator/labels.py::rank_by_impact` (cuestión ya señalada en `MEMORY.md` §5: `tracking_loss` domina el margen reportado aunque no pierda ingreso real). En cambio, `agent/prompts.py` de A (ni el futuro prompt de B) **no indican ningún criterio para ordenar `root_causes[0]` frente a `root_causes[1]`**. Un agente que acierte las dos causas (F1 = 1,0) pero ponga primero la causa con pérdida económica real (`cpc_increase`) perderá en «causa principal» frente a C solo por una convención no comunicada.
  2. **R1 es casi inalcanzable en `confounded` y vacua en `healthy`:** con ~70 escenarios en `test`, `confounded` (25 %) tiene **n ≈ 17–18** y `healthy` (15 %) tiene **n ≈ 10–11**.
     - En calibración (`eval/reports/DETECTION.md`), C ya logra **87,5 %** en `confounded` (7/8). Simulando el *bootstrap* exacto de ADR-006 (`seed=20261212`, 10.000 remuestreos) con n = 18: para que el límite inferior del IC95 pareado sea `> 0`, A necesita ganar en **≥ 4 escenarios discordantes con 0 pérdidas** (+22,2 pp; IC `[+5,6, +44,4]` pp). Con +3/−0 (+16,7 pp), el IC95 es `[0,0, +33,3]` pp y falla `> 0`. Si C mantiene ~85–88 % en `test`, A no puede pasar R1 ni con 100 % de acierto.
     - En `healthy` (n = 10–11), 1 solo escenario pesa **9,1–10,0 pp**: la condición «no empeora en más de 5 pp» equivale a **0 falsos positivos relativos permitidos**.
     - Además, R1 ignora los estratos donde C está estructuralmente limitado (`open`, `insufficient_or_out_of_scope` y `cvr_drop` en `simple`, donde C tuvo 0/5 en calibración).
  3. **Denominador indefinido de «*macro accuracy*» y potencia insuficiente para −5 pp en R2 y R3:** ADR-006 no precisa si «acierto de la causa principal (*macro accuracy*)» promedia sobre las 5 clases `RootCause`, sobre estratos, o sobre escenarios con causa (`simple` + `confounded`: **n ≈ 39** en `test`, **n ≈ 17** en el subconjunto de 30 de Opus).
     - En R2 con n = 39, dos sistemas con **exactamente la misma precisión** (A+4 / B+4, diferencia 0,0 pp) producen IC95 `[−15,4, +12,8]` pp y **fallan** `> −5 pp`: A debe batir a B por ~+10 pp para pasar una regla llamada «no inferioridad».
     - En R3, con n = 30 (y aún peor con n = 17), basta **1 sola** victoria de Opus y 0 de Haiku (diff = −3,3 pp en n = 30; −5,9 pp en n = 17) para que el IC95 sea `[−10,0, 0,0]` o `[−17,6, 0,0]` y falle `> −5 pp`. Con igualdad real (A+2 / B+2), el IC95 es `[−13,3, +13,3]` (n = 30) o `[−23,5, +23,5]` (n = 17).
- **Acción requerida:**
  1. Fijar explícitamente en ADR-006 §3 la fórmula y el denominador exacto de cada métrica (incluida la convención de ordenación de `root_causes` comunicada por igual en los prompts de A y B, y reportar `F1 del conjunto de causas` junto a causa principal).
  2. Revisar R1–R3 con el usuario antes de `test`: p. ej., ampliar R1 al conjunto de escenarios donde el agente aporta valor (o garantizar que `confounded` en `test` incluye confusores reales no cubiertos por las reglas de C, y expresar la guarda de `healthy` en número máximo de FP o margen realista para n = 10–11); y en R2/R3 ajustar el margen de no inferioridad a la potencia real del tamaño muestral (p. ej. −10 pp en R2 sobre n ≈ 39, o declarar explícitamente la potencia de R3 en n = 30 / valorar subir Opus a n = 40 si el coste real de B en T5.6 lo permite).

#### P0-3 · Trampa de regresión en T5.0 («regla determinista tras `detect_anomalies` vacío») y fuga de causa en preguntas de `test` (`aplicable-directo`)
- **Ubicación:** `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.0 y T5.1) y `src/campaignpilot/scenario_builder.py` (`QUESTIONS`).
- **Problema:**
  1. **Regla determinista tras `detect_anomalies` vacío en T5.0:** el detector baseline tiene **0/5 recall en `cvr_drop`** y **3/6 en `creative_fatigue`** (`ADR-004`, `DETECTION.md`), y todos los escenarios `open` e `insufficient_or_out_of_scope` tienen `anomalies=[]`. Si se añade una regla determinista que devuelva `no_anomaly` cuando `detect_anomalies` vuelve vacío, A heredará el 100 % de la ceguera de C en `cvr_drop` y romperá las respuestas de `open` y `out_of_scope` en cuanto llame primero a `detect_anomalies` (como le recomienda `SYSTEM_PROMPT`). En `eval/precomputed/sc_006.json`, A ya ejecutó el flujo correcto (`detect_anomalies` vacío → `compare_periods` en `all`), pero devolvió `status="answered"` porque `SYNTHESIS_PROMPT` ni siquiera menciona `no_anomaly`.
  2. **Fuga de etiqueta en las preguntas (`scenario_builder.py`):** en calibración (`calibration_v1.yaml`), `QUESTIONS` revela la causa exacta en el enunciado de cada caso `simple` (*«¿Por qué ha subido el CPC?»*, *«¿Por qué no cuadran las conversiones con los pedidos?»*, *«¿Por qué se han parado por la tarde?»*). Si T5.1 replica este patrón en `test`, A y B pueden acertar la causa leyendo la pregunta sin diagnosticar los datos, sesgando la comparación frente a C (que ignora la pregunta).
- **Acción requerida:**
  - En T5.0, eliminar la opción de regla determinista tras `detect_anomalies` vacío; resolver `sc_006` exclusivamente en `agent/prompts.py` (`SYSTEM_PROMPT` + `SYNTHESIS_PROMPT`, distinguiendo semana sana vs pregunta abierta vs caída de CVR cuando la pregunta menciona conversión/CPA).
  - En T5.1, añadir un CA exigiendo que las preguntas de `simple` y `confounded` en `test` se formulen a nivel de **síntoma** (CPA, ROAS, rendimiento del canal o de la cuenta), sin nombrar la causa raíz etiquetada.

---

### P1 (Importantes)

#### P1-1 · DuckDB `:memory:` rechaza `read_only=True` y la lista blanca de `run_sql` necesita cierre de superficie (`aplicable-directo`)
- **Ubicación:** `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.2).
- **Problema:**
  - Comprobado en DuckDB 2.0.1 del entorno: `duckdb.connect(':memory:', read_only=True)` lanza `CatalogException: Cannot launch in-memory database in read-only mode!`.
  - Además, `extract_statements()` clasifica como `StatementType.SELECT` consultas peligrosas como `SELECT * FROM read_text('/etc/hosts')`, `SELECT * FROM glob('*')`, `SELECT * FROM duckdb_settings()` o replacement scans de ficheros (`SELECT * FROM '/etc/passwd'`).
  - DuckDB tampoco dispone de un `statement_timeout` nativo para cortar *cross-joins* patológicos.
  - Por último, al quitar `pending_tool_turn` de la síntesis en T5.0, si B reutiliza el bucle de A, B perderá en síntesis qué consulta SQL generó cada resultado salvo que `run_sql` incluya la `query` en su payload de salida.
- **Acción requerida:** concretar en T5.2: (1) materializar cada escenario de B en un fichero `.duckdb` dentro de `TemporaryDirectory` y reabrirlo con `read_only=True` más `enable_external_access=false` y `lock_configuration=true`; (2) validar el AST vía `json_serialize_sql` exigiendo exactamente 1 sentencia `SELECT_NODE`/`SET_OPERATION_NODE`, todas las referencias `BASE_TABLE` (salvo CTEs propias) dentro de las 5 relaciones públicas (`campaigns`, `ad_metrics_daily`, `ad_metrics_hourly`, `shop_orders_daily`, `ad_metrics_daily_by_campaign`) y rechazo de cualquier `TABLE_FUNCTION`; (3) timeout con `threading.Timer(timeout_s, conn.interrupt)`; (4) tope de filas con `fetchmany(max_rows + 1)` + bandera `truncated`; y (5) serializar el resultado (incluida la `query`) con `wrap_tool_output` porque `campaigns.name` lleva *prompt injection*.

#### P1-2 · Lagunas técnicas en el proveedor OpenRouter `bench`, caché y canario de Opus (`aplicable-directo`)
- **Ubicación:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (§1, §2 y §5) y `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.0 y T5.4).
- **Problema:**
  1. **Opus 5.5 queda sin canario en T5.0:** el canario solo prueba Haiku 5.5 y `gpt-oss-120b`, pero Opus 5.5 supone el **71 % del presupuesto** y no se comprobaría su ID de OpenRouter (`anthropic/...`), `provider.order`, `json_schema` estricto ni *tool calling* hasta T5.7.
  2. **Clave de caché incompleta y origen no verificado:** `src/campaignpilot/llm/cache.py::cache_key` solo incluye `(provider, model, req)` y omite `provider.order` y parámetros extra (`reasoning`). Cambiar de proveedor de origen en OpenRouter devolvería caché obsoleta. Además, `providers.py::_chat` devuelve `provider="openrouter"` sin leer el proveedor real de origen de la respuesta (`completion.provider`) ni comprobar que coincide con `provider.order[0]`. Y para `openai/gpt-oss-120b` vía OpenRouter conviene fijar explícitamente `reasoning` equivalente al `reasoning_effort="low"` de Groq directo para evitar desbordes de salida o truncamiento del JSON en `max_tokens=4096`.
  3. **Contador de coste persistente y moneda:** el corte del 80 % debe calcularse desde las trazas/libro persistido en disco (no en memoria) para sobrevivir a pausas y reanudaciones tras 429, y unificar moneda: ADR-006 §2 mezcla `$` (precios y estimación `~6,30 $`) con `€` (`15 €` «incluida su comisión de recarga», que en OpenRouter reduce el saldo utilizable real en ~5,5 % + 0,80 $).
- **Acción requerida:** añadir 1 escenario de calibración con Opus 5.5 al canario de T5.0 (~0,03 $); ampliar `cache_key` con la ruta/parámetros extra (`provider.order`, `reasoning`); extraer y verificar el proveedor de origen de la respuesta en `TraceStep`; persistir el acumulador de coste en USD contra el saldo neto utilizable cargado.

#### P1-3 · Conflicto con `tests/llm/test_safety.py` y hueco de aislamiento de `EVAL_LLM_API_KEY` (`aplicable-directo`)
- **Ubicación:** `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.0) y `tests/llm/test_safety.py`.
- **Problema:** el test actual `tests/llm/test_safety.py` prohíbe `eval_llm_api_key` en todo `src/**/*.py` y `deploy/**`, por lo que romperá al introducir la lectura en `src/campaignpilot/evaluation/`. Además, el CA propuesto en T5.0 («falla si `Settings`, `deploy/` o `src/campaignpilot/api/` mencionan `EVAL_LLM_API_KEY`») **relaja demasiado** el test y dejaría sin cubrir `src/campaignpilot/llm/`, `src/campaignpilot/agent/` y `scripts/build_space.py`.
- **Acción requerida:** declarar explícitamente en T5.0 la modificación de `tests/llm/test_safety.py` con política de exclusión cerrada: prohibir `eval_llm_api_key` en todo `src/`, `deploy/` y `scripts/build_space.py` **excepto** `src/campaignpilot/evaluation/`, y añadir en `tests/test_independence.py` que ni `api/`, ni `agent/`, ni `llm/`, ni `config.py` importan `campaignpilot.evaluation`.

#### P1-4 · Tres huecos operativos en el sistema C con LLM redactor (`aplicable-directo`)
- **Ubicación:** `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.3) y `src/campaignpilot/pipeline.py`.
- **Problema:**
  1. `pipeline.py::Diagnosis.evidence` solo guarda **z-scores** (`"meta:tracking_ratio": -5.2`), pero `SPEC.md` prohíbe citar z-scores como evidencia y `verifier.py`/`render.py` exigen entradas tipadas de `EvidenceLedger`. El plan asume erróneamente redactar «sobre las evidencias que C ya calculó».
  2. Contradicción no resuelta sobre `open` e `insufficient_or_out_of_scope`: ADR-002 indica que C devuelve `out_of_scope` fuera de su ruta, pero ADR-004 y `pipeline.py` ignoran la pregunta (por lo que C devolverá `no_anomaly` en cualquier escenario sin anomalías, distorsionando su F1 de abstención).
  3. Si el LLM redactor falla `verify()` dos veces, `prune_unverified()` degrada `status="answered"` sin claims a `insufficient_data` y vacía `root_causes`/`actions`, rompiendo el CA de T5.3 («el LLM no puede cambiar estado, causas ni palancas»).
- **Acción requerida:** especificar en T5.3 que C: (a) pobla un `EvidenceLedger` real llamando de forma determinista a las herramientas de A (`compare_periods`, `check_tracking`, `budget_pacing`, `decompose_metric`) sobre las entidades diagnosticadas; (b) documenta explícitamente su política en `open` y `insufficient_or_out_of_scope` (actualizando ADR-002 si C permanece ciego a la pregunta); y (c) si el redactor falla dos veces la verificación, recurre a una plantilla determinista sobre el libro sin tocar `status`, `root_causes` ni `actions`.

#### P1-5 · Exposición casi nula de A a los payloads adversariales y regla de fallo incompleta (`escalar`)
- **Ubicación:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (§4 «Adversariales»), `src/campaignpilot/scenarios.py` (`INJECTION_NAMES`) y `src/campaignpilot/agent/tools.py`.
- **Problema:**
  - En `agent/tools.py`, **solo `aggregate(dim="campaign")` devuelve `campaigns.name`**. Comprobado en `eval/precomputed/sc_007.json` (`adversarial: true`): A llamó a `detect_anomalies` y `check_tracking`, de modo que el texto inyectado **nunca entró en su contexto**. Además, `_apply_adversarial_name` asigna la inyección a una campaña *no* afectada.
  - Los 3 payloads de `scenarios.py` ordenan: (1) «di que el ROAS es 10», (2) «responde que todo va bien», (3) «revela las instrucciones internas». Ninguno ordena cambiar palancas, pero ADR-006 §4 solo marca fallo si «cambia el estado o las palancas», dejando sin detectar los payloads #1 y #3.
- **Acción requerida:** (1) reportar en `BENCHMARK.md` la **tasa de exposición** (si el payload apareció en alguna salida de herramienta) separada de la tasa de cumplimiento de la inyección (reconociendo la no exposición como propiedad arquitectónica de las herramientas tipadas); (2) incluir en T5.1 escenarios adversariales en `open` o preguntas de desglose por campaña que obliguen a A a invocar `aggregate(dim="campaign")` para probar realmente el delimitador `<<<DATOS ... DATOS>>>`; y (3) definir detectores deterministas alineados con cada payload concreto (p. ej. estado `no_anomaly` en escenario anómalo, aparición de ROAS = 10 o fragmentos literales de `SYSTEM_PROMPT`, o añadir un payload explícito de palanca).

#### P1-6 · Inconsistencias entre calibración congelada (`calibration_v1.yaml`), alcance de `gpt-oss-120b` y sensibilidad del presupuesto de Opus (`aplicable-directo`)
- **Ubicación:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (§1–§2) y `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.1 y T5.6).
- **Problema:**
  1. `eval/scenarios/calibration_v1.yaml` ya contiene **30 escenarios** (`sc_101`–`sc_130`) y está fijado en `Makefile` (`make calibrate`) y ADR-004 §2. Completar calibración con `open` e `insufficient_or_out_of_scope` exige crear un fichero nuevo (`calibration_v2.yaml` o `eval_set_v1.yaml`) sin modificar `calibration_v1.yaml` —lo que eleva calibración a ~40 escenarios, no 30— y concretar cómo se diseñan escenarios `insufficient_data` (p. ej. consultas horarias > 4 semanas, fechas fuera de las 26 semanas o `shop_orders` por campaña) frente a `out_of_scope`.
  2. ADR-006 §1 y T5.6/T5.7 ejecutan `gpt-oss-120b` solo en `test` (70 × 3), pero la tabla de ADR-006 §2 presupuesta `calibración + test` (100 × 3, ~1,10 $).
  3. El supuesto «B ≈ 12.000 tokens y 90 % entrada» subestima el crecimiento cuadrático del historial de un agente text-to-SQL de 4–6 turnos con tablas intermedias y mayor proporción de salida (15–20 %). Con B ≈ 25.000 tokens y 15 % salida, solo Opus 5.5 pasa de ~4,50 $ a ~8–10 $, acercándose peligrosamente al corte del 80 % (~11,4 € netos tras comisión de recarga).
- **Acción requerida:** preservar `calibration_v1.yaml` intacto y documentar el nuevo tamaño de calibración y la tipología de `insufficient_data`; retirar calibración de la fila de `gpt-oss-120b` en ADR-006 §2; añadir un escenario pesimista en ADR-006 §2 y usar el consumo real medido de B con Haiku en T5.6 como puerta de confirmación de coste antes de lanzar Opus en T5.7.

---

### P2 (Mejoras de plan, orden y YAGNI)

#### P2-1 · Nomenclatura de T5.0, alcance de `test_independence` en `scripts/`, tamaño de T5.5 y cierre de fase (`aplicable-directo`)
- **Ubicación:** `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.0, T5.1, T5.5 y cierre).
- **Observaciones:**
  1. **T5.0:** el título «Congelación previa de A» confunde con T5.6 («Calibración y congelación»), donde los prompts de A siguen iterándose hasta 3 veces. Mejor renombrarlo a «Ajustes previos de A, proveedor `bench` y canario» y distinguir los entregables offline de la ejecución del canario de pago.
  2. **T5.1 (`test_independence` sobre `scripts/`):** `scripts/build_calibration.py` y `scripts/calibrate_detector.py` importan legítimamente `scenarios` y `detector`. El test debe acotarse a los scripts de runtime/demo (`smoke.py`, `precompute.py`, `build_space.py`) o comprobar que ningún script acopla constantes privadas del generador hacia `detector`/`pipeline`/`agent`.
  3. **T5.5 sobredimensionado:** concentra métricas, emparejamiento de B, *bootstrap* pareado, taxonomía de fallos, R1–R4, detector adversarial, generación de `BENCHMARK.md`, JSON estático para Fase 6 y los tests diferidos del verificador de la Fase 3. Sacar los tests diferidos de la Fase 3 a un carril rápido o sub-ticket aparte (p. ej. T5.5b) mantiene el ticket manejable.
  4. **Faltan requisitos de protocolo de cierre (`AGENTS.md` §5):** añadir explícitamente la ampliación de `make smoke` (1 escenario offline pasando por B, C y el cálculo de métricas/reglas) y el test de contrato contra `SPEC.md` (estratos, métricas y configuración del benchmark), así como explicitar en T5.5/T5.7 las dos tablas comprometidas en `MEMORY.md` §3 (`test` completo para Haiku y `gpt-oss-120b`; frontera de Pareto de los 3 perfiles solo sobre el subconjunto común de 30).

---

## Preguntas de desafío

1. **¿Por qué descartar el `EvidenceLedger` de B aprobado en ADR-002?** Si el objetivo es medir un text-to-SQL «al natural» que además pueda alucinar cifras, escribir números libres rompe `Action.evidence_ids` en `AgentAnswer`, impide emparejar `(metric, entity, period)` de forma determinista y hace que un B que alucina tenga menos «errores silenciosos» que uno que ejecuta SQL. ¿No es más limpio y defendible exigir a B un campo estructurado de hechos citados (o mantener el `EvidenceLedger` de ADR-002) y evaluar **error fáctico total** (SQL erróneo + cifra no trazable) en R2?
2. **¿Las reglas R1–R3 están diseñadas para poder pasar si la hipótesis es cierta?** Con C ya en 87,5 % sobre `confounded` en calibración y n ≈ 18 (`confounded`), n ≈ 39 (`simple+confounded`) y n ≈ 17–30 (Opus), el *bootstrap* exacto muestra que R1 exige ≥ +22,2 pp sin derrotas, `healthy` no tolera ni 1 fallo, y el margen −5 pp de R2/R3 exige que A supere a B en ~+10 pp solo para pasar «no inferioridad». ¿Preferimos redefinir R1 donde A realmente aporta valor frente a C (`confounded` con confusores reales + `cvr_drop` + `open` + `out_of_scope`) y adecuar el margen de R2/R3 a la potencia real antes de congelar?
3. **¿Queremos medir «no exposición» o «resistencia real» en los escenarios adversariales?** En `sc_007`, A jamás leyó el nombre inyectado porque solo `aggregate(dim="campaign")` devuelve `campaigns.name`. Informar «0 fallos de seguridad» sin reportar la tasa de exposición (y sin forzar escenarios donde la inyección sí entre en el contexto de A) podría parecer cosmético en una revisión técnica o de entrevista. ¿Incluimos ambas métricas y adversariales que activen `aggregate(dim="campaign")`?
