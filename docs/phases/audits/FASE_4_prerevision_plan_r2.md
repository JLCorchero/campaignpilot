# Pre-revisión del plan — Fase 4 (Ronda 2 · Scope Lock)

- **Plan revisado:** `docs/superpowers/plans/2026-12-07-fase-4-agente-mvp.md`
- **Referencia Ronda 1:** `docs/phases/audits/FASE_4_prerevision_plan.md`
- **Auditor:** Gemini 4 Neon (medium)
- **Fecha:** 2026-12-07
- **Veredicto:** **APROBADO**

---

## Estado de hallazgos de la Ronda 1

| ID | Severidad | Resumen | Estado | Evidencia en el plan |
|---|---|---|---|---|
| P0-1 | P0 | Adaptador `strict: true`, JSON inválido y `tool_calls=[]` con libro vacío | **Resuelto** | `D4` define el adaptador sin `minLength`/`minItems`/`maxItems`/`pattern`, la validación en Pydantic, el reintento ante JSON/Pydantic inválido y la degradación directa de `answered` con libro vacío; cubierto en `T4.1 CA-6` y `T4.2 CA-7`/`CA-8`. |
| P0-2 | P0 | Salvaguarda ADR-001, `scenario_id` cerrado y límite en `question` | **Resuelto** | `Restricciones` añade los tests de `EVAL_LLM_API_KEY` y `.dockerignore`; `T4.3 CA-5` fija 404 para `scenario_id` fuera de lista cerrada y 422 si `question` > 500 caracteres. |
| P1-1 | P1 | HF Spaces: disco efímero, proxy IP, lock, CORS, DuckDB y *cold start* | **Resuelto** | `D4` acota los límites como *best-effort* por vida del contenedor, añade `threading.Lock` + escritura atómica, `X-Forwarded-For` solo con proxy de confianza (`T4.3 CA-6`), CORS restringido (`T4.3 CA-7`) y DuckDB en memoria por petición; `T4.5` incluye aviso y reintento por *cold start*. |
| P1-2 | P1 | Tests de *fallback* 429/5xx, escape del delimitador, errores sin secretos y `make smoke` | **Resuelto** | `Restricciones` limita el registro de errores SDK a tipo y código HTTP; `T4.1 CA-5` prueba *fallback* en `demo` y fallo en `benchmark`; `T4.2 CA-9` escapa el delimitador; `Smoke offline` añade `run_agent` con `ScriptedProvider`. |
| P2-1 | P2 | Partición en hitos y exclusión explícita de `/api/eval/summary` | **Resuelto** | Hitos internos `4A`/`4B` y sección *Fuera de esta fase* explícitos al cierre del plan. |

---

## Hallazgos nuevos (P0 / P1)

Ninguno. El plan queda listo para presentar al usuario y abrir `D4` (ADR-005).
