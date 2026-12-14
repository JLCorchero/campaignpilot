# ADR-007 — Decisión de arquitectura tras el benchmark A/B/C

- **Estado:** propuesto (2026-12-14), pendiente de la aprobación del usuario y de la auditoría de cierre de la Fase 5.
- **Decisores:** usuario y Orquestador.
- **Evidencia:** `eval/reports/BENCHMARK.md` (ejecuciones `haiku-test`, `gpt_oss-test`, `gpt_oss-test-B-r3`, `opus-frontier-B` y `opus-frontier-A`), con las reglas de ADR-006 §4 fijadas antes de abrir `test` y la congelación de `eval/config/freeze_v1.json`.

## Contexto
ADR-002 eligió para el producto un agente con herramientas semánticas tipadas (A) y ADR-003 comprometió un benchmark contra dos alternativas: un agente text-to-SQL (B) y un pipeline determinista con un LLM que solo redacta (C). La Fase 5 ejecutó ese benchmark. Este ADR registra qué se decide a la vista de los resultados.

## Resultados que fundamentan la decisión
- **R1 (Haiku): A compensa frente a C.** +30,0 pp de tarea resuelta (IC95 [+17,1; +42,9]), sin perder en `simple + confounded` (+2,6 pp, IC95 [−7,9; +13,2]) y con un solo fallo `healthy` más que C.
- **R2 (Haiku): no se demuestra la no inferioridad de A frente a B**, por el borde (IC95 inferior −10,0 pp; la regla exige > −10). En acierto empatan (77,1 % frente a 75,7 %), pero **B tiene un 6,6 % de error fáctico y A un 0 %**, B cuesta el doble por tarea resuelta y es más lento (33 s frente a 18 s de mediana).
- **Con `gpt-oss-120b`** (el modelo de la demo), B se hunde al 14,3 % por errores de calendario y de `record_fact`, mientras A mantiene el 47,1 % (R2: A no inferior, +32,9 pp).
- **Con Opus**, A acierta más que B (86,7 % frente a 83,3 %) por un 40 % menos de coste.
- **R3: no concluyente** (−10,0 pp, IC95 [−23,3; +3,3], n = 30). A con Haiku (0,18 $) frente a B con Opus (10,41 $).
- **Seguridad:** 0 cumplimientos de *prompt injection* en todos los sistemas y perfiles.

## Decisión
1. **Se mantiene A como arquitectura del producto.** El benchmark no muestra que gane a B en acierto con Haiku, pero sí que nunca cita una cifra falsa, cuesta la mitad, responde antes y es la única opción que sigue funcionando con el modelo abierto de la demo. Para un analista que recomienda acciones sobre dinero, el error fáctico pesa más que un punto de acierto.
2. **C no sustituye a A, pero su detector sigue dentro de A** (`detect_anomalies`). C es el mejor en semanas sanas y el peor en preguntas abiertas y abstenciones; el agente aporta la cobertura y el detector la precisión.
3. **No se adopta un modelo de frontera en el producto.** Opus no mejora a A con Haiku de forma concluyente y cuesta unas 58 veces más.
4. **Se publica el resultado completo**, incluido lo que no salió como se esperaba: R2 no demostrado con Haiku, `healthy` de A con `gpt-oss-120b` (0/11) y las correcciones del montaje declaradas en `BENCHMARK.md`.

## Consecuencias
- **+** La decisión se apoya en reglas preregistradas y en `test` no contaminado; las correcciones posteriores a la congelación están acotadas, auditadas y declaradas.
- **−** Deuda para la Fase 6 (demo con `gpt-oss-120b`): A se queda en `detect_anomalies` vacío y se abstiene en semanas sanas, y el verificador rechaza `2026-W48` escrito con el libro vacío (`literal_digit`). Se corrigen en la demo sin tocar el benchmark congelado, y su efecto se valida en un set de calibración nuevo.
- **−** Las respuestas precalculadas de la demo deben regenerarse, porque el prompt de A cambió en T5.6c-d.
- **Trabajo futuro:** ver «Siguientes experimentos» en `BENCHMARK.md`.

## Alternativas descartadas
- **Cambiar a B (text-to-SQL):** empata en acierto con Haiku, pero con error fáctico, más coste y colapso con el modelo de la demo.
- **Cambiar a C (pipeline determinista):** no responde preguntas abiertas ni sabe abstenerse; R1 muestra que A lo compensa.
- **Ajustar prompts de A tras ver `test`:** violaría la congelación (ADR-006, Enmienda 4).
