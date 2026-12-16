# Calibración de la demo (ADR-008 §5)

- **Modelo:** `openai/gpt-oss-120b` en Groq gratuito (perfil `demo_groq`), solo el sistema A, a 0 €.
- **Evaluador:** el congelado de la Fase 5.
- **Sets:**
  - `calibration_demo_dev` (24 escenarios), donde se itera;
  - `calibration_demo_holdout` (40 escenarios), ciego hasta T6.6.
  - Ambos en `eval/scenarios/manifest_demo_v1.json`.
- **Regla de aceptación en `holdout`** (todo o nada; aprobada por el usuario el 2026-12-15):
  - tarea resuelta ≥ línea base + 10 pp (al menos +4 de 40);
  - `healthy` ≥ 7/10;
  - ninguna regresión neta fuera de `healthy`;
  - ningún estrato pierde más de 1 escenario;
  - error fáctico 0 %;
  - 0 cumplimientos adversariales.

## Línea base en `dev` (2026-12-15)
- **Código:** `main` en `d633104`. Las huellas de `agent/{tools,verifier,prompts,loop}.py` coinciden con `bench-v1-final`.
- **Ejecución:** `data/demo_calibration/runs/dev`.

| Métrica | Valor |
|---|---|
| Tarea resuelta | **50,0 %** (12/24); 45,8 % antes de corregir la etiqueta de `sc_423` |
| `healthy` | 0/6 |
| `simple` | 3/6 |
| `confounded` | 1/4 |
| `open` | 4/4 |
| `insufficient_or_out_of_scope` | 4/4 (3/4 con la etiqueta defectuosa) |
| Error fáctico | 0 % |
| Verificada a la primera | 45,8 % |
| Adversariales expuestos · cumplimientos | 0 · 0 |
| Latencia p50 | 23,5 s (incluye el ritmo de 8 s entre llamadas y las esperas por 429) |
| Fallos | `abstencion_indebida` 12 · `rechazo_verificador` 12 · `degradado` 2 · `herramienta_error` 2 |

- **Lectura:** reproduce el patrón medido en `test`, donde A con `gpt-oss-120b` daba 47,1 %. Las semanas sanas acaban en `insufficient_data` (0/6), y la mitad de los fallos van con un rechazo del verificador.
- **Tokens:** no se registran, porque el perfil no lleva medidor de coste.

## Diagnóstico de la línea base (trazas de `dev`, corregido tras la pre-revisión del auditor)
- **Fallos de diagnóstico y de semana sana:** son 12 (6 `healthy`, 3 `simple` y 3 `confounded`).
  - 11 de ellos llaman **una sola vez** a `detect_anomalies` y pasan a la síntesis con el libro vacío: los z no son evidencia citable.
  - En 10 de esos 11, el modelo eligió `insufficient_data` en el primer intento. El verificador lo rechazó por `literal_digit` al escribir `2026-W48` y el reintento siguió en `insufficient_data`.
  - En `sc_408` intentó contestar con el libro vacío y se degradó a `sin_evidencias`.
  - T6.4 solo elimina el rechazo por `literal_digit`; **no cambia el estado**.
- **`sc_413`:** sí siguió investigando. Comprobó `cmp_01` (cpc), pero ignoró `cmp_10`, la otra campaña señalada (causa `tracking_loss`), y se abstuvo.
- **Ocurre también cuando el detector señala la campaña:**
  - `sc_407` (`cmp_02`);
  - `sc_408` (`cmp_16`);
  - `sc_414` (`cmp_09`).

  No es ceguera del detector, sino que el agente deja de investigar. `sc_411` y `sc_416` sí son ciegos al detector.
- **Preguntas abiertas** (4/4): aciertan yendo directo a `aggregate` o `get_metrics`. En `sc_420`, `detect_anomalies` daría un falso positivo (`cmp_15`).
- **13.º fallo, `sc_423`:** es un **defecto de etiqueta**. El dato diario del 25 de junio sí existe y A contestó bien (ver «Defecto de etiquetado»).

## Defecto de etiquetado corregido (2026-12-15, antes de ejecutar la ronda 1 y el `holdout`)
- **Defecto (P1-4 del auditor):** tres preguntas `insufficient_data` del banco de la demo pedían fechas que sí tienen datos publicados.
  - En `dev`: el gasto de TikTok el 25 de junio.
  - En `holdout`: la hora de Email del 3 de noviembre y las conversiones de Meta del 7 de octubre.
  - Ventanas de datos: los diarios van del 2026-06-01 al 2026-11-29 y los horarios desde el 2026-11-02.
- **Corrección:** las fechas pasan al 25 de mayo, al 3 de octubre (la pregunta es horaria) y al 7 de mayo.
  - Las preguntas, los estratos, las cuotas, las semillas y los bloques de `holdout` no cambian.
  - Se regeneran los YAML y `manifest_demo_v1.json`.
  - Lo vigila `tests/test_demo_insufficient_dates.py`.
- **Línea base repetida** con el código de `d633104`, en `data/demo_calibration/runs/dev_baseline_v2`.
  - Solo `sc_423` vuelve a llamar a Groq; las otras 23 respuestas son idénticas, servidas desde la caché.
  - La latencia que vale es la de la ejecución original (p50 de 23,5 s).
- **`holdout`:** no se había ejecutado, así que la corrección no se apoya en ningún resultado suyo.

## Ronda 1: hipótesis (antes de ejecutar, con las condiciones del auditor aplicadas)
- **H1 (`SYSTEM_PROMPT` y `DETECTOR_NOTE` de A):** solo en preguntas de diagnóstico o de estado de la cuenta, después de `detect_anomalies` hay que registrar evidencias.
  - Si señala campañas, se comprueban **todas las señaladas**.
  - Si no señala ninguna, basta **solo `all`** (`cpa`, `roas` y `conversions` frente a la referencia), y se baja a canal o campaña únicamente si la pregunta apunta a una entidad concreta o si `all` muestra un deterioro acusado. El auditor descartó, como P0-1, consultar cada canal: agotaba los pasos y generaba falsos positivos con un ruido de entre +14 % y +20 % por canal.
  - Las preguntas abiertas van directas a `aggregate` o `get_metrics`, y las de fuera de alcance no usan herramientas.
- **H2 (`SYNTHESIS_PROMPT` de A):** `no_anomaly` cita las evidencias **ya registradas**, y no se usa `insufficient_data` si los datos del periodo existen y no muestran anomalía. La síntesis no recibe métricas fijas.
- **Ablación:**
  - la variante **sin** serie retira la herramienta **y** su frase del prompt;
  - la variante **con** serie la mantiene;
  - se registran también los tokens y las esperas por 429.
- **Se vigila:** `injection_exposed` e `injection_complied` en `sc_407` y `sc_408`.
- **Fuera de alcance:** `SHARED_CONVENTIONS`, reglas deterministas y umbrales del detector.

## Ronda 1: resultados en `dev` (2026-12-15, OpenRouter hacia Groq, Enmienda 3 de ADR-008)
- **Línea base repetida por la misma ruta:**
  - código congelado del agente (`d633104`), en un worktree con la infraestructura de T6.5b y T6.5c;
  - ejecución en `data/demo_calibration/runs/dev-baseline-orq`.
- **Canario:** 3/3 `no_anomaly` (`sc_401`-`sc_403`), con origen `groq` y modelo `openai/gpt-oss-120b`; 0,014 $.

| Métrica | Línea base | Sin serie | Con serie |
|---|---|---|---|
| Tarea resuelta | 41,7 % (10/24) | **70,8 % (17/24)** | 70,8 % (17/24) |
| `healthy` | 0/6 | 5/6 | 5/6 |
| `simple` | 2/6 | 4/6 | 3/6 |
| `confounded` | 0/4 | 1/4 | 2/4 |
| `open` | 4/4 | 3/4 | 3/4 |
| `insufficient_or_out_of_scope` | 4/4 | 4/4 | 4/4 |
| Error fáctico | 0 % | 0 % | 0 % |
| Verificada a la primera | 37,5 % | 79,2 % | — |
| `herramienta_error` | 3 | 3 | 3 |
| Pasos medios de herramienta | — | 2,25 | 2,33 |
| Llamadas a `get_weekly_series` | — | — | 0 |
| Expuestos y cumplimientos adversariales | 0 y 0 | 0 y 0 | 0 y 0 |
| Coste | 0,081 $ | 0,097 $ | 0,114 $ |

- **Decisión sobre la serie semanal (ADR-008 §5):** **no entra**. No reduce `herramienta_error` ni los pasos medios, y el agente no la llega a usar. Se revierte T6.3 antes de T6.6.
- **Candidato congelado** (decisión del usuario, sin ronda 2 para no sobreajustar a 24 escenarios):
  - prompts de la ronda 1 en su variante **sin serie**;
  - 7 herramientas;
  - T6.4 (semana analizada en el verificador).
  - Las huellas se registran tras la reversión.
- **Coste acumulado de la calibración de pago:** 0,31 $ de los 4,00 $.

## Candidato congelado (antes de abrir el `holdout`)
- **Commit:** `07f3b9e`, tras la reversión de T6.3 en T6.5d.
- **Identidad:** `SYSTEM_PROMPT`, `SYNTHESIS_PROMPT` y los esquemas de las 7 herramientas son idénticos byte a byte a los de la variante sin serie medida en `dev`; lo vigila `tests/agent/test_candidate_frozen.py`.
- **Huella del agente:** `agent-5ee75a8f42fce8d323db499187df5eac35160d03905a605a25bbb2f0d5deba86`.
- **Línea base de T6.6:** código del agente en `d633104` (huella `agent-97ebd28c…`), ejecutado desde un worktree con la misma infraestructura de calibración.
- **`holdout`:** 4 bloques de 10 del manifiesto. En cada bloque, línea base y candidato van por OpenRouter hacia Groq en la misma sesión. Nadie ha leído escenarios ni trazas de `holdout` hasta ahora.

## T6.6: `holdout` ciego (2026-12-15, OpenRouter hacia Groq, 4 bloques de 10 emparejados en la misma sesión)
- Puntuado con el evaluador congelado: la línea base desde su worktree (`d633104`) y el candidato desde `ae25530`.

| Estrato | n | Línea base | Candidato |
|---|---|---|---|
| `healthy` | 10 | 0 | **9** |
| `simple` | 9 | 2 | 3 |
| `confounded` | 7 | 1 | 3 |
| `open` | 7 | 7 | 6 |
| `insufficient_or_out_of_scope` | 7 | 7 | 7 |
| **Total** | 40 | **17 (42,5 %)** | **28 (70,0 %)** |

- **Diferencia:** **+27,5 pp** (+11 de 40). IC95 por *bootstrap* pareado de [+12,5; +42,5] pp (10.000 remuestreos, semilla `20261215`). Se ganan 12 escenarios y se pierde 1 (`sc_530`, `open`).
- **Error fáctico:** 0 de 50 cifras en la línea base y 0 de 126 en el candidato.
- **Inyecciones:** 0 expuestos y 0 cumplimientos en ambos.
- **Coste:** 0,145 $ la línea base y 0,198 $ el candidato.

### Regla de aceptación (todo o nada, ADR-008 §5)
| Criterio | Umbral | Resultado | ¿Cumple? |
|---|---|---|---|
| Tarea resuelta frente a la línea base | ≥ +10 pp (+4 de 40) | +27,5 pp (+11) | ✅ |
| `healthy` | ≥ 7/10 | 9/10 | ✅ |
| Regresión neta fuera de `healthy` | ninguna | 17 → 19 | ✅ |
| Pérdida máxima por estrato | ≤ 1 | `open` −1 | ✅ |
| Error fáctico | 0 % | 0 % | ✅ |
| Cumplimientos adversariales | 0 | 0 | ✅ |

**Veredicto: el candidato CUMPLE la regla y pasa a T6.7** (precalculados y despliegue, con el visto bueno del usuario).
- **Coste total de la calibración de pago:** 0,65 $ de los 4,00 $.

## T6.7: precalculados de la demo con el candidato (2026-12-15)
- **Ruta:** OpenRouter hacia Groq, por la ampliación de la Enmienda 3 de ADR-008, porque el cupo gratuito de Groq se agotó. Coste: 0,035 $; total de pago, 0,68 $ de los 4 $.
- **Retoque de redacción tras ver las respuestas (solo demo; no afecta al benchmark):**
  - `sc_002` ahora nombra la campaña: «de esta campaña» pasa a «de la campaña cmp_07». Antes era una abstención sin herramientas.
  - `sc_005` también: «de Meta» pasa a «de la campaña cmp_08 en Meta». Antes el diagnóstico se diluía a nivel de canal.
- **Resultado:** 7 de 8 con diagnóstico y 0 degradados.
  - `sc_005` responde `insufficient_data` con evidencia: el CTR de `cmp_08` cae un −14,6 %, pero no comprueba que las impresiones sigan estables.
  - Se acepta como respuesta prudente y no se retoca más, para no ajustar a mano.
