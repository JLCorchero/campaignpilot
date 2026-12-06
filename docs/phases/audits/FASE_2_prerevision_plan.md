# Pre-revisión del plan de la Fase 2 (Detector baseline y Pipeline C)

**Veredicto:** **APROBADO CON CONDICIONES**

El aislamiento vía DuckDB (sin columnas internas) y calibrar un único parámetro ($\tau$) en 30 escenarios (480 pares campaña-semana) son defendibles. Sin embargo, hay fallos en las reglas de C y en `tracking_ratio` que debilitarían artificialmente a C y sesgarían la calibración.

## Hallazgos

### P0 (bloqueantes)

1. **P0-1 · Confusiones garantizadas en las reglas de C (T2.4):**
   - *`creative_fatigue` en `email` → `cpc_increase`:* en `email` el gasto es fijo (`anomalies.py`), por lo que bajar `clicks` sube `cpc` con `cvr` estable. Al ir la regla 3 (`cpc_increase`) antes que la 5 (`creative_fatigue`), C emitirá `cpc_increase` en un canal sin subasta.
   - *`tracking_loss` bloquea `cpc_increase` en `confounded`:* `tracking_loss` desploma `cvr` en todo el canal; `|cvr z| ≤ τ` (regla 3) impide detectar `cpc_increase` en `sc_007`, y el orden excluyente por campaña impide emitir dos causas en `cmp_06`.
   - *Ajuste:* evaluar `tracking_loss` por canal sin excluir otras causas en sus campañas; exigir `|ctr z| ≤ τ` en `cpc_increase` (o evaluar `creative_fatigue` antes); y relajar `|cvr z| ≤ τ` cuando el canal tiene `tracking_loss`.

2. **P0-2 · División por cero en `tracking_ratio` (D2, T2.2):**
   - `anomaly_ranges.yaml` admite `tracking_loss` hasta `m = 1.00`. Con 7 días, `conversions = 0` en W48 y `shop_orders / conversions` da `NULL`/`inf`, sin manejo definido ni test.
   - *Ajuste:* usar `conversions / shop_orders` (denominador no nulo; z negativo señala pérdida) o tratar `conversions == 0` con `shop_orders > 0`, y añadir test con `m = 1.0`.

### P1 (corregir en ADR-004 y el plan)

3. **P1-1 · Sesgo del F1 micro hacia `tracking_loss` y falta de cota en `healthy` (D2, T2.3):**
   - Cada `tracking_loss` suma 3–5 entidades positivas (~40–50 % del total), dominando el F1 micro. Además, con 24 escenarios positivos frente a 6 sanos, el F1 micro puro no acota los FP en `healthy`.
   - *Ajuste:* calibrar con F1 macro por escenario o fijar en ADR-004 un FPR máximo en `healthy` antes de ejecutar.

4. **P1-2 · Divergencia de `calibration_v1.yaml` frente a ADR-003 §2 (T2.1):**
   - Faltan `open` e `insufficient_or_out_of_scope` (30 % en ADR-003), haciendo parecer a C artificialmente fuerte en `DETECTION.md`.
   - *Ajuste:* documentar en ADR-004 y `DETECTION.md` que `calibration_v1.yaml` cubre solo estratos diagnosticables y cómo se ampliará en Fase 5 sin reajustar $\tau$.

5. **P1-3 · `score = +inf` en `budget_cap` y latencia en W48 (T2.2, T2.4):**
   - `score = +inf` obliga a C a priorizar siempre `budget_cap` aunque su impacto en margen (`rank_by_impact`) sea menor.
   - La latencia de los 2 últimos días (`world.py`) recorta `conversions` en W48 ~4,6 % en semanas sanas, sesgando `tracking_ratio` (~+1σ) y `cvr`. Documentarlo en ADR-004.

### P2 (rigor y tests)

6. **P2-1 · Huecos en tests e independencia (T2.1–T2.4):**
   - `test_independence.py`: prohibir también importar `campaignpilot.scenarios` en `detector.py` y `pipeline.py`.
   - T2.1: validar en `test_calibration_mix` los ≥ 2 sutiles y la mezcla exacta de `confounded`.
   - T2.4: comprobar ambas causas en `sc_007`, añadir tests de `evaluate_pipeline` y `creative_fatigue` en `email`, y quitar el umbral muerto `≥ 60 %` de la regla 1 (`tracking_ratio` es constante por canal: siempre 0 % o 100 %).

## Preguntas de desafío

1. Al invertir la ratio a `conversions / shop_orders`, ¿cuánto reduce la latencia de 2 días en W48 el *recall* de `tracking_loss` sutil (`[0.10, 0.20]`)?
2. Para ordenar dos causas en C sin acoplarse al generador, ¿no conviene usar el impacto económico observado en DuckDB en vez de `max |z|` (y `+inf`), más fiel a §6?
3. ¿Se congelará $\tau$ tras la Fase 2 o se recalibrará en la Fase 5 al incorporar `open` e `insufficient_or_out_of_scope`?
