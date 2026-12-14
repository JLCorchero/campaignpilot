# Fase 5 — Entregable: agente B, sistema C, set de escenarios y benchmark A/B/C

- **Rama:** `fase-5-benchmark`
- **Decisiones:** ADR-006 (modelos, presupuesto y reglas, con las Enmiendas 1-5, todas aprobadas por el usuario) y ADR-007 (decisión de arquitectura tras el benchmark, aceptado).
- **Pre-revisiones del auditor:** `audits/T5.5_cumplimiento_sin_exposicion_neon.md`, `audits/T5.6_calibracion_r1_neon.md`, `audits/T5.6_calibracion_r2_neon.md`, `audits/T5.7_gptoss_400_neon.md` y `audits/T5.8_prerevision_ADR007_neon.md`.
- **Condición de terminado:** `BENCHMARK.md` reproducible y ADR de decisión → **cumplida** (`eval/reports/BENCHMARK.md`, `BENCHMARK_ANEXO.md`, `benchmark.json` y ADR-007).

## Resultado en una línea
Con Haiku 5.5 (veredicto oficial), **A compensa frente a C** (R1, +30 pp) y **empata con B en acierto** (R2 no demostrada por el borde), pero A cita **0 % de cifras erróneas** frente a errores semánticos de B que persisten incluso con Opus (6,1 %), cuesta la mitad y es la única arquitectura que no colapsa con el modelo de la demo. R3 (A con Haiku frente a B con Opus, 58 veces más caro): no concluyente.

## Qué se entrega
| Ticket | Resultado | Commits |
|---|---|---|
| T5.0a1-a3 | Síntesis sin turnos de herramienta; proveedores de evaluación (Anthropic directo y OpenRouter con ruta fija), caché ampliada y contador de coste con topes | `9501295` → `ea5aaf4`; `2ff9032` → `eea0360`; `d41adc6` → `4ede5c9` |
| T5.0b-c | Medidor de coste por llamada, perfiles y canario de pago; reintento de síntesis que nombra campo, tipo y límite | `6069984` → `655faef`; `4575a49` → `da68503` |
| T5.1 | Sets `calibration_v2` y `test_v1` (70), inyección acotada, validez semántica de las preguntas, sin solape calibración/test | `6b29327`…`497980e` → `e3b1c8a` |
| T5.2 | Agente B text-to-SQL: copia DuckDB de solo lectura, validador de `SELECT`, topes de filas y tiempo, libro propio | `afb2dce`, `2a49fd4` → `0ad67e5` |
| T5.3 | Sistema C: diagnóstico fijo, evidencias con las herramientas de A, redactor LLM verificado | `523b910` → `73859f5` |
| T5.4 | Runner del benchmark: resultados por par, metadatos estrictos y reanudación | `cb16c04` → `db522d0` |
| T5.5a1-a2 | Oráculo de verdad con SQL propio; métricas por escenario y sonda de exposición a la inyección | `a474a8c` → `bfeab4f`; `0557b57` → `f629df7` |
| T5.5b-c | Bootstrap pareado (10.000, semilla `20261212`) y reglas R1-R4; informe Markdown y JSON | `5aa0a78`, `a11716c` → `bd89c5f`; `7542523` → `bf87dea` |
| T5.5d-e | Cumplimiento adversarial con exposición (Enmienda 2); `calibration_v3` | `957f0c9` → `08564ee`; `91f0f82` → `db66376` |
| T5.6a-b | Fallos del montaje de la ronda 1: errores reales de DuckDB en B, caché por escenario, `max_tokens` 8192; `record_fact` por lotes (Enmienda 3) | `a23e4d4`, `85d8961` → `0541aa5`, `030ac70`; `c70b1c5` → `0cfb0df` |
| T5.6c-d | Prompts simétricos, canario sin dígitos y detector de eco (Enmienda 3); prompts de la ronda 3: estado en sistema, latencia de atribución (Enmienda 4) | `5f10587`, `2f9909d` → `017da94`; `f717347` → `49c0e36` (congelación) |
| T5.7a | Corrección del montaje tras congelar: el HTTP 400 de validación en servidor (Groq) es recuperable dentro del presupuesto | `18db66f` → `0cebe72`, `1666c75` |
| T5.8 / T5.8a | `BENCHMARK.md`, anexo y JSON; ADR-007; el informe fusiona ejecuciones del mismo perfil | `45fd152`, `23264b4`, `b7a36c2`; `f249da7` |
| T5.9 | Puerta 5A: contrato de la Fase 5 contra SPEC y smoke con B y C | `6567af6` |

## Ejecuciones de pago
| Ejecución | Escenarios | Coste |
|---|---|---|
| Canario y calibración (3 rondas, Haiku) | 43 × 3 sistemas × 3 | 2,05 $ |
| `test` con Haiku | 70 × A, B, C | 1,30 $ |
| `test` con `gpt-oss-120b` (incluida la repetición de B) | 70 × A, B, C | 0,70 $ |
| `test` con Opus (frontera) | 30 × A, B | 16,57 $ |
| **Total** | | **20,62 $** |

## Verificación
- `make check`: **1056 tests en verde y 1 `xfail` estricto** (`sc_005`, de la Fase 2).
- `make smoke`: bucle A, bucle B y pipeline C de extremo a extremo con `ScriptedProvider`, los tres verificados.
- Test de contrato de la Fase 5 (`tests/evaluation/test_spec_contract_fase5.py`): herramientas de B, perfiles, taxonomía, veredictos R1-R3 y validación en servidor, comprobados por mutación.
- `test` no contaminado: ningún cambio en prompts, herramientas, métricas, reglas, detector ni escenarios tras la congelación (`49c0e36`), salvo la corrección declarada de T5.7a (sin efecto sin el 400; solo se repitió B con `gpt-oss-120b`).

## Deuda para la Fase 6
- Demo con `gpt-oss-120b`: A se queda en `detect_anomalies` vacío y se abstiene en semanas sanas; el verificador rechaza `2026-W48` escrito con el libro vacío (`literal_digit`).
- Regenerar las respuestas precalculadas de la demo (el prompt de A cambió en T5.6c-d).
- `freeze_v1.json` no incluye `sql_agent/` ni el hash de ADR-006 (no cambiaron tras la congelación; anotado en `BENCHMARK.md`).
