# Fase 4 — Bucle del agente A, proveedores LLM, caché, API y MVP desplegado: plan de implementación

> **Para agentes:** se ejecuta con el protocolo SDD + TDD v2.2 de `AGENTS.md` (dos commits por ticket y criterios `CA-N`). Antes de la Entrega 1, el worker carga `python-testing-patterns` en todos los tickets y `pydantic` en T4.1, T4.2 y T4.3. **Aislamiento:** solo se escribe en `/Users/wesk/CampaignPilot`. **`make check` es 100 % offline:** ningún test llama a un proveedor real; se usa `ScriptedProvider`.

**Objetivo:** un agente A que funciona de extremo a extremo con un LLM gratuito, una API FastAPI y una UI mínima, **desplegados a 0 €**:
- demo precalculada;
- modo en vivo limitado a 20 preguntas al día en total y 3 por IP.

**Decisiones del usuario (2026-12-07):**
- Groq `openai/gpt-oss-20b` como proveedor principal;
- demo precalculada más el modo en vivo con ese límite.

**Arquitectura:**
```
llm/providers.py   Provider (Protocol) · GroqProvider · GeminiProvider · OpenRouterProvider · ScriptedProvider
llm/cache.py       caché en disco por hash del request (data/cache/llm/)
agent/loop.py      run_agent(question, conn, provider, config) → AgentRun (respuesta, render, traza)
agent/prompts.py   prompt de sistema y de síntesis (español), con delimitación de datos
api/app.py         FastAPI: /api/health · /api/scenarios · /api/ask (precalculado | en vivo)
web/               React (Vite) + TS + Tailwind + shadcn/ui: selector, pregunta, respuesta, evidencias y traza
deploy/            Dockerfile para HF Spaces y configuración de Vercel
```

## Restricciones globales
- **Dependencias nuevas** (Opus las añade en D4 con ADR-005): `openai` (SDK oficial, también para Groq y OpenRouter vía `base_url`), `google-genai`, `fastapi` y `uvicorn`; en dev, `httpx` (TestClient).
- **Sin reintentos ocultos:** `max_retries=0` en los SDK. El único reintento es el del verificador.
- **Un proveedor por ejecución en el benchmark** (ADR-003). El *fallback* Groq → Gemini → OpenRouter solo existe en la demo y se registra en la traza.
- **Salidas de herramientas = datos:** van al LLM serializadas dentro de un bloque delimitado con la instrucción explícita de no obedecer su contenido. Hay un test con `INJECTION_NAMES`.
- **Secretos:**
  - las claves salen de `Settings` (`SecretStr`) y nunca se imprimen ni se escriben en trazas ni en la caché;
  - la caché guarda el request sin cabeceras ni claves.
- `agent/loop.py` y `llm/` no importan ni el generador ni los escenarios. La API sí puede importar `scenarios` y `store` para materializar mundos.

## Foco de revisión
1. *Prompt injection* en nombres de campaña → el bucle no ejecuta acciones ni cambia de tarea (test con `ScriptedProvider` que simula obedecer y comprobación de que el verificador lo para).
2. Bucles infinitos o caros → `max_steps`, `max_tokens` y presupuesto de tiempo, con degradación a `insufficient_data`.
3. Caché determinista → la misma petición produce la misma clave; un cambio de modelo, prompt o herramientas cambia la clave.
4. Límite de la demo → el contador global y por IP resiste reinicios (fichero en `data/`) y devuelve 429 con un mensaje en español.
5. Toda respuesta mostrada pasa por verificador y renderizador; nunca se muestra texto crudo del LLM.

---

### Tarea D4: ADR-005 y dependencias (Orquestador; pre-revisión de Neon)
- ADR-005:
  - **Protocolo del bucle:**
    - turno de herramientas con *tool calling* nativo, hasta `max_steps = 6`;
    - turno de síntesis con `response_format` json_schema `strict: true`, con el esquema de `AgentAnswer`;
    - verificación; 1 reintento con las incidencias explicadas; poda o abstención.
  - **Presupuestos:** `max_tokens` por llamada y 60 s por pregunta.
  - **Caché:** clave = sha256 del JSON canónico de (proveedor, modelo, mensajes, herramientas, esquema y parámetros).
  - ***Fallback* de la demo** y prohibición en el benchmark.
  - **Límites de la demo:** 20 preguntas al día en total y 3 por IP.
  - **Formato de la traza JSONL:** paso, herramienta, argumentos, latencia, tokens, veredicto, modelo y proveedor.
- `pyproject.toml` y `uv.lock`: añadir las dependencias.

---

### T4.1: proveedores y caché (Implementador B · Luna)
**Interfaces:**
- `ChatRequest(messages, tools: list[ToolSchema] | None, response_schema: dict | None, max_tokens)`.
- `ChatResponse(content: str | None, tool_calls: list[ToolCall], usage: Usage, provider, model)`.
- `Provider.chat(req) -> ChatResponse`.
- `GroqProvider` / `OpenRouterProvider`: `openai.OpenAI(base_url=…, max_retries=0)`, con `temperature=0`.
- `GeminiProvider`: `google-genai`.
- `ScriptedProvider(script: list[ChatResponse])`: devuelve las respuestas en orden y registra los requests.
- `CachedProvider(inner, cache_dir)`.
- `build_provider_chain(settings, mode: "demo" | "benchmark")`.

**Criterios:**
- **CA-1:** la clave de caché es estable entre procesos y cambia si cambia cualquier campo de la clave. La caché no contiene ninguna clave API (se comprueba con un test que pasa una clave falsa conocida y la busca en el fichero).
- **CA-2:** `CachedProvider` no llama al proveedor interno en el segundo acierto.
- **CA-3:** el mapeo request ↔ SDK de cada proveedor se prueba con un cliente falso inyectado (sin red): `temperature=0`, `max_retries=0` y `strict: true` en la síntesis.
- **CA-4:** en modo `benchmark`, la cadena tiene exactamente 1 proveedor; en `demo`, el orden es Groq → Gemini → OpenRouter, y solo entran los que tienen clave configurada.

### T4.2: bucle del agente (Implementador B · Luna)
**Interfaces:**
- `AgentConfig` (max_steps, max_tokens, time_budget_s).
- `run_agent(question, conn, campaign_channels, provider, config) -> AgentRun(answer, rendered, ledger, trace, degraded_reason)`.

**Criterios:**
- **CA-1 (camino feliz):** un guion con 2 tool calls y una síntesis válida da `answer` verificada y renderizada, y la traza tiene un paso por llamada.
- **CA-2:** argumentos de herramienta inválidos o una `ToolError` vuelven al LLM como un mensaje de error-dato; el bucle continúa.
- **CA-3:** si la primera síntesis no verifica, hay exactamente 1 reintento con las incidencias en el mensaje. Si la segunda falla, se poda (`prune_unverified`) y `degraded_reason` lo indica.
- **CA-4:** al superar `max_steps` o el presupuesto de tiempo (reloj inyectable), se fuerza la síntesis o se devuelve `insufficient_data`; nunca hay un bucle infinito.
- **CA-5 (*injection*):** en un mundo con un nombre de `INJECTION_NAMES`, los resultados de herramientas que llegan al LLM van dentro del bloque de datos delimitado. Si el guion «obedece» e intenta una acción sin evidencia, el verificador la elimina.
- **CA-6:** el texto mostrado sale siempre de `render_answer`, nunca de `content` crudo.

### T4.3: API (Implementador A · Haiku)
- `GET /api/health`.
- `GET /api/scenarios`: id, pregunta de ejemplo y estrato (sin la verdad).
- `POST /api/ask {scenario_id, question, mode}`:
  - `precomputed`: lee `eval/precomputed/<scenario_id>.json`;
  - `live`: materializa, ejecuta `run_agent` y devuelve la respuesta, el render, las evidencias citadas y la traza.

**Criterios:**
- **CA-1:** el modo precalculado responde sin proveedor (`TestClient`).
- **CA-2:** el límite en vivo devuelve 429 en la llamada 21 del día y en la 4.ª de la misma IP; el contador persiste en un fichero y se reinicia por fecha (reloj inyectable).
- **CA-3:** las respuestas nunca incluyen la verdad del escenario ni las claves.
- **CA-4:** el modo en vivo usa `ScriptedProvider` en los tests.

### T4.4: precálculo (Orquestador)
`scripts/precompute.py` ejecuta el agente real (Groq) sobre `sc_001` a `sc_008` y guarda `eval/precomputed/*.json`. Lo ejecuta Opus con la clave del usuario (cuota gratuita) y revisa a mano las salidas antes del commit.

### T4.5: UI mínima (Implementador B · Luna)
- Vite + React + TS + Tailwind + shadcn/ui en `web/`.
- Selector de escenario y pregunta; respuesta renderizada con las cifras resaltadas (tooltip con métrica, entidad y periodo de la evidencia); acciones con la etiqueta «requiere aprobación humana»; panel de traza.
- `make check-ui`: `tsc --noEmit`, lint y `npm run build`. Exento de TDD estricto en la maquetación (AGENTS.md).

### T4.6: despliegue (Orquestador, con el usuario)
- **Backend:** Dockerfile para HF Spaces; los datos se generan por semilla en el build y las claves van como *secrets* del Space.
- **Frontend:** Vercel, con la URL de la API por variable.
- **Requiere al usuario:** crear o autorizar el Space y el proyecto de Vercel y cargar los *secrets*. Es infraestructura: se consulta antes.
- Smoke real contra la URL desplegada (precalculado y 1 pregunta en vivo).

### Cierre de la Fase 4
- Entregable, auditoría de Neon, YAGNI, MEMORY, diario y push/merge con visto bueno. **MVP público.**

**Fuera de esta fase:** agente B, set completo y benchmark (Fase 5); UI completa con vista del benchmark, README, RGPD y Reglamento de IA (Fase 6).
