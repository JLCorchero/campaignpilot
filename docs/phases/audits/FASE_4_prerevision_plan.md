# Pre-revisión del plan — Fase 4 (Agente A, proveedores y MVP desplegado)

- **Plan revisado:** `docs/superpowers/plans/2026-12-07-fase-4-agente-mvp.md` (rama `fase-4-agente-mvp`)
- **Auditor:** Gemini 4 Neon (medium)
- **Fecha:** 2026-12-07
- **Veredicto:** **APROBADO CON CONDICIONES** (resolver los 2 P0 en ADR-005 y el plan antes de abrir tickets).

---

## Hallazgos

### P0 — Bloqueantes

- **P0-1 · Viabilidad de `strict: true` y transición sin herramientas (`D4`, `T4.1`, `T4.2`).**
  `AgentAnswer` (`contracts.py`) genera `minLength`, `minItems`, `maxItems` y `pattern`, palabras clave que el modo `json_schema` `strict: true` de OpenAI/Groq rechaza con error 400 (y que Gemini u OpenRouter `:free` no soportan igual). Los mocks de `T4.1` no detectarían este fallo hasta `T4.4`. Además, `T4.2` no especifica qué ocurre ante error de parseo/validación Pydantic ni cuando el modelo devuelve `tool_calls=[]`: es válido para `out_of_scope`, pero si intenta `answered` con el libro vacío, reintentar síntesis sin herramientas nunca podrá aportar evidencia.
  *Condición:* definir en ADR-005 un adaptador de esquema por proveedor (manteniendo validación Pydantic estricta en Python), el manejo de JSON inválido y la regla explícita para `tool_calls=[]` con libro vacío.

- **P0-2 · Salvaguarda de ADR-001 y seguridad de entrada en la API (`Restricciones`, `T4.3`, `T4.6`).**
  ADR-001 (§Decisión.3) exige en la Fase 4 un test que falle si `Settings` o `deploy/` mencionan `EVAL_LLM_API_KEY`, y excluir `.env` de la imagen Docker; falta en los CA. En `T4.3`, leer `eval/precomputed/<scenario_id>.json` sin validar `scenario_id` contra una lista cerrada abre *path traversal*, y `question` carece de límite de longitud (riesgo de agotar cuota por *prompt stuffing*).
  *Condición:* añadir el test de ADR-001, validar `scenario_id` contra escenarios conocidos y acotar `question`.

### P1 — Importantes

- **P1-1 · Despliegue a 0 € en HF Spaces: disco efímero, proxy IP y arranque en frío (`Foco #4`, `T4.3`, `T4.6`).**
  El tier gratuito de HF Spaces borra el disco al dormir (48 h) o reconstruir el contenedor: el contador en `data/` y la caché **no** resisten reinicios del Space, solo del proceso. Tras el proxy de HF, usar `request.client.host` colapsa todos los usuarios en una IP (y confiar sin filtro en `X-Forwarded-For` permite *spoofing*). Faltan bloqueo de concurrencia al escribir el contador, configuración CORS (Vercel ↔ HF Spaces), aislamiento de conexiones DuckDB por petición y gestión en UI del *cold start* (30–60 s).

- **P1-2 · Huecos en tests offline y sanitización (`T4.1`, `T4.2`).**
  `T4.1 CA-4` comprueba el orden de la cadena, pero no prueba el *fallback* ante 429/5xx en `demo` ni que `benchmark` falle sin *fallback*. En `T4.2`, el bloque delimitado contra *injection* (nombres de campaña en `aggregate`) debe neutralizar cierres del delimitador, y las trazas de error deben evitar volcar secretos de excepciones del SDK. Falta declarar la actualización offline de `make smoke`.

### P2 — Alcance y mejoras

- **P2-1 · Alcance muy cargado para una sola fase (`T4.1`–`T4.6`).**
  Se agrupan 4 proveedores, bucle, API, precálculo real, UI React+shadcn/ui desde cero y doble despliegue. Conviene partir la ejecución en dos hitos internos (4A: bucle + proveedores + API + precálculo; 4B: UI mínima + despliegue) y confirmar explícitamente que `/api/eval/summary` (`SPEC.md`) queda para Fase 5/6.

---

## Preguntas de desafío

1. Si Groq `openai/gpt-oss-20b` rechaza `strict: true` con las restricciones actuales de `AgentAnswer`, ¿enviamos un esquema simplificado compatible y delegamos `min_length`/`pattern`/`max_length` a Pydantic + 1 reintento?
2. En HF Spaces a 0 € sin volumen persistente, ¿aceptamos que el límite 20/día y 3/IP sea *best-effort* por vida del contenedor (con la cuota de Groq como tope duro), ajustando `Foco #4`?
3. Si el modelo no invoca ninguna herramienta en el paso 1, ¿permitimos pasar directo a síntesis (para `out_of_scope` o preguntas inválidas) pero degradamos sin reintento si intenta `answered` con el libro vacío?
