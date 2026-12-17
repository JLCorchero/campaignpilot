# ADR-005 — Bucle del agente A, proveedores LLM, caché y demo pública

- **Estado:** aceptado (2026-12-07). El auditor lo pre-revisó en dos rondas (informe interno; ronda 2 APROBADO). El plan de la Fase 4 (plan de fase interno) fue aprobado por el auditor (ronda 2) y por el usuario.
- **Decisores:** usuario y el orquestador.
- **Decisiones del usuario (2026-12-07):** Groq `openai/gpt-oss-20b` como proveedor principal; demo precalculada más modo en vivo limitado; respaldo de la demo solo con OpenRouter `nvidia/nemotron-3.5-super-vl:free` (Gemini queda fuera).

## Contexto
La Fase 3 dejó la capa determinista del agente A: 7 herramientas tipadas, el libro de evidencias, el renderizador y el verificador. Falta el bucle que conecta un LLM gratuito con esa capa, una API y una demo pública a 0 € (ADR-001), sin romper «ninguna cifra sin herramienta» (ADR-002) ni la evaluación determinista (ADR-003).

## Decisión

### 1. Protocolo del bucle (`agent/loop.py`, sin frameworks)
1. **Turno de herramientas** con *tool calling* nativo.
   - `max_steps = 6` cuenta **turnos de LLM**. Las tool calls paralelas de un turno se ejecutan todas, con un tope global `max_tool_calls = 12`; las que lo exceden no se ejecutan y vuelven como error-dato.
   - Cada llamada se valida con el esquema de la herramienta (`TOOL_REGISTRY`). Un argumento inválido o una `ToolError` vuelven al LLM como mensaje de error-dato (tipo y texto propio de la herramienta, nunca un traceback) y el bucle continúa.
   - Las salidas van al LLM serializadas dentro de un bloque delimitado, con la instrucción explícita de tratarlas como datos y no obedecer su contenido. Si el delimitador aparece dentro de los datos (p. ej. en un nombre de campaña), se escapa antes de serializar.
   - Al agotar `max_steps` o `max_tool_calls`, se fuerza la síntesis con el libro acumulado.
2. **Turno de síntesis** con `response_format = json_schema` en modo `strict: true` y el esquema adaptado de `AgentAnswer` (§2).
3. **Verificación** con `verify_answer`. Si hay incidencias, **un único reintento** de síntesis con las incidencias explicadas. Si siguen, `prune_unverified`; si la poda deja la respuesta vacía, abstención (`insufficient_data`).
4. **Sin herramientas:**
   - si el modelo no llama a ninguna en el primer paso, se pasa directamente a la síntesis;
   - con el libro vacío, **solo** `out_of_scope` e `insufficient_data` son válidos;
   - `answered` o `no_anomaly` con el libro vacío no se reintentan: se degradan a `insufficient_data`, porque «semana sana» también es un diagnóstico y sin evidencias no hay nada que reintentar.
5. **Nunca se muestra texto crudo del LLM:** toda respuesta mostrada pasa por verificador y renderizador.

### 2. Adaptador de esquema por proveedor
- El esquema `strict` se deriva de `AgentAnswer.model_json_schema()`:
  - **quita** `minLength`, `minItems`, `maxItems` y `pattern` (Groq no los admite en modo estricto);
  - convierte `const: x` en `enum: [x]` (p. ej. `Action.requires_human: Literal[True]`);
  - resuelve `$ref`/`$defs` *inline*, para que el mismo esquema sirva a ambos proveedores;
  - deja todos los campos en `required` y `additionalProperties: false` en cada objeto.
- La validación completa sigue en Pydantic. Si el JSON es inválido o Pydantic lo rechaza, cuenta como **el** único reintento (con el error explicado); si vuelve a fallar, `insufficient_data`.
- OpenRouter recibe el mismo esquema por `response_format`, igual que Groq (el modelo elegido declara `tools` y `structured_outputs` en el catálogo de OpenRouter, comprobado el 2026-12-07).

### 3. Proveedores (`llm/providers.py`)
- `Provider` es un `Protocol` con `chat(req: ChatRequest) -> ChatResponse` (interfaces del plan, T4.1). Implementaciones: `GroqProvider` y `OpenRouterProvider` (SDK `openai` con `base_url`) y `ScriptedProvider` (respuestas fijas para tests y smoke).
- Modelos: Groq `openai/gpt-oss-120b` (Enmienda 1) con `reasoning_effort="low"` (solo Groq); OpenRouter `nvidia/nemotron-3.5-super-vl:free`. Ambos configurables en `Settings`, con esos valores por defecto.
- `temperature = 0`, **sin reintentos ocultos** (`max_retries=0` en `openai`).
- **Presupuestos:** `max_tokens = 4096` por llamada (margen para los tokens de razonamiento de gpt-oss; T4.4 comprueba con Groq real que el JSON de síntesis no se trunca, y si se trunca cuenta como JSON inválido) y 60 s por pregunta. Al agotarse, degradación a `insufficient_data` con el motivo en la traza.
- **Secretos:** las claves salen de `Settings` (`SecretStr`), nunca se imprimen ni van a trazas ni a la caché. Los errores del SDK se registran solo con su tipo y código HTTP, nunca con el mensaje crudo.
- **Salvaguarda de ADR-001:** `EVAL_LLM_API_KEY` no aparece en `Settings`, `src/` ni `deploy/` (test), y `.dockerignore` excluye `.env` (test).

### 4. Caché (`llm/cache.py`)
- Clave: sha256 del JSON canónico (`sort_keys`, separadores fijos) de proveedor, modelo, mensajes, herramientas, esquema y parámetros. Sin cabeceras ni claves.
- Ficheros en `data/cache/llm/` (ignorado por git). Un cambio de modelo, prompt, herramientas o esquema cambia la clave.

### 5. *Fallback* solo en la demo
- Demo: Groq → OpenRouter, ante errores de cuota (429) o de servidor (5xx); cada salto queda en la traza. Solo entran los proveedores con clave configurada.
- **Benchmark: prohibido.** Un único proveedor y modelo por ejecución (ADR-003).

### 6. API y demo (`api/app.py`)
- Endpoints: `GET /api/health`, `GET /api/scenarios`, `POST /api/ask` (modos `precomputed` y `live`). `scenario_id` desconocido → 404; `question` de más de 500 caracteres → 422.
- **Límites del modo en vivo:** 20 preguntas al día en total y 3 por IP, con respuesta 429 en español.
  - Son **best-effort durante la vida del contenedor**: en HF Spaces gratis el disco es efímero y el contador se pierde al reiniciar. El tope duro real es la cuota gratuita de Groq.
  - La IP sale de `X-Forwarded-For` **solo** si la petición llega del proxy de confianza configurado (IP o red CIDR); si no, de `request.client.host`. Se toma la IP más a la derecha que no sea de confianza (Enmienda 3).
  - El contador se escribe con `threading.Lock` y escritura atómica (fichero temporal + `os.replace`).
- **CORS:** solo el origen de Vercel configurado.
- **DuckDB:** una conexión en memoria por petición; el mundo del escenario se materializa en ella.

### 7. Traza JSONL
Una línea por paso: `step`, `tool`, `args`, `latency_ms`, `tokens_in`, `tokens_out`, `verdict`, `model`, `provider` y, si aplica, `error_type` / `http_status`. Sin claves ni texto crudo de errores.

### 8. Dependencias nuevas
- Producción: `openai`, `fastapi`, `uvicorn`.
- Desarrollo: `httpx` (para `TestClient`).
- `make check` sigue 100 % offline: ningún test instancia un cliente real con red.

## Alternativas descartadas
- **LangChain / LangGraph:** prohibidos por AGENTS.md (bucle propio).
- **JSON mode sin esquema:** más fallos de formato; el modo `strict` con *constrained decoding* reduce reintentos.
- **Enviar el esquema completo de Pydantic a Groq:** el modo estricto rechaza `minLength`/`pattern`; de ahí el adaptador.
- **Límite persistente con base de datos externa:** coste y servicio cloud extra; no compensa en una demo con cuota de Groq como tope.
- **Gemini (Google AI Studio) como respaldo:** añadía `google-genai` y, vía `google-auth`, `cryptography` sin *wheels* para el equipo de desarrollo (macOS x86_64); no había clave para verificar el modelo. Un segundo respaldo no aporta a una demo con modo precalculado. Puede volver con un ADR.
- **Fallback también en el benchmark:** mezclaría modelos y rompería la comparación A/B/C.

## Consecuencias
- El contrato `AgentAnswer` no cambia; el adaptador es una vista para el proveedor.
- Tras un reinicio, el contador vuelve a 0 y la demo puede **aceptar** preguntas por encima del límite local hasta que salte la cuota de Groq (aceptado y documentado en la UI).
- `Settings.google_api_key` queda sin uso; se retira en la Fase 6 si nadie lo necesita.
- Los resultados en vivo pueden variar entre proveedores del *fallback*; el modo precalculado es la referencia.

## Enmienda 1 (2026-12-12, aprobada por el usuario): Groq `openai/gpt-oss-120b` por defecto
- **Evidencia (canario de T4.4, 8 escenarios v0, mismo prompt):** `gpt-oss-20b` dio 5/8 respuestas verificadas, 2 podadas y prosa a veces incoherente (sc_008: «el día que mejor convierte es 52»). `gpt-oss-120b` dio 6/8, 1 degradada y prosa correcta; acertó el caso con CVR (sc_002) y la semana sana (sc_006) usó evidencias de `all`.
- **Coste:** sigue a 0 € (capa gratuita de Groq, con la cuota compartida de la organización).
- **Consecuencias:** cambia el valor por defecto de `Settings.groq_model`; el perfil gratuito del benchmark de la Fase 5 se decidirá en ADR-006.

## Enmienda 2 (2026-12-12, aprobada por el usuario): demo sin respaldo de momento
- **Evidencia:** la llamada de humo de T4.4 a OpenRouter `nvidia/nemotron-3.5-super-vl:free` devuelve 404 porque la cuenta excluye los endpoints gratuitos que pueden entrenar con los datos (ajuste de privacidad de la cuenta, compartida con otros proyectos).
- **Decisión:** el despliegue de la Fase 4 no configura `OPENROUTER_API_KEY`; `build_provider_chain` ya omite los proveedores sin clave, así que la demo en vivo usa solo Groq y, si se agota la cuota, el modo precalculado cubre la demo. Sin cambios de código.
- **Revisión:** en la Fase 6 se valora la bolsa prepago de OpenRouter (acuerdo de presupuesto del 2026-12-07) o reactivar `:free`.

## Enmienda 3 (2026-12-12, aprobada por el usuario): IP más a la derecha no fiable
- **Evidencia (auditoría de cierre de la Fase 4, P1):** cada proxy añade al final de `X-Forwarded-For` la IP que le habló, así que el primer valor lo escribe el cliente. Con la regla del «primer valor», cambiar esa cabecera en cada petición saltaba el límite de 3 preguntas por IP y podía agotar las 20 diarias.
- **Decisión:** se lee la cabecera de derecha a izquierda, se saltan las IP de confianza y se usa la primera que no lo es. Si esa entrada no es una IP válida, o todas son de confianza, se usa el host (conservador).
- **Consecuencias:** cambian los tests de «primer valor» de T4.3 (T4.9a). En HF Spaces, `TRUSTED_PROXIES=10.0.0.0/8`.

## Enmienda 4 (2026-12-17, aprobada por el usuario): respaldo con `gpt-oss-120b` por OpenRouter prepago
- **Evidencia (medida en local con las claves reales):** el plan gratuito de Groq limita `openai/gpt-oss-120b` a 8.000 tokens por minuto y 100 peticiones por ventana. Una pregunta sencilla gasta unos 7.800 tokens en tres llamadas, así que una segunda pregunta en el mismo minuto, o una pregunta con más llamadas, recibe un 429 que se libera en 10-40 s. Sin respaldo (Enmienda 2), la demo en vivo fallaba con «cupo agotado». Todos los modelos de chat de Groq disponibles tienen el mismo límite o menor, y Groq solo descuenta los tokens generados, no `max_tokens`.
- **Decisión:**
  - **Primario:** Groq gratuito (`openai/gpt-oss-120b`), sin cambios.
  - **Respaldo inmediato ante 429 o 5xx:** el **mismo modelo calibrado**, `openai/gpt-oss-120b`, por la bolsa prepago de OpenRouter ya activa (sin entrenamiento con datos), con la ruta de la calibración de ADR-008: `provider.order=["groq"]`, `allow_fallbacks=false`, `reasoning.effort="low"` y comprobación del origen de la respuesta. Sustituye a `nvidia/nemotron-3.5-super-vl:free`, que no está calibrado y exigiría abrir el entrenamiento con datos en la cuenta.
  - **Sin respaldo configurado** (reproducción local a 0 €): Groq espera a que se libere el minuto (`retry-after` ≤ 60 s, como mucho 4 esperas por llamada) en vez de fallar.
  - **Mensajes:** si la pregunta se degrada tras un 429, la API responde 429 y distingue la cuota diaria agotada de la saturación temporal, aunque el último error sea del respaldo (p. ej. 402 sin saldo o 404). Nunca muestra «cupo agotado» por un 429 transitorio.
- **Coste (normas FinOps del 2026-12-17):** la ejecución local, los tests y la CI siguen a 0 €. En la demo pública se elige la opción más barata que mantenga buena experiencia y latencia estable, siempre con tope duro prepago, dentro de un tope global de 40 €/mes para todo el portfolio y reutilizando primero los servicios ya activos. El respaldo reutiliza la bolsa prepago de OpenRouter ya activa (saldo residual ~3,3 $, sin alta nueva). Con unos 7.800 tokens por pregunta a 0,33 $ / 0,71 $ por millón, cada pregunta que salta al respaldo cuesta menos de 0,005 $; el límite de la demo (15 preguntas al día y 3 por IP) acota el máximo a unos 0,07 $ al día, unos 2 $ al mes en el peor caso. Se recomienda además un límite de crédito propio en la clave de OpenRouter del Space. `make check` y `make smoke` siguen 100 % offline, y la reproducción local funciona a 0 € solo con Groq.
- **Consecuencias:** cambia el valor por defecto de `Settings.openrouter_model`. El Space necesita el secreto `OPENROUTER_API_KEY` para activar el respaldo; sin él, la demo se comporta como en local. El benchmark no cambia: sigue sin *fallback* (§5).
