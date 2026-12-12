# Auditoría de cierre — Fase 4 (bucle A, proveedores, API y MVP desplegado)

- **Auditor:** Gemini 4 Neon (`medium`, sesión limpia)
- **Rama auditada:** `fase-4-agente-mvp` (hasta `5ca5ccf`)
- **Fecha:** 2026-12-12
- **Verificación ejecutada (100 % offline):**
  - `make check`: **554 passed, 1 xfailed** (`sc_005`, `xfail` estricto de Fase 2); `ruff check` y `ruff format --check` en verde.
  - `make smoke`: en verde (pipeline C, capa A y bucle A con `ScriptedProvider` en 3 pasos de traza, verificado).
  - Búsqueda de secretos y salvaguarda ADR-001 (`gsk_`, `sk-or-`, `AIza`, `EVAL_LLM_API_KEY`) en `src/`, `deploy/`, `scripts/`, `web/src/` y `eval/precomputed/`: **0 coincidencias**.

## Veredicto

**APROBADO CON CONDICIONES**

No hay hallazgos bloqueantes `P0`: se preservan los invariantes centrales (ninguna cifra sin herramienta, salidas de herramientas delimitadas como datos, solo recomendación con `requires_human: True`, coste 0 €, sin secretos en código ni en los paquetes de despliegue) y la puerta 5A (`test_spec_contract.py`, `make check`, `make smoke`) está en verde. Sin embargo, existen **3 hallazgos `P1` aplicables directamente (TIPO 1)** —falta de `timeout` en el SDK de OpenAI, dos tests de seguridad tautológicos y una trampa en `CachedProvider` sobre `FallbackProvider`— y **1 hallazgo `P1` a escalar (TIPO 2)** sobre el bypass del límite por IP mediante `X-Forwarded-For`, que conviene resolver antes del merge o dejar explícitamente trazados antes de la Fase 5.

---

## Verificación TDD ticket a ticket (`git log main..HEAD`)

| Ticket | Commits (`rojo` → `verde`) | Cumplimiento TDD | Observaciones |
|---|---|---|---|
| D4 | `504d899` → `ddda5bd` | N/A (ADR y dependencias) | Pre-revisión en 2 rondas por Neon; aceptado. |
| T4.1 | `4912fd9` → `dfd6c41` | Cumplido | Rojo con stubs y tests de contrato antes del `feat`. |
| T4.2 | `30e03e1` → `9acb40d` | Cumplido | Rojo completo (CA-1 a CA-11) antes del `feat`. |
| T4.3 | `d340a1f` → `0bcc639` | Cumplido | Rojo completo (CA-1 a CA-7) antes del `feat`. |
| Smoke | `fff5e73` | N/A (`chore`) | Añade ejecución offline del bucle A a `scripts/smoke.py`. |
| T4.4a | `3dce1e5` → `b94a5d1`; `5847c2a` → `bac27c8`; `8d70b67` | **Parcial** | `8d70b67` (`feat`) introduce cambio en `prompts.py` y su test en el mismo commit sin paso rojo previo. Los otros dos sub-bloques sí cumplieron rojo → verde (en `b94a5d1` se corrigió el guion del test sin relajar aserciones). |
| T4.4 | `ce21c9a`; `df7c95b` → `8ae9695`; `59e6a3d` | **Parcial** | El cambio a `gpt-oss-120b` cumplió rojo → verde. `ce21c9a` añade `scripts/precompute.py` (`PacedProvider`) sin tests unitarios y extrae `response_from_run` en `api/app.py` (cubierto por los tests existentes). |
| T4.5a | `71e4a12` → `3e39279` | Cumplido | Rojo con stubs de `render_segments` antes del `feat`. |
| T4.5 | `1178f70` | Exento (maquetación UI) | Exención explícita en `AGENTS.md` y plan. |
| T4.6a / T4.6 | `667e870` → `80c9e21`; `589fcca` | Cumplido | Rojo completo antes del `feat` (en `80c9e21` solo se corrige `.providers` → `.chain` en el test); `589fcca` sigue carril rápido (`fix` + test de regresión). |
| T4.7 | `e4741a6` → `abf387a` | Cumplido | Test de contrato de `SPEC.md` en rojo antes de actualizar `SPEC.md`. |

---

## Hallazgos

### P1 — Importantes

#### 1. [P1 · escalar (TIPO 2)] Bypass del límite por IP (3/día) mediante `X-Forwarded-For` inyectado por el cliente
- **Ubicación:** `src/campaignpilot/api/limits.py:114-118` (y `docs/adr/ADR-005-bucle-proveedores-y-demo.md:55`)
- **Evidencia:**
  ```python
  forwarded = request.headers.get("x-forwarded-for")
  if _is_trusted(host, trusted_proxies) and forwarded:
      first = forwarded.split(",")[0].strip()
      if first:
          return first
  ```
- **Impacto:** En HF Spaces (`TRUSTED_PROXIES=10.0.0.0/8`), el proxy añade la IP real del cliente al **final** de `X-Forwarded-For`. Si un usuario envía su propia cabecera `X-Forwarded-For: fake-1`, el backend recibe `fake-1, <ip_real>` y toma `fake-1`. Cambiando ese valor en cada petición, un único cliente puede saltarse el tope de 3 preguntas/IP y agotar las 20 diarias de la demo (además de guardar cadenas arbitrarias no-IP en `per_ip`).
- **Motivo de escalado (TIPO 2):** `src/campaignpilot/api/` es ruta protegida y `ADR-005 §6` (junto con `tests/api/test_limits.py:141-149` y `tests/api/test_app.py:383-391`) fija explícitamente «el primer valor de `X-Forwarded-For`». Se recomienda enmendar ADR-005 §6 para seleccionar la IP más a la derecha que no pertenezca a `trusted_proxies` (y rechazar/ignorar entradas que no sean una IP válida).

#### 2. [P1 · aplicable-directo (TIPO 1)] Clientes `OpenAI` sin `timeout`: el presupuesto de 60 s no corta llamadas HTTP colgadas
- **Ubicación:** `src/campaignpilot/llm/providers.py:218-239` y `src/campaignpilot/agent/loop.py:218,351-354`
- **Evidencia:** `make_groq` (`providers.py:222-226`) y `make_openrouter` (`providers.py:234-238`) instancian `OpenAI(base_url=..., api_key=..., max_retries=0)` sin parámetro `timeout`. El timeout por defecto del SDK `openai` es de 600 s (10 minutos). Como `run_agent` solo comprueba `clock() - t0 > config.time_budget_s` antes de cada turno (y no en el primer intento de síntesis, `loop.py:352`), una llamada colgada al proveedor puede bloquear un hilo del servidor de la demo durante 10 minutos, incumpliendo el presupuesto de 60 s por pregunta de ADR-005 §3.
- **Acción recomendada:** Pasar un `timeout` explícito y acotado en `make_groq`/`make_openrouter` (p. ej. `timeout=30.0`, o propagar el tiempo restante en `ChatRequest`) y verificarlo en `tests/llm/test_providers.py`.

#### 3. [P1 · aplicable-directo (TIPO 1)] Dos tests de seguridad/privacidad son tautológicos
- **Ubicación:** `tests/llm/test_cache.py:81-102` y `tests/llm/test_safety.py:8-14`
- **Evidencia:**
  1. En `tests/llm/test_cache.py:83-102`, `test_cached_provider_reuses_response_and_never_persists_api_key` crea `settings = Settings(groq_api_key=SecretStr(secret))` pero nunca pasa `settings` ni `secret` a `ScriptedProvider` ni a `CachedProvider`; después comprueba `assert secret.encode() not in files[0].read_bytes()`. El secreto jamás entra en el código bajo test.
  2. En `tests/llm/test_safety.py:13`, `assert "EVAL_LLM_API_KEY" not in Settings.model_fields` comprueba una clave en mayúsculas contra `Settings.model_fields`, cuyos nombres son siempre `snake_case` minúsculas (`groq_api_key`, etc.). Un campo `eval_llm_api_key` en `Settings` pasaría esta aserción sin fallar (y la comprobación de la línea 14 es sensible a mayúsculas).
- **Acción recomendada:** En `test_cache.py`, envolver un `GroqProvider` construido desde `Settings(groq_api_key=SecretStr(secret))` con un `FakeClient` que conserve la clave; en `test_safety.py`, comprobar `eval_llm_api_key` sin distinguir mayúsculas tanto en `Settings.model_fields` como en `src/`.

#### 4. [P1 · aplicable-directo (TIPO 1)] `CachedProvider` pierde la identidad `(provider, model)` si envuelve `FallbackProvider`
- **Ubicación:** `src/campaignpilot/llm/cache.py:32-42` y `src/campaignpilot/llm/providers.py:265-266`
- **Evidencia:** `FallbackProvider` fija `self.name = "fallback"` y `self.model = ""`. `CachedProvider` toma `self.name = getattr(inner, "name", "cached")` y `self.model = getattr(inner, "model", "")` para calcular `cache_key(self.name, self.model, req)`. Hoy `scripts/precompute.py:76` envuelve `PacedProvider(groq)` (por eso no falla en Fase 4), pero si en Fase 5 o en la API se envuelve `build_provider_chain(...)` con `CachedProvider`, cambiar de modelo en `Settings` devolvería un *cache hit* del modelo anterior, rompiendo ADR-005 §4 y CA-1 de T4.1.
- **Acción recomendada:** Hacer que `CachedProvider` rechace envolver `FallbackProvider` (o exigir `model` no vacío / cachear cada proveedor individual dentro de la cadena) y añadir test de frontera negativa en `tests/llm/test_cache.py`.

---

### P2 — Mejoras y deuda acotada

#### 5. [P2 · aplicable-directo (TIPO 1)] Argumentos JSON válidos pero no-objeto en `tool_call` abortan el bucle con `ProviderError`
- **Ubicación:** `src/campaignpilot/llm/providers.py:159-171`
- **Evidencia:** Si el proveedor devuelve argumentos JSON válidos que no son un objeto (p. ej. `"[]"`, `"null"` o `"42"`), `json.loads(raw_arguments)` no lanza `JSONDecodeError`, pero `ToolCall(..., arguments=arguments)` lanza `pydantic.ValidationError`. El `except Exception` de `providers.py:183` la envuelve en `ProviderError`, degradando toda la ejecución en lugar de devolver un error-dato al modelo (ADR-005 §1).
- **Acción recomendada:** Comprobar `if not isinstance(arguments, dict): arguments = {"__invalid_json__": str(raw_arguments)[:200]}` y cubrirlo en `tests/llm/test_providers.py`.

#### 6. [P2 · aplicable-directo (TIPO 1)] Docstring en inglés en `_trace_arguments` y tabla vacía en `_analysis_weeks`
- **Ubicación:** `src/campaignpilot/agent/loop.py:85-86` y `src/campaignpilot/agent/loop.py:104-111`
- **Evidencia:** `loop.py:86` tiene docstring en inglés (`"""Redact secret-like arguments and malformed JSON from the execution trace."""`), en contra de `AGENTS.md §4`. En `loop.py:106-107`, si `ad_metrics_daily` estuviera vacía, `fetchone()[0]` devuelve `None` y `date.fromisoformat("None")` falla con `ValueError` poco claro.

#### 7. [P2 · aplicable-directo (TIPO 1)] Falta `.dockerignore` (exigido por ADR-005 §3) y target `make check-ui` en `Makefile`
- **Ubicación:** raíz del repo / `deploy/` y `Makefile:1-29`
- **Evidencia:** `ADR-005 §3` y el plan de la Fase 4 exigen un `.dockerignore` que excluya `.env` (con test). Actualmente no existe `.dockerignore`; `scripts/build_space.py` ya protege el paquete de HF Spaces con lista blanca, pero un `docker build -f deploy/Dockerfile .` ejecutado desde la raíz enviaría `.env` y `data/` al contexto de Docker. Además, `Makefile` aún no define `check-ui` (`tsc -b`, `oxlint`, `vite build`), aunque la ausencia de tests de UI ya está reconocida en `FASE_4_ENTREGABLE.md` para la rama corta de UI.

#### 8. [P2 · escalar (TIPO 2)] `AskRequest.question` acepta solo espacios y `Settings.llm_temperature` no está conectada
- **Ubicación:** `src/campaignpilot/api/app.py:47`, `src/campaignpilot/config.py:21,23` y `src/campaignpilot/llm/providers.py:128`
- **Evidencia:**
  1. `AskRequest.question` (`api/app.py:47`) valida `min_length=1, max_length=500`, pero acepta `"   "` (la UI lo filtra en `web/src/App.tsx:200`, pero una llamada directa a la API consumiría cupo en vivo).
  2. `Settings.llm_temperature` (`config.py:23`) figura en `SPEC.md` pero `_chat` (`providers.py:128`) fija `"temperature": 0` sin leerla; y `google_api_key` (`config.py:21`) sigue sin uso (pendiente del paso YAGNI 5C).
  3. Desviación menor de proceso: `8d70b67` mezcló `feat` y test sin paso rojo previo, y `scripts/precompute.py` (`PacedProvider`) carece de tests unitarios.

---

## Preguntas de desafío

1. **Bloqueo de hilos y concurrencia en HF Spaces (`cpu-basic`):** `POST /api/ask` (`api/app.py:140`) es un endpoint síncrono que materializa DuckDB y realiza hasta 8 llamadas HTTP síncronas sin `timeout` al proveedor. ¿Qué ocurre si llegan 5-8 peticiones en vivo simultáneas mientras Groq sufre latencia alta o se cuelga? Además de fijar un `timeout` en el SDK (hallazgo #2), ¿conviene limitar la concurrencia de `/api/ask` en modo `live` o propagar el `time_budget_s` restante a cada llamada?
2. **Duplicación y compatibilidad de `pending_tool_turn` en la síntesis (`agent/loop.py:324-348`):** La llamada de síntesis envía `*pending_tool_turn` (mensajes `assistant` con `tool_calls` y `role="tool"`) **sin** declarar `tools` en `ChatRequest`, y a continuación repite todos los `tool_results` dentro de un mensaje `user`. Como ya advierte el comentario en `loop.py:324`, varios proveedores compatibles con OpenAI (incluidos modelos de pago que evaluaréis en la Fase 5) devuelven HTTP 400 si hay mensajes `role="tool"` sin `tools` en la petición. ¿Por qué no eliminar `*pending_tool_turn` de `synthesis_messages` y dejar únicamente el bloque estructurado de `resultados` + `evidencias`, evitando ese riesgo y ahorrando tokens?
3. **Semana sana (`sc_006`) respondiendo `answered` en vez de `no_anomaly`:** El entregable acepta esta limitación en la demo, pero en el benchmark determinista de la Fase 5 (ADR-003) el pipeline C ya devuelve `no_anomaly` en `sc_006` (verificado en `make smoke`), mientras que el agente A fallaría la métrica de estado en escenarios `healthy`. ¿Vais a corregir el prompt o añadir una regla de verificación para semanas sanas antes de congelar el agente A para el benchmark de la Fase 5, o se asumirá como línea base de A?
