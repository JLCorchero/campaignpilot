# Pre-revisión de ADR-005 (Ronda 1) — Bucle, proveedores, caché y demo pública

- **Documento revisado:** `docs/adr/ADR-005-bucle-proveedores-y-demo.md` (commit `504d899`, rama `fase-4-agente-mvp`)
- **Contrastado contra:** `docs/superpowers/plans/2026-12-07-fase-4-agente-mvp.md`, `ADR-001`, `ADR-002`, `ADR-003`, `src/campaignpilot/contracts.py` (`AgentAnswer`) y `pyproject.toml`
- **Auditor:** Gemini 4 Neon (medium)
- **Fecha:** 2026-12-07
- **Veredicto:** **APROBADO CON CONDICIONES** (resolver el P0 y alinear los P1 antes de abrir `T4.1` y `T4.2`).

---

## Hallazgos

### P0 — Bloqueante

- **P0-1 · Vacío en la regla «Sin herramientas» para `status="no_anomaly"` con libro vacío (`ADR-005 §1.4` vs `contracts.py`).**
  *Evidencia:* En `src/campaignpilot/contracts.py` (líneas 61–63 y 148–152), `AnswerStatus.no_anomaly` pertenece a `_ABSTENTIONS`, por lo que `AgentAnswer(status="no_anomaly", root_causes=[], claims=[], actions=[])` es válido en Pydantic. En `ADR-005 §1.4` solo se degrada a `insufficient_data` una síntesis `answered` con el libro vacío, y se declaran válidos `out_of_scope` e `insufficient_data`, pero **no se contempla `no_anomaly`**. Si el LLM no invoca ninguna herramienta en el paso 1 y devuelve `no_anomaly`, el bucle emitiría un diagnóstico de «semana sana» sin haber consultado DuckDB, violando ADR-002 y distorsionando la evaluación de semanas sanas (ADR-003).
  *Condición:* Establecer en `ADR-005 §1.4` que con el libro vacío **únicamente** `out_of_scope` e `insufficient_data` son válidos; tanto `answered` como `no_anomaly` con libro vacío se degradan directamente a `insufficient_data` sin reintento.

---

### P1 — Importantes

- **P1-1 · Contradicción de interfaz entre `ADR-005 §3` y el plan aprobado (`T4.1`).**
  *Evidencia:* `ADR-005 §3` (línea 28) define el protocolo como `Provider.complete(request) → response`, mientras que el plan aprobado (`docs/superpowers/plans/2026-12-07-fase-4-agente-mvp.md`, `T4.1`, línea 73) define `Provider.chat(req) -> ChatResponse`. Por la regla de precedencia de `AGENTS.md` (ADR > plan), aprobar el ADR así contradice silenciosamente el contrato de `T4.1`/`T4.2`.
  *Acción:* Unificar el nombre del método (`chat` o `complete`) entre ADR-005 y el plan antes de abrir `T4.1`.

- **P1-2 · Modelos concretos de *fallback* sin fijar (`ADR-005 §3/§5` vs `ADR-001 §Decisión.2`).**
  *Evidencia:* `ADR-001 §Decisión.2` exige: *«El modelo concreto de cada proveedor se elige y se consulta con el usuario en la Fase 4»* (en línea con `AGENTS.md §Consulta obligatoria al usuario`). `ADR-005` solo fija `openai/gpt-oss-20b` para Groq y deja genéricos «Gemini Flash» y «OpenRouter `:free`». Además, en OpenRouter `:free` varios modelos no admiten simultáneamente *tool calling* nativo y `response_format: json_schema` (`strict: true`), devolviendo 400.
  *Acción:* Fijar en `ADR-005` (con aprobación del usuario) los identificadores concretos por defecto para Gemini y OpenRouter `:free`, verificando que soportan el contrato de *tool calling* + síntesis estructurada (o documentar si OpenRouter usa `json_object` + validación Pydantic).

- **P1-3 · Adaptador de esquema de `AgentAnswer` omite `const: true` (`ADR-005 §2` vs `contracts.py`).**
  *Evidencia:* Inspeccionando `AgentAnswer.model_json_schema()`, el campo `Action.requires_human: Literal[True]` (`contracts.py:117`) genera `"const": true` (junto con `$defs` y `$ref`). `ADR-005 §2` solo elimina `minLength`, `minItems`, `maxItems` y `pattern`, y afirma que Gemini recibe exactamente el mismo esquema por `response_json_schema` y OpenRouter por `response_format`. Sin embargo, `const` no es aceptado de forma uniforme por todos los motores de salida estructurada (en particular el subconjunto de Gemini y proveedores `:free` en OpenRouter), riesgo que los dobles offline de `T4.1` no detectarán.
  *Acción:* Definir en `ADR-005 §2` cómo trata el adaptador la palabra clave `const` (p. ej. convertir `const: x` en `enum: [x]` o delegar `Literal[True]` a Pydantic dejando `type: "boolean"`) y confirmar si `$defs`/`$ref` se conservan o se resuelven (*inline*).

- **P1-4 · Ambigüedades operativas del bucle y presupuestos (`ADR-005 §1` y `§3`).**
  *Evidencia:*
  1. `ADR-005 §3` exige `max_tokens` por llamada, pero no fija ningún valor por defecto (a diferencia de `max_steps = 6` y `60 s`). Con `openai/gpt-oss-20b` (modelo de razonamiento), un presupuesto insuficiente puede truncar el JSON en modo estricto.
  2. `ADR-005 §1.1` no especifica si `max_steps = 6` cuenta turnos de llamada al LLM o invocaciones individuales cuando el modelo emite múltiples `tool_calls` en un mismo turno.
  3. `ADR-005 §1.1` omite el manejo de `ToolError` (recogido en `T4.2 CA-2`) y el escape del delimitador si aparece en un nombre de campaña (`T4.2 CA-9`).
  *Acción:* Fijar el valor por defecto de `max_tokens`, precisar la unidad de `max_steps` ante llamadas paralelas y reflejar `ToolError` y el escape del delimitador en `ADR-005 §1`.

---

### P2 — Mejoras recomendadas

- **P2-1 · Acotar `cryptography<49` solo a macOS x86_64 y explicitar `HttpRetryOptions(attempts=1)` (`pyproject.toml` y `ADR-005 §3/§8`).**
  *Evidencia:* En `pyproject.toml:47`, `constraint-dependencies = ["cryptography<49"]` congela una dependencia criptográfica en **todas** las plataformas (incluido el contenedor Linux de HF Spaces), pese a que la causa es exclusiva de la falta de *wheels* en macOS Intel (`x86_64`). Puede limitarse con un marcador PEP 508: `"cryptography<49; sys_platform == 'darwin' and platform_machine == 'x86_64'"`. Asimismo, aunque se ha comprobado en `google-genai 3.7.0` que `retry_options=None` aplica `stop_after_attempt(1)` en el cliente síncrono, pasar `HttpRetryOptions(attempts=1)` explícitamente blinda contra cambios de defecto o del camino asíncrono (`implicit_retry=True`).

- **P2-2 · Errata conceptual en `ADR-005 §Consecuencias` sobre la pérdida del contador.**
  *Evidencia:* La línea 69 dice: *«La demo puede rechazar preguntas tras un reinicio con un contador perdido»*. Al perder el contador por reinicio del contenedor efímero, el contador vuelve a 0 y la demo puede **aceptar** peticiones por encima del límite local (no rechazarlas) hasta que salte la cuota gratuita de Groq. Conviene corregir la redacción para evitar confusiones en la UI y la documentación.

---

## Preguntas de desafío

1. **`openai/gpt-oss-20b` y tokens de razonamiento:** dado que `gpt-oss-20b` emite razonamiento interno además de la salida, ¿qué valor por defecto de `max_tokens` (y, si aplica, `reasoning_effort`) fijamos en ADR-005 para que el razonamiento no trunque el JSON de síntesis?
2. **Modelos concretos de *fallback*:** ¿qué identificadores exactos aprobamos para Gemini Flash y OpenRouter `:free`, y confirmamos que el modelo `:free` elegido admite *tool calling* + `json_schema` `strict: true` (o aceptamos degradar a `json_object` + Pydantic solo en OpenRouter)?
3. **Semántica de `max_steps = 6` y libro vacío:** ¿confirmamos que `max_steps` cuenta turnos de invocación al LLM (no herramientas individuales en paralelo) y que con el libro vacío tanto `answered` como `no_anomaly` se degradan a `insufficient_data` sin reintento?
