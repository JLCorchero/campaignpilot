# Evaluación — Propuesta: Haiku 5.5 y Opus 5.5 por la API directa de Claude

- **Fecha:** 2026-12-12
- **Auditor:** Gemini 4 Neon (medium)
- **Documentos revisados:** `AGENTS.md`, `SPEC.md`, `MEMORY.md`, `docs/adr/ADR-003-protocolo-evaluacion.md`, `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md`, `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md`, `src/campaignpilot/llm/providers.py`, `src/campaignpilot/llm/cache.py`, `src/campaignpilot/llm/schema.py`, `src/campaignpilot/agent/loop.py`, `src/campaignpilot/evaluation/bench_provider.py`, `src/campaignpilot/evaluation/cost.py`, `tests/llm/test_safety.py`.

---

## Veredicto: APROBADO CON CONDICIONES

La propuesta de llevar **Haiku 5.5** y **Opus 5.5** a la API directa de Anthropic (vía capa compatible con el SDK `openai`, reutilizando crédito ya pagado) y dejar **OpenRouter** solo para `openai/gpt-oss-120b` (~5 €) **es técnicamente mejor y económicamente más sensata que pasar todo por OpenRouter**:
1. Elimina un intermediario y su comisión (~5,5 %) para los dos modelos más caros del benchmark.
2. Mantiene intacta la validez interna de las reglas de decisión: **R1** (A vs C) y **R2** (A vs B) se evalúan dentro de Haiku 5.5 (mismo proveedor), **R3** (A con Haiku vs B con Opus) se evalúa dentro de Anthropic, y `gpt-oss-120b` compara A/B/C dentro de OpenRouter. Incluso con OpenRouter único, el motor de inferencia subyacente de Claude y `gpt-oss-120b` ya era distinto.
3. Los dos problemas críticos detectados —rechazo HTTP 400 con `temperature < 1` y *thinking* activado por defecto en Claude 5— **son propios de los modelos de Anthropic y existirían exactamente igual pasando por OpenRouter**. Descubrirlos antes del canario evita gasto desperdiciado.

Sin embargo, **no debe enmendarse ADR-006 ni lanzarse T5.0b** hasta resolver las dos condiciones **P0** (aprobación del usuario para la excepción de temperatura y para el presupuesto recalculado con *thinking*) y los ajustes **P1** en código.

---

## Hallazgos

### P0 — Bloqueantes (requieren decisión del usuario antes de enmendar ADR-006 y lanzar T5.0b)

#### P0-1 (`escalar`) — Conflicto con el invariante `temperature=0` y preservación de ADR-003
- **Problema:** `AGENTS.md` §2 (Invariante 1) y ADR-006 §1 exigen `temperature=0` siempre. En Claude 4.7+/5.x, enviar `temperature < 1` o `top_p != 0.99` devuelve **HTTP 400** (tanto en la API directa como en OpenRouter).
- **¿Exige consulta al usuario?** **Sí, obligatoria** (`AGENTS.md` §5: cambio de invariante y de parámetros de evaluación).
- **Propuesta de enmienda limpia (sin romper ADR-003 ni la demo):**
  1. **Producto / demo (sin cambios):** `Settings.llm_temperature` sigue fijado a `0.0` (Groq / OpenRouter `:free` con `gpt-oss-120b`).
  2. **Benchmark (`evaluation/`):** enmendar Invariante 1 y ADR-006 §1 para permitir omitir `temperature` y `top_p` exclusivamente en modelos cuya API los rechaza con HTTP 400 (Claude 4.7+/5.x), registrando `temperature: null` de forma explícita en el manifiesto, en cada traza y en `cache_extra`.
  3. **Reproducibilidad vs determinismo (ADR-003):** declarar honestamente que, sin `temperature=0` y con *thinking* activo, el muestreo de Claude es estocástico. La reproducibilidad de `make bench` y `BENCHMARK.md` se apoya en la **caché local persistida** + semillas fijas + métricas/bootstrap deterministas. Para proteger la validez estadística, ADR-006 debe añadir la regla: **una vez congelado el commit de `test` (T5.6), ninguna respuesta cacheada válida se invalida ni se remuestrea** (evita sesgo de selección). La varianza de muestreo remanente queda absorbida de forma natural en el IC95 por *bootstrap* pareado.

#### P0-2 (`escalar`) — Impacto del *thinking* por defecto en el presupuesto (el pesimista casi se duplica)
- **Problema:** La estimación de ADR-006 §2 ($6,20 base / $12,65 pesimista) no contempla los tokens de razonamiento de Claude 5, que se facturan como **tokens de salida** ($0,50/MTok en Haiku 5.5 y **$20,00/MTok en Opus 5.5**) y no son visibles en la capa compatible con OpenAI.
- **Impacto:** En el recálculo de la sección siguiente, el coste total sube a **~$10,77 base / ~$24,57 pesimista**, y el perfil Frontera (Opus 5.5, 30 escenarios × A y B) pasa de $4,50–$9,50 a **~$8,40–$19,70**.
- **Condición antes de T5.0b:**
  1. El usuario debe aprobar el nuevo techo de gasto (p. ej., ~5 € en OpenRouter para `gpt-oss-120b` + un tope explícito en USD para el crédito de Anthropic + tope global conjunto).
  2. En el canario (T5.0b) se debe medir el consumo real de *thinking* y comprobar si la capa acepta limitar o desactivar el razonamiento (`extra_body`), **sin** lanzar calibración ni Opus hasta ver esas cifras.

---

### P1 — Importantes (ajustes técnicos obligatorios en T5.0a2 / T5.0b)

#### P1-1 (`aplicable-directo`) — `_chat()` siempre envía `temperature` y la caché no la incluye en `cache_extra`
- **Evidencia:** En `src/campaignpilot/llm/providers.py:147`, `_chat()` añade incondicionalmente `"temperature": provider.temperature` a `kwargs`. Con Claude 5 esto producirá HTTP 400 sistemático. Además, `src/campaignpilot/llm/cache.py:13-28` no incluye `temperature` salvo que viaje en `cache_extra`.
- **Corrección en T5.0a2:**
  - Cambiar `_ChatProvider.temperature` a `float | None` y en `_chat()` incluir `"temperature"` solo cuando `provider.temperature is not None`.
  - Incluir `"temperature"` (con valor `0.0` o `None`) y la configuración de `thinking` en `cache_extra` de los proveedores de evaluación para que cualquier cambio invalide la caché automáticamente.

#### P1-2 (`aplicable-directo`) — Riesgo de truncamiento (`max_tokens=4096`) y timeouts (`30 s` / `60 s`) por *thinking*
- **Evidencia:** En `src/campaignpilot/agent/loop.py:38-39`, `AgentConfig` fija `max_tokens = 4096` y `time_budget_s = 60.0`; en `src/campaignpilot/llm/providers.py:12`, `LLM_HTTP_TIMEOUT_S = 30.0`.
- **Problema:** En Anthropic, `max_tokens` abarca **thinking + salida visible**. Si un turno complejo de síntesis o de B (text-to-SQL) consume 3.200–4.000 tokens de *thinking*, el JSON final quedará truncado o vacío (`finish_reason="length"`), generando falsos `sintesis_invalida` que penalizarían artificialmente a A y B en Claude. Igualmente, un turno con *thinking* profundo en Opus 5.5 puede superar 30 s HTTP o agotar los 60 s acumulados del bucle.
- **Corrección en T5.0a2 / T5.0b:**
  - Permitir timeout HTTP configurable al instanciar el cliente `OpenAI(...)` en `evaluation/` (p. ej. 90–120 s), manteniendo `LLM_HTTP_TIMEOUT_S = 30.0` intacto en la demo.
  - En el canario (T5.0b), inspeccionar `finish_reason`, `completion_tokens` frente a la longitud visible y la latencia por turno. Si `max_tokens=4096` se acerca al tope o trunca, elevar `max_tokens` (y si procede `time_budget_s`) en la configuración del benchmark antes de calibrar.

#### P1-3 (`aplicable-directo`) — Adaptación de `BenchProvider`, `CostLedger` y `test_safety.py` a dos proveedores
- **Evidencia:** `src/campaignpilot/evaluation/bench_provider.py` solo modela OpenRouter con `name = "bench"` y una sola clave `EVAL_LLM_API_KEY`; `src/campaignpilot/evaluation/cost.py` persiste un único escalar `spent_usd` contra un único `net_balance_usd`; `tests/llm/test_safety.py` solo escanea `eval_llm_api_key`.
- **Corrección en T5.0a2:** Ver sección «Cambios concretos en ADR-006, T5.0a2 y T5.0b» más abajo (dos nombres de proveedor `bench_anthropic` / `bench_openrouter`, `CostLedger` con acumulados y topes por proveedor + tope conjunto, claves `EVAL_ANTHROPIC_API_KEY` y `EVAL_OPENROUTER_API_KEY` bloqueadas en `test_safety.py`).

---

### P2 — Menores / documentación y higiene

#### P2-1 (`escalar`) — Comparabilidad de latencia y estatus «no de producción» de la capa compatible
- **Observación:** Al coexistir API directa de Anthropic (con *thinking*) y OpenRouter (con `reasoning: low`) en el mismo benchmark, la latencia p50/p95 y el coste por tarea resuelta (R4) reflejan diferencias de pasarela y de presupuesto de razonamiento, no solo del modelo. Además, la capa compatible de Anthropic ignora `strict` en definiciones de herramientas (a diferencia de OpenRouter/OpenAI).
- **Acción:** Declarar explícitamente estas dos diferencias en ADR-006 y en `BENCHMARK.md` junto a la tabla de latencia y R4. No afectan a la validez de R1, R2 ni R3.

#### P2-2 (`aplicable-directo`) — Izado de mensajes `system` y subconjunto de JSON Schema en Anthropic
- **Observación:** `loop.py` ya construye un único mensaje `system` al principio tanto en el bucle (`line 151`) como en la síntesis (`line 340`), por lo que el izado de mensajes `system` de Anthropic no altera el comportamiento de A. Sin embargo, habrá que mantener esta misma disciplina en B (T5.2) y C (T5.3).
- **Acción:** Verificar en T5.0b que `strict_schema(AgentAnswer)` (`src/campaignpilot/llm/schema.py`) es aceptado sin HTTP 400 por `response_format` (`json_schema`, `strict: true`) en la capa compatible de Anthropic.

---

## Recálculo de la estimación de coste (con *thinking* explícito)

### Supuestos explícitos de tokens de razonamiento (facturados como salida)
Los tokens de *thinking* no se devuelven en la capa compatible con OpenAI, por lo que **no se reinyectan como entrada** en turnos posteriores; solo se facturan como salida en el turno en que se generan.

- **Turnos medios por escenario:** A ≈ 4 turnos (pesimista 5); B ≈ 6 turnos (pesimista 8); C ≈ 1,2 turnos (pesimista 2).
- **Supuesto base de *thinking* (moderado):**
  - A: **+2.000** tokens/escenario (~500/turno)
  - B: **+4.500** tokens/escenario (~750/turno)
  - C: **+500** tokens/escenario (~400/turno)
- **Supuesto pesimista de *thinking* (adaptativo alto sin límite efectivo):**
  - A: **+5.000** tokens/escenario (~1.000/turno)
  - B: **+12.000** tokens/escenario (~1.500/turno)
  - C: **+1.500** tokens/escenario (~750/turno)
- **Tarifas (ADR-006 §2):** Haiku 5.5 a $0,10 / $0,50 por MTok; Opus 5.5 a $4,00 / $20,00 por MTok; `gpt-oss-120b` a $0,33 / $0,71 por MTok (sin cambio, ya lleva `reasoning: low`).

### Tabla recalculada (USD)

| Ejecución | Proveedor | Escenarios × sistemas | ADR-006 Base | Base + *thinking* | ADR-006 Pesimista | Pesimista + *thinking* |
|---|---|---|---:|---:|---:|---:|
| Canario A (Haiku 3, Opus 1) + minicanario B/C (Haiku 3) | Anthropic | — | ~0,09 $ | **~0,14 $** | ~0,18 $ | **~0,31 $** |
| Canario A (`gpt-oss` 3) | OpenRouter | — | ~0,01 $ | **~0,01 $** | ~0,02 $ | **~0,02 $** |
| Haiku 5.5 · calibración | Anthropic | 40 × 3 × 3 iter. | ~0,50 $ | **~0,92 $** | ~0,90 $ | **~2,01 $** |
| Haiku 5.5 · `test` | Anthropic | 70 × 3 | ~0,30 $ | **~0,55 $** | ~0,55 $ | **~1,20 $** |
| `gpt-oss-120b` · `test` | OpenRouter | 70 × 3 | ~0,80 $ | **~0,80 $** | ~1,50 $ | **~1,50 $** |
| Opus 5.5 · subconjunto (A y B) | Anthropic | 30 × 2 | ~4,50 $ | **~8,40 $** | ~9,50 $ | **~19,70 $** |
| **Subtotal Anthropic** | Anthropic | | ~5,39 $ | **~10,01 $** | ~11,13 $ | **~23,22 $** |
| **Subtotal OpenRouter** | OpenRouter | | ~0,81 $ | **~0,81 $** | ~1,52 $ | **~1,52 $** |
| **Total global** | Ambos | | **~6,20 $** | **~10,82 $** | **~12,65 $** | **~24,74 $** |

### Lectura operativa del recálculo
- **OpenRouter (~5 € prepago ≈ 4,80–5,00 $ netos):** sobrado (gasto pesimista ~1,52 $, muy por debajo del corte del 80 % ≈ 3,85 $).
- **Haiku 5.5 (calibración + `test`):** el *thinking* duplica su coste, pero sigue siendo muy asumible (**~1,60 $ base / ~3,50 $ pesimista**).
- **Opus 5.5 (30 escenarios × A y B):** es el verdadero riesgo presupuestario (**~8,40 $ base / ~19,70 $ pesimista**). La puerta de coste tras calibración es ahora **crítica**: debe recalcular Opus usando la media real de `tokens_out` medida en A y B con Haiku (y ajustada con el canario de 1 escenario de Opus).

### Cómo medir y controlar el *thinking* en el canario (T5.0b)
1. **Medición:** registrar en cada turno del canario `usage.completion_tokens`, `completion_tokens_details` (si la capa lo expone), `finish_reason`, latencia y una estimación de tokens visibles (`len(texto + tool_calls_json) / 4`). La diferencia `completion_tokens − visible_est` da una cota fiable del *thinking* oculto.
2. **Control (opcional, a probar en el canario):** en 1 llamada de prueba del canario, comprobar si la capa compatible acepta `extra_body={"thinking": {"type": "enabled", "budget_tokens": 1024}}` (mínimo de Anthropic) o `{"type": "disabled"}`.
   - **Recomendación:** **no desactivar el *thinking*** en Claude 5 si es el modo natural del modelo (desactivarlo devaluaría el perfil Frontera y puede dar HTTP 400). Si el consumo de Opus en el canario supera el presupuesto, fijar un `budget_tokens` explícito y **simétrico** (o reducir el subconjunto de Opus / mantener la puerta de coste) y registrarlo en el manifiesto y en `cache_extra`.

---

## Cambios concretos en ADR-006, T5.0a2 y T5.0b

### 1. Enmienda a ADR-006
- **§1 Proveedores:** desdoblar en **Anthropic API directa** (`base_url="https://api.anthropic.com/v1/"`, sin `provider.order` ni comprobación de origen) para Haiku 5.5 y Opus 5.5, y **OpenRouter prepago** (con `provider.order`, `allow_fallbacks=false`, comprobación de origen y `reasoning`) para `gpt-oss-120b`.
- **§1 Temperatura y *thinking*:** añadir la excepción acotada al invariante `temperature=0` para Claude 4.7+/5.x (omitir `temperature` y `top_p`, registrar `temperature: null` en manifiesto y caché) y documentar el *thinking* por defecto.
- **§1 Claves:** usar nombres explícitos **`EVAL_ANTHROPIC_API_KEY`** y **`EVAL_OPENROUTER_API_KEY`** (sustituyendo a `EVAL_LLM_API_KEY`), ambas restringidas a `src/campaignpilot/evaluation/`.
- **§2 Estimación y topes:** sustituir la tabla por la recalculada con *thinking*; fijar **tope por proveedor** (OpenRouter: ~5 € prepago, corte al 80 % del saldo neto; Anthropic: tope en USD aprobado por el usuario sobre su crédito existente, corte al 80 %) **y tope global conjunto** en USD.
- **§5 Reproducibilidad:** añadir la regla de no invalidar ni remuestrear respuestas cacheadas de `test` tras el commit de congelación (T5.6), y declarar la limitación de comparabilidad de latencia entre pasarelas.

### 2. Cambios en T5.0a2 (offline)
- **`src/campaignpilot/llm/providers.py`:**
  - `_ChatProvider.temperature: float | None`; en `_chat()`, omitir `"temperature"` cuando sea `None`.
- **`src/campaignpilot/evaluation/bench_provider.py`:**
  - Separar en `OpenRouterBenchProvider` (`name="bench_openrouter"`, `temperature=0.0`, `provider.order` + `allow_fallbacks=False`, validación de `completion.provider`) y `AnthropicBenchProvider` (`name="bench_anthropic"`, `temperature=None`, sin `provider.order` ni validación de origen OpenRouter, `thinking` opcional en `extra_body` y en `cache_extra`, validación ligera de que `completion.model` no esté vacío).
  - Timeout HTTP configurable en la fábrica del cliente `OpenAI(...)` de evaluación (p. ej. 90–120 s).
  - `load_eval_api_key(environ, env_var)` soportando `EVAL_ANTHROPIC_API_KEY` y `EVAL_OPENROUTER_API_KEY`.
- **`src/campaignpilot/evaluation/cost.py`:**
  - Extender `CostLedger` para persistir `spent_by_provider: dict[str, float]` y `spent_usd: float` (total) en el mismo fichero atómico, validando tanto el corte del 80 % del proveedor activo como el corte del 80 % del tope global conjunto.
- **`tests/llm/test_safety.py`:**
  - Ampliar el escaneo cerrado para prohibir `eval_anthropic_api_key`, `eval_openrouter_api_key` y `eval_llm_api_key` (o cualquier referencia `eval_*_api_key`) en `Settings`, `src/` (salvo `evaluation/`), `deploy/` y `scripts/build_space.py`.
  - Mantener el test de que `api/`, `agent/`, `llm/` y `config.py` no importan `campaignpilot.evaluation`.

### 3. Cambios en T5.0b (canario de pago)
- Ejecutar el canario de A sobre ambas pasarelas: 3 Haiku + 1 Opus por Anthropic, 3 `gpt-oss-120b` por OpenRouter.
- Añadir como salidas obligatorias del canario en el manifiesto/informe:
  1. Confirmación de `json_schema` estricto (`strict_schema(AgentAnswer)`) y *tool calling* en la capa compatible de Anthropic.
  2. `tokens_out` real, estimación de *thinking* oculto, `finish_reason` (comprobar 0 truncamientos con `max_tokens=4096`) y latencia máxima por turno.
  3. Resultado de la sonda de `thinking` (`budget_tokens`) si el consumo real supera la estimación base.

---

## Preguntas de desafío

1. **Capa compatible con OpenAI vs SDK oficial `anthropic`:** Anthropic advierte que su capa compatible «no es una solución de producción», no expone el texto de *thinking* y rechaza `{"type": "adaptive"}` con 400. Si en T5.0b descubrimos que el *thinking* por defecto dispara el coste de Opus o impide controlarlo vía capa OpenAI, ¿preferimos acotar el subconjunto de Opus/aceptar ese coste o dejamos pre-acordado el plan B de añadir el SDK oficial `anthropic` solo para `evaluation/`?
2. **Simetría de *thinking* en R3 (Haiku 5.5 vs Opus 5.5):** Si por presupuesto acabamos limitando `budget_tokens` en Opus 5.5 pero dejamos el *thinking* por defecto en Haiku 5.5 (o viceversa), ¿no estaríamos debilitando artificialmente a B con Opus en la hipótesis R3? Conviene fijar antes del canario que cualquier límite de *thinking* se aplica de forma coherente o se documenta como restricción de presupuesto en R3.
3. **Alineación de `max_tokens` y `time_budget_s` entre demo y benchmark:** Si el canario demuestra que `max_tokens=4096` trunca respuestas de Claude 5 por culpa del *thinking*, subir `max_tokens` (p. ej. a 8192) solo en el benchmark separa ligeramente el `AgentConfig` evaluado del desplegado en la demo (4096). ¿Se adopta el nuevo `max_tokens` solo en la configuración del benchmark (registrado en el manifiesto) o también en el valor por defecto de `AgentConfig`?
