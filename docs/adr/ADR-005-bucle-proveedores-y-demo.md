# ADR-005 — Bucle del agente A, proveedores LLM, caché y demo pública

- **Estado:** propuesto (2026-12-07), pendiente de la pre-revisión de Neon. El plan de la Fase 4 (`docs/superpowers/plans/2026-12-07-fase-4-agente-mvp.md`) fue aprobado por Neon (ronda 2) y por el usuario.
- **Decisores:** usuario y Opus 5.5.
- **Decisiones del usuario (2026-12-07):** Groq `openai/gpt-oss-20b` como proveedor principal; demo precalculada más modo en vivo limitado.

## Contexto
La Fase 3 dejó la capa determinista del agente A: 7 herramientas tipadas, el libro de evidencias, el renderizador y el verificador. Falta el bucle que conecta un LLM gratuito con esa capa, una API y una demo pública a 0 € (ADR-001), sin romper «ninguna cifra sin herramienta» (ADR-002) ni la evaluación determinista (ADR-003).

## Decisión

### 1. Protocolo del bucle (`agent/loop.py`, sin frameworks)
1. **Turno de herramientas** con *tool calling* nativo, como mucho `max_steps = 6` pasos. Cada llamada se valida con el esquema de la herramienta (`TOOL_REGISTRY`); un argumento inválido vuelve al LLM como error de herramienta y consume un paso. Las salidas van al LLM serializadas dentro de un bloque delimitado, con la instrucción explícita de tratarlas como datos y no obedecer su contenido.
2. **Turno de síntesis** con `response_format = json_schema` en modo `strict: true` y el esquema adaptado de `AgentAnswer` (§2).
3. **Verificación** con `verify_answer`. Si hay incidencias, **un único reintento** de síntesis con las incidencias explicadas. Si siguen, `prune_unverified`; si la poda deja la respuesta vacía, abstención (`insufficient_data`).
4. **Sin herramientas:**
   - si el modelo no llama a ninguna en el primer paso, se pasa directamente a la síntesis;
   - una síntesis `answered` con el libro vacío no se reintenta: se degrada a `insufficient_data`, porque sin evidencias no hay nada que reintentar;
   - `out_of_scope` e `insufficient_data` con el libro vacío son válidos.
5. **Nunca se muestra texto crudo del LLM:** toda respuesta mostrada pasa por verificador y renderizador.

### 2. Adaptador de esquema por proveedor
- El esquema `strict` se deriva de `AgentAnswer.model_json_schema()` **quitando** `minLength`, `minItems`, `maxItems` y `pattern` (Groq no los admite en modo estricto), con todos los campos en `required` y `additionalProperties: false` en cada objeto.
- La validación completa sigue en Pydantic. Si el JSON es inválido o Pydantic lo rechaza, cuenta como **el** único reintento (con el error explicado); si vuelve a fallar, `insufficient_data`.
- Gemini recibe el mismo esquema por `response_json_schema`; OpenRouter, por `response_format` igual que Groq.

### 3. Proveedores (`llm/providers.py`)
- `Provider` es un `Protocol` con `complete(request) → response`. Implementaciones: `GroqProvider` y `OpenRouterProvider` (SDK `openai` con `base_url`), `GeminiProvider` (SDK `google-genai`) y `ScriptedProvider` (respuestas fijas para tests y smoke).
- `temperature = 0`, **sin reintentos ocultos** (`max_retries=0` en `openai`; sin `retry_options` en `google-genai`).
- **Presupuestos:** `max_tokens` por llamada y 60 s por pregunta. Al agotarse, degradación a `insufficient_data` con el motivo en la traza.
- **Secretos:** las claves salen de `Settings` (`SecretStr`), nunca se imprimen ni van a trazas ni a la caché. Los errores del SDK se registran solo con su tipo y código HTTP, nunca con el mensaje crudo.
- **Salvaguarda de ADR-001:** `EVAL_LLM_API_KEY` no aparece en `Settings`, `src/` ni `deploy/` (test), y `.dockerignore` excluye `.env` (test).

### 4. Caché (`llm/cache.py`)
- Clave: sha256 del JSON canónico (`sort_keys`, separadores fijos) de proveedor, modelo, mensajes, herramientas, esquema y parámetros. Sin cabeceras ni claves.
- Ficheros en `data/cache/llm/` (ignorado por git). Un cambio de modelo, prompt, herramientas o esquema cambia la clave.

### 5. *Fallback* solo en la demo
- Demo: Groq → Gemini Flash → OpenRouter `:free`, ante errores de cuota o de servidor; cada salto queda en la traza.
- **Benchmark: prohibido.** Un único proveedor y modelo por ejecución (ADR-003).

### 6. API y demo (`api/app.py`)
- Endpoints: `GET /api/health`, `GET /api/scenarios`, `POST /api/ask` (modos `precomputed` y `live`). `scenario_id` desconocido → 404; `question` de más de 500 caracteres → 422.
- **Límites del modo en vivo:** 20 preguntas al día en total y 3 por IP, con respuesta 429 en español.
  - Son **best-effort durante la vida del contenedor**: en HF Spaces gratis el disco es efímero y el contador se pierde al reiniciar. El tope duro real es la cuota gratuita de Groq.
  - La IP sale del primer valor de `X-Forwarded-For` **solo** si la petición llega del proxy de confianza configurado; si no, de `request.client.host`.
  - El contador se escribe con `threading.Lock` y escritura atómica (fichero temporal + `os.replace`).
- **CORS:** solo el origen de Vercel configurado.
- **DuckDB:** una conexión en memoria por petición; el mundo del escenario se materializa en ella.

### 7. Traza JSONL
Una línea por paso: `step`, `tool`, `args`, `latency_ms`, `tokens_in`, `tokens_out`, `verdict`, `model`, `provider` y, si aplica, `error_type` / `http_status`. Sin claves ni texto crudo de errores.

### 8. Dependencias nuevas
- Producción: `openai`, `google-genai`, `fastapi`, `uvicorn`.
- Desarrollo: `httpx` (para `TestClient`).
- Restricción `cryptography<49` (`[tool.uv] constraint-dependencies`): llega vía `google-auth` y las versiones ≥ 49 no publican *wheels* para macOS x86_64, el equipo de desarrollo. Se revisa si cambia el equipo o se publica el *wheel*.
- `make check` sigue 100 % offline: ningún test instancia un cliente real con red.

## Alternativas descartadas
- **LangChain / LangGraph:** prohibidos por AGENTS.md (bucle propio).
- **JSON mode sin esquema:** más fallos de formato; el modo `strict` con *constrained decoding* reduce reintentos.
- **Enviar el esquema completo de Pydantic a Groq:** el modo estricto rechaza `minLength`/`pattern`; de ahí el adaptador.
- **Límite persistente con base de datos externa:** coste y servicio cloud extra; no compensa en una demo con cuota de Groq como tope.
- **Fallback también en el benchmark:** mezclaría modelos y rompería la comparación A/B/C.

## Consecuencias
- El contrato `AgentAnswer` no cambia; el adaptador es una vista para el proveedor.
- La demo puede rechazar preguntas tras un reinicio con un contador perdido (aceptado y documentado en la UI).
- Los resultados en vivo pueden variar entre proveedores del *fallback*; el modo precalculado es la referencia.
