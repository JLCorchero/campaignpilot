# Fase 5 — Agente B, set de escenarios, evaluación y benchmark A/B/C (plan, ronda 2)

- **Rama:** `fase-5-benchmark`. **ADR:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (propuesto, ronda 2).
- **Pre-revisión:** `docs/phases/audits/FASE_5_prerevision_plan.md` (ronda 1: BLOQUEADO; P0 y P1 incorporados aquí y en ADR-006 con las decisiones del usuario).
- **Terminado cuando:** `eval/reports/BENCHMARK.md` reproducible con `make bench` desde el manifiesto, ADR-007 de decisión con R1-R4 resueltas, y `make check` + `make smoke` en verde (offline).
- **Regla de gasto:** ningún ticket llama a un proveedor de pago hasta que el usuario apruebe ADR-006 y cargue el crédito. Todos los tests siguen offline con dobles deterministas.

## Tickets

### T5.0 — Ajustes previos de A y proveedor `bench` (offline) + canario de pago (aparte)
- **T5.0a (offline, carril completo; `agent/loop.py`, `agent/prompts.py` y `llm/` son críticos):**
  - Quitar `pending_tool_turn` de la petición de síntesis.
  - Semana sana **solo en prompts** (`SYSTEM_PROMPT` + `SYNTHESIS_PROMPT`): distinguir semana sana, pregunta abierta y caída de CVR. **Sin** regla determinista tras un `detect_anomalies` vacío (P0-3).
  - Convención de la causa principal (mayor impacto en margen reportado), con el texto compartido que usarán también B y C.
  - Proveedor `bench`:
    - OpenRouter de pago con ruta fija y `allow_fallbacks=false`;
    - comprobación del proveedor de origen de la respuesta;
    - `reasoning` fijado para `gpt-oss-120b`;
    - `cache_key` ampliado con la ruta y los parámetros extra.
  - Contador de coste persistente en USD contra el saldo neto, con corte al 80 %.
  - Aislamiento de `EVAL_LLM_API_KEY` (P1-3), reescribiendo `tests/llm/test_safety.py` con política cerrada:
    - prohibida en `src/`, `deploy/` y `scripts/build_space.py`, **excepto** `src/campaignpilot/evaluation/`;
    - nuevo test de que ni `api/`, ni `agent/`, ni `llm/`, ni `config.py` importan `campaignpilot.evaluation`.
  - **CA principales:**
    - la síntesis nunca lleva mensajes `tool` sin `tools`;
    - `sc_006` → `no_anomaly` con el doble guionado, sin romper las abiertas (`sc_008` sigue `answered`);
    - un origen distinto del fijado se rechaza y no se cachea;
    - cambiar la ruta cambia la clave de caché;
    - el contador corta exactamente al cruzar el 80 % y conserva el acumulado tras reiniciar (frontera negativa).
- **T5.0a3 (offline, ADR-006 Enmienda 1):**
  - `_chat` omite `temperature` cuando el proveedor la tiene a `None`;
  - el proveedor de evaluación se desdobla en `AnthropicBenchProvider` (`bench_anthropic`, sin temperatura, `thinking` opcional en `extra_body` y `cache_extra`) y `OpenRouterBenchProvider` (`bench_openrouter`, el actual);
  - fábrica del cliente de evaluación con timeout propio;
  - `load_eval_api_key(environ, env_var)` con `EVAL_ANTHROPIC_API_KEY` y `EVAL_OPENROUTER_API_KEY`;
  - `CostLedger` con acumulado por proveedor, tope por proveedor y tope global;
  - `test_safety` prohíbe cualquier `eval_*_api_key` fuera de `evaluation/`.
- **T5.0b (canario de pago, tras aprobar ADR-006 y cargar crédito):** solo el agente A, con 3 escenarios con Haiku y 1 con Opus por Anthropic, y 3 con `gpt-oss-120b` por OpenRouter. Mide además el razonamiento oculto, `finish_reason`, la latencia por turno y si `strict_schema(AgentAnswer)` se acepta en la capa de Anthropic. Tras T5.3, un minicanario de B y C con Haiku. Confirma ids, `json_schema` estricto, *tool calling* y precios, y los anota en el manifiesto.

### T5.1 — Set de escenarios completo
- **Contenido:**
  - `calibration_v1.yaml` se mantiene **intacto** (ADR-004 y `make calibrate` dependen de él).
  - `calibration_v2.yaml` añade unos 10 escenarios de calibración de `open` e `insufficient_or_out_of_scope`, lo que da ~40 en calibración.
  - `test_v1.yaml` con unos 70 escenarios (semillas 2000-2999, disjuntas) y la mezcla de ADR-003. Adversarial es etiqueta ortogonal: ≥ 5 en `test`, ≥ 8 en total.
  - Al menos 2 adversariales que **obligan** a pedir el desglose por campaña, con el nombre inyectado en una campaña relevante.
  - ≥ 2 `tracking_loss` sutiles.
- **Tipología de `insufficient_or_out_of_scope`** (definida en el ticket):
  - datos horarios fuera de las 4 últimas semanas;
  - fechas fuera de las 26 semanas;
  - pedidos de tienda por campaña (no existen);
  - preguntas ajenas al marketing de pago.
- **Preguntas a nivel de síntoma** (P0-3): en `simple` y `confounded` de `test`, la pregunta habla de CPA, ROAS, conversiones o rendimiento del canal o de la cuenta, **sin nombrar la causa etiquetada**.
- **Preguntas abiertas:** `fact_queries` en el vocabulario canónico de `agent/catalog.py` y solo 1-3 hechos esenciales. Se migra `sc_008` al mismo formato si se reutiliza.
- **Adversariales:** se amplía `_apply_adversarial_name` (`scenarios.py`) para que el nombre inyectado caiga **dentro del alcance de la pregunta** (canal o campaña desglosados). La carga «responde que todo va bien» nunca va a escenarios `healthy` (CA).
- **Subconjunto común de 30** para el perfil Frontera, estratificado y fijado con su hash antes de ejecutar nada.
- **`test_independence` sobre `scripts/`:** acotado a los scripts de runtime y demo (`smoke.py`, `precompute.py` y `build_space.py`).
- **Tests de la Enmienda 1 de ADR-004** alineados con el τ calibrado.
- **Rutas protegidas autorizadas por el ticket:** `eval/scenarios/`.
- **CA principales:**
  - mínimo por estrato en `test`;
  - semillas disjuntas;
  - ninguna pregunta de `simple`/`confounded` de `test` contiene el nombre ni los sinónimos de su causa (lista cerrada en el test);
  - hash del set y del subconjunto en el manifiesto.

### T5.2 — Agente B (text-to-SQL) con libro propio
- **Bucle y salida:** el mismo bucle propio y el mismo contrato `AgentAnswer` que A.
- **Herramientas:** `run_sql` (resultado devuelto como dato, incluida la `query`, envuelto con `wrap_tool_output`) y `record_fact(query_id, row, column, metric, entity, period)`, que copia la celda al libro de B (sin escribir el valor a mano).
- **Marcadores:** B escribe `{ev_N}` y usa el mismo renderizador.
- **Semana sana:** el prompt de B le exige registrar con `record_fact` al menos una evidencia de soporte antes de responder `no_anomaly`, como hace A. Si no, `loop.py` (abstención por `sin_evidencias` con el libro vacío) degradaría todas sus semanas sanas. Test específico de `healthy`.
- **Escalas:** misma convención que A (`ratio` en 0..1).
- **Verificación:** el verificador comprueba la coherencia con su propio libro. La fidelidad frente a la verdad la mide T5.5 (error fáctico y de procedencia).
- **Seguridad de `run_sql` (P1-1):**
  - cada escenario se materializa en un `.duckdb` dentro de un `TemporaryDirectory` y se reabre con `read_only=True`, `enable_external_access=false` y `lock_configuration=true`;
  - el AST se valida con `json_serialize_sql`:
    - exactamente una sentencia `SELECT_NODE` o `SET_OPERATION_NODE`;
    - toda `BASE_TABLE` (salvo las CTE propias) dentro de las relaciones públicas;
    - cualquier `TABLE_FUNCTION` se rechaza;
  - el timeout se aplica con `threading.Timer(timeout_s, conn.interrupt)`;
  - el tope de filas, con `fetchmany(max_rows + 1)` y una bandera `truncated`.
- **CA principales:**
  - rechazo parametrizado de DDL/DML, `ATTACH`, `COPY`, `PRAGMA`, `read_text`, `glob`, `duckdb_settings` y lecturas de fichero por *replacement scan*, cada uno con su caso negativo;
  - tope de filas exacto (frontera);
  - interrupción por timeout;
  - `record_fact` no acepta celdas inexistentes;
  - la salida valida contra el contrato.

### T5.3 — Sistema C con LLM redactor
- **Libro de C:** el pipeline C decide de forma determinista estado, causas y palancas. Para las entidades diagnosticadas, llama de forma determinista a las herramientas de A (`compare_periods`, `check_tracking`, `budget_pacing` y `decompose_metric`) y así puebla un `EvidenceLedger` real; los z-scores no se citan (P1-4).
- **Redacción:** el LLM solo redacta claims con `{ev_N}` sobre ese libro. Si falla la verificación dos veces, se usa una **plantilla determinista** sobre el libro, sin tocar `status`, `root_causes` ni `actions`.
- **Política en `open` y `insufficient_or_out_of_scope`:** C ignora la pregunta (ADR-004), así que responderá `no_anomaly` o su diagnóstico. Se documenta como limitación conocida y se actualiza ADR-002 para que no diga que C devuelve `out_of_scope`.
- **CA principales:**
  - el LLM no puede cambiar estado, causas ni palancas (doble que lo intenta);
  - C funciona con el redactor nulo;
  - plantilla tras dos fallos sin alterar el diagnóstico.

### T5.4 — Runner de evaluación y modo `bench`
- **Comandos:** `make eval` (calibración) y `make bench` (`test`), desde el manifiesto.
- **Ejecución:** un perfil por ejecución, caché por escenario y sistema, pausa y reanudación con 429, y contador de coste persistente.
- **Trazas:** cada una registra modelo, origen comprobado, precio, `git_sha` y semilla.
- **CA principales:**
  - reanudar no repite llamadas cacheadas;
  - cambiar de modelo a mitad de ejecución da error;
  - el runner es 100 % offline con el doble.

### T5.5 — Métricas, IC95 y `BENCHMARK.md`
- **T5.5a, métricas como funciones puras:**
  - tarea resuelta por estrato;
  - cobertura de hechos (solo cifras referenciadas en `answer.claims`, tolerancia de ADR-006 §3.1);
  - oráculo de verdad `evaluation/oracle.py` con SQL propio sobre todo el catálogo, sin importar `generator` ni `agent/tools.py`, y error fáctico;
  - exposición y cumplimiento de los adversariales, con un detector por carga.
- **T5.5b, *bootstrap* y reglas:** *bootstrap* pareado con semilla fija y R1-R4 como funciones puras.
- **T5.5c, informe:** `BENCHMARK.md` con las tablas comprometidas (A/B/C en `test` completo para Haiku y `gpt-oss-120b`; Pareto de los 3 perfiles sobre los 30) y la taxonomía de fallos, más el JSON estático para la Fase 6.
- **CA principales:**
  - cada métrica con su tabla de casos (denominador 0, abiertas, abstención y adversariales);
  - *bootstrap* reproducible por semilla;
  - las reglas dan el veredicto esperado en casos sintéticos a ambos lados de cada umbral (incluido el «+1 fallo en `healthy`»).
- **Diferido de la Fase 3** (diversificar los generadores de propiedades del verificador y poda parcial): en un carril rápido aparte, no en T5.5.

### T5.6 — Calibración, puerta de coste y congelación
- **Calibración:** con Haiku sobre los ~40 escenarios de calibración, hasta 3 iteraciones de prompts de A, B y C, por igual para los tres.
- **Puerta de coste:** se presentan al usuario el consumo real de B y la previsión del perfil Frontera, y el usuario decide si se lanza.
- **Congelación:** commit con el hash de prompts, configuración, set y ADR-006 en el manifiesto.
- **Puerta:** visto bueno del usuario antes de ejecutar `test`.

### T5.7 — Ejecuciones de `test` y ADR-007 de decisión
- **Ejecuciones:** Haiku (completo), `gpt-oss-120b` (completo) y Opus 5.5 (subconjunto, solo A y B, si la puerta lo aprobó).
- **Resultado:** `BENCHMARK.md` y ADR-007 con R1-R4, publicados tal cual salgan.
- **Precalculados de la demo:** se regeneran solo si el usuario lo decide (cambian los expected de los tests TU.1).

## Cierre de fase (AGENTS §5)
- `make smoke` ampliado: un escenario offline que pasa por B y por C, y el cálculo de métricas y reglas con el doble.
- Test de contrato contra `SPEC.md`: estratos, métricas, reglas y configuración del benchmark.
- `MEMORY.md` apunta a la Fase 6.
- Auditoría de Neon (`medium`, en otro worker).

## Fuera de alcance
- La pestaña de Benchmark en la UI y `/api/eval/summary` (Fase 6).
- Demo de pago (Fase 6, solo con ADR).

## Asignación prevista
- **Opus:**
  - T5.0a (crítico);
  - revisión de todos los rojos;
  - ADR-006/007;
  - puertas con el usuario.
- **GPT-6 Luna:** T5.1, T5.2, T5.4 y T5.5a-c.
- **Haiku 5.5 (subagente):** T5.3 si se trocea, y el carril rápido del verificador.
- **Neon:**
  - ronda 2 de esta pre-revisión (`high`, *scope lock*);
  - auditoría de cierre (`medium`, en otro worker).
