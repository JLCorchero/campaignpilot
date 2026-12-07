# Pre-revisión de ADR-005 (Ronda 2 — Scope Lock) — Bucle, proveedores, caché y demo pública

- **Documento revisado:** `docs/adr/ADR-005-bucle-proveedores-y-demo.md`
- **Contrastado contra:** `docs/phases/audits/FASE_4_prerevision_ADR005.md` (ronda 1), `docs/superpowers/plans/2026-12-07-fase-4-agente-mvp.md` y `pyproject.toml`
- **Auditor:** Gemini 4 Neon (medium)
- **Fecha:** 2026-12-07
- **Veredicto:** **APROBADO** (todos los hallazgos P0, P1 y P2 de la ronda 1 están resueltos y sin regresiones; listo para abrir `T4.1` y `T4.2`).

---

## Estado de los hallazgos de la Ronda 1

| ID | Severidad | Hallazgo | Estado | Verificación |
|---|---|---|---|---|
| **P0-1** | P0 | Vacío en la regla «Sin herramientas» para `status="no_anomaly"` con libro vacío | **RESUELTO** | `ADR-005 §1.4` (líneas 22–23) establece que con el libro vacío solo `out_of_scope` e `insufficient_data` son válidos y que tanto `answered` como `no_anomaly` se degradan a `insufficient_data` sin reintento. Alineado en el plan (`T4.2 CA-8`, línea 101). |
| **P1-1** | P1 | Contradicción de interfaz `Provider.complete` vs `Provider.chat` | **RESUELTO** | Unificado en `Provider.chat(req: ChatRequest) -> ChatResponse` tanto en `ADR-005 §3` (línea 36) como en el plan (`T4.1`, línea 74). |
| **P1-2** | P1 | Modelos concretos de *fallback* sin fijar | **RESUELTO** | Decisión del usuario recogida en cabecera, `§2`, `§3`, `§5` y `Alternativas descartadas`: Groq `openai/gpt-oss-20b` (principal) → OpenRouter `nvidia/nemotron-3.5-super-vl:free` (respaldo de la demo), con soporte de `tools` y `structured_outputs` verificado en catálogo. Gemini y `google-genai` quedan fuera (en ADR, plan y `pyproject.toml`), y `Settings.google_api_key` se documenta como sin uso en `§Consecuencias`. |
| **P1-3** | P1 | Adaptador de esquema omitía `const: true` y el tratamiento de `$ref`/`$defs` | **RESUELTO** | `ADR-005 §2` (líneas 28–31) especifica: eliminar `minLength`, `minItems`, `maxItems` y `pattern`; convertir `const: x` en `enum: [x]`; resolver `$ref`/`$defs` *inline*; mantener todos los campos en `required` y `additionalProperties: false`. Alineado en `T4.1 CA-6` (línea 86). |
| **P1-4** | P1 | Ambigüedades operativas (`max_tokens`, unidad de `max_steps`, `ToolError` y escape del delimitador) | **RESUELTO** | `ADR-005 §3` (líneas 37 y 39) fija `max_tokens = 4096`, `reasoning_effort="low"` (solo Groq) y `60 s`. `ADR-005 §1.1` (líneas 14–17) aclara que `max_steps = 6` cuenta turnos de LLM con tope global `max_tool_calls = 12`, recoge el manejo de `ToolError` como error-dato y añade el escape del delimitador. Alineado en `T4.2 CA-2`, `CA-4` y `CA-9`. |
| **P2-1** | P2 | Acotar `cryptography<49` a macOS x86_64 y explicitar `HttpRetryOptions(attempts=1)` | **RESUELTO** | Obsoleto y limpiado tras retirar `google-genai`: en `pyproject.toml` no queda `google-genai` ni restricción de `cryptography`, y el SDK `openai` mantiene explícito `max_retries=0` (`ADR-005 §3`, línea 38; plan `T4.1`, línea 75). |
| **P2-2** | P2 | Errata en `§Consecuencias` sobre la pérdida del contador tras reinicio | **RESUELTO** | `ADR-005 §Consecuencias` (línea 78) corregido: tras un reinicio el contador vuelve a 0 y la demo puede **aceptar** preguntas por encima del límite local hasta que salte la cuota de Groq. |

> **Nota menor no bloqueante (sin regresión):** en el plan, las viñetas descriptivas de `Tarea D4` (líneas 52 y 55) conservan el texto previo a la ronda 1, pero `ADR-005` prevalece y los criterios ejecutables (`T4.1 CA-6` y `T4.2 CA-8`) ya están actualizados.

---

## Preguntas

1. **Comprobación real del respaldo de OpenRouter antes del despliegue:** el catálogo de OpenRouter declara `tools` y `structured_outputs` para `nvidia/nemotron-3.5-super-vl:free`, pero algunos proveedores `:free` difieren en el soporte real de `strict: true` + `enum: [true]`. ¿Haremos al menos 1 llamada manual de humo contra OpenRouter (en `T4.4` o `T4.6`) para confirmar en vivo que acepta el esquema *inlined*?
2. **`max_tool_calls` en `AgentConfig` (`T4.2`):** `ADR-005 §1.1` y `T4.2 CA-4` fijan `max_tool_calls = 12`, mientras que la firma resumida de `AgentConfig` en el plan (línea 90) solo enumera `(max_steps, max_tokens, time_budget_s)`. ¿Confirmamos que `max_tool_calls: int = 12` entra como campo de `AgentConfig` en el prompt de `T4.2`?
