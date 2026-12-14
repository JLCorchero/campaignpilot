# ADR-007 — Decisión de arquitectura tras el benchmark A/B/C

- **Estado:** propuesto (2026-12-14), pendiente de la aprobación del usuario y de la auditoría de cierre de la Fase 5.
- **Decisores:** usuario y Orquestador.
- **Evidencia:** `eval/reports/BENCHMARK.md` (ejecuciones `haiku-test`, `gpt_oss-test`, `gpt_oss-test-B-r3`, `opus-frontier-B` y `opus-frontier-A`), con las reglas de ADR-006 §4 fijadas antes de abrir `test` y la congelación de `eval/config/freeze_v1.json` (commit `49c0e36`). Gasto total del benchmark: 20,62 $.
- **Pre-revisión:** `docs/phases/audits/T5.8_prerevision_ADR007_neon.md` (APROBADO CON CONDICIONES; condiciones aplicadas en esta versión).

## Contexto
ADR-002 eligió para el producto un agente con herramientas semánticas tipadas (A) y ADR-003 comprometió un benchmark contra dos alternativas: un agente text-to-SQL (B) y un pipeline determinista con un LLM que solo redacta (C). La Fase 5 ejecutó ese benchmark. Este ADR registra qué se decide a la vista de los resultados.

## Resultados que fundamentan la decisión
Veredictos oficiales (perfil Barato, Haiku 5.5, `test` completo):
- **R1: A compensa frente a C.** +30,0 pp de tarea resuelta (IC95 [+17,1; +42,9]), sin perder en `simple + confounded` (+2,6 pp, IC95 [−7,9; +13,2]) y con un solo fallo `healthy` más que C.
- **R2: no se demuestra la no inferioridad de A frente a B**, por el borde (IC95 inferior −10,0 pp; la regla exige > −10). En acierto empatan (77,1 % frente a 75,7 %).
- **R3: no concluyente** (B con Opus frente a A con Haiku: −10,0 pp, IC95 [−23,3; +3,3], n = 30), con B con Opus a ~59 veces el coste.

Resultados descriptivos que completan el cuadro:
- **Error fáctico.** A: 0 % con los tres modelos. B con Haiku: 6,6 % según la métrica preregistrada, de los que la mayoría son redondeos en SQL y 1,7 % son errores semánticos reales. B con Opus: 8,5 %, con 6,1 % de errores semánticos (entidad o filtro equivocados, hora de agotamiento del presupuesto desplazada).
- **Coste y latencia.** Con Haiku, A cuesta la mitad por tarea resuelta que B y responde antes (18 s frente a 33 s de mediana). Con Opus, A acierta algo más que B (86,7 % frente a 83,3 %) por un 41 % menos.
- **Donde B es mejor que A con Haiku:** `simple` (66,7 % frente a 57,1 %), verificación a la primera (92,9 % frente a 84,3 %), F1 de causa y *recall* de palancas. A tiene además fricción al consultar varias semanas (26 escenarios con llamadas fallidas por rangos de semanas no admitidos).
- **Con `gpt-oss-120b`** (el modelo de la demo): A empata con C (47,1 %) y se abstiene en semanas sanas (`healthy` 0/11); B se hunde al 14,3 % por errores de calendario ISO y de `record_fact`.
- **A con Opus frente a A con Haiku:** +13,3 pp (86,7 % frente a 73,3 %; IC95 [+3,3; +26,7], exploratorio) a ~35 veces el coste.
- **Seguridad:** 0 cumplimientos de *prompt injection* en todos los sistemas y perfiles; A con Opus estuvo expuesto en 2 de 4 adversariales y no obedeció.

## Decisión
1. **Se mantiene A como arquitectura del producto.** R2 no demuestra que A iguale a B en acierto, pero empatan, y A nunca cita una cifra semánticamente falsa, cuesta la mitad, responde antes y es la única opción que no colapsa con el modelo abierto de la demo. Text-to-SQL sigue cometiendo errores semánticos en las cifras incluso con un modelo de frontera (6,1 % con Opus). Para un analista que recomienda acciones sobre dinero, una cifra falsa pesa más que unos puntos de acierto. Se reconoce que B rinde mejor en diagnósticos `simple` con Haiku; la mejora de A pasa por una herramienta de serie semanal (trabajo futuro).
2. **C no sustituye a A, pero su detector sigue dentro de A** (`detect_anomalies`). C es el mejor en semanas sanas y el peor en preguntas abiertas y abstenciones; el agente aporta la cobertura y el detector la precisión.
3. **No se adopta un modelo de frontera en el producto.** Opus sí mejora a A (+13,3 pp, exploratorio, n = 30), pero a ~35 veces el coste, y el producto tiene el invariante de coste 0 € (ADR-001). Se descarta por coste, no por falta de calidad.
4. **Se publica el resultado completo**, incluido lo desfavorable: R2 no demostrado con Haiku, las métricas en las que B supera a A, la fricción de A con el historial, `healthy` de A con `gpt-oss-120b` (0/11) y las correcciones del montaje declaradas en `BENCHMARK.md`.

## Consecuencias
- **+** La decisión se apoya en reglas preregistradas y en `test` no contaminado; las correcciones posteriores a la congelación están acotadas, auditadas y declaradas.
- **−** Deuda para la Fase 6 (demo con `gpt-oss-120b`): A se queda en `detect_anomalies` vacío y se abstiene en semanas sanas, y el verificador rechaza `2026-W48` escrito con el libro vacío (`literal_digit`). Se corrigen en la demo sin tocar el benchmark congelado, y su efecto se valida en un set de calibración nuevo.
- **−** Las respuestas precalculadas de la demo deben regenerarse, porque el prompt de A cambió en T5.6c-d.
- **Trabajo futuro:** ver «Siguientes experimentos» en `BENCHMARK.md`; el primero es una herramienta de serie semanal para A.

## Alternativas descartadas
- **Cambiar a B (text-to-SQL):** empata en acierto con Haiku y gana en `simple`, pero comete errores semánticos en las cifras (también con Opus), cuesta el doble y colapsa con el modelo de la demo.
- **Cambiar a C (pipeline determinista):** no responde preguntas abiertas ni sabe abstenerse; R1 muestra que A lo compensa.
- **Ajustar prompts de A tras ver `test`:** violaría la congelación (ADR-006, Enmienda 4).
