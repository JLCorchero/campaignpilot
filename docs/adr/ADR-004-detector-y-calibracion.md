# ADR-004 — Detector baseline, calibración de τ y reglas del pipeline C

- **Estado:** aceptado (2026-12-06). El usuario eligió el detector y la política de calibración; el auditor pre-revisó el plan en dos rondas y este ADR en una. **El valor final de τ** (ahora 3,0 provisional) lo fija `make calibrate` con la regla de §2 y **requiere el visto bueno del usuario** al cerrar la Fase 2.
- **Configuración:** `eval/config/detector.yaml` (ruta protegida).
- **Decisores:** usuario y el orquestador.

## Contexto
El baseline sin LLM mide la **detección** (campaña × semana analizada) y alimenta el pipeline C. ADR-003 exige que generador y detector sean independientes, que los umbrales se ajusten solo en `calibration` y que las reglas se fijen antes de ver los números.

## Decisión

### 1. Detector: z-score robusto semanal más regla horaria
- **Features semanales por campaña**, calculadas como razón de sumas sobre las tablas públicas de DuckDB:
  - `cpc`, `cvr`, `ctr`, `spend` y `conversions`;
  - `tracking_ratio` = `conversions / shop_orders` del canal de la campaña (va invertido para evitar la división por cero; con `shop_orders = 0` vale `NULL` y no se marca).
- **Historia:** las 8 semanas previas a la analizada (W40-W47).
- **z robusto:** `z = (x − mediana) / max(1,4826 · MAD, MAD_FLOOR · |mediana|, 1e-9)`, con `MAD_FLOOR = 0,05`. Si la historia y el valor son 0, z = 0.
- **Enmienda 1 (2026-12-06, aprobada por el usuario): z consciente del volumen.** El denominador incluye además el error estándar de muestreo de la semana analizada, `SE`: `max(1,4826 · MAD, MAD_FLOOR · |mediana|, SE, 1e-9)`.
  - `cvr`: `SE = √(p(1−p)/clicks)`, con `p` = mediana histórica.
  - `ctr`: `SE = √(p(1−p)/impressions)`.
  - `conversions`: `SE = √mediana` (Poisson).
  - `tracking_ratio`: `SE = r · √(1/conversions + 1/shop_orders)`, con `r` = mediana y los recuentos de la semana analizada; si algún recuento es 0, se usa 1.
  - `cpc` y `spend`: `SE = 0`.
  - **Motivo:** con 40-80 conversiones a la semana, el ruido del CVR es de ±11 % y el MAD de 8 semanas lo subestima. Sin esta corrección, en calibración C acertaba solo el 62 % de la causa principal en los casos simples, con falsos positivos de CVR en campañas sanas. τ se recalibra con la misma regla de §2.
- **Desempate:** las detecciones se ordenan por `(score desc, campaign_id asc)`; en C, las causas empatadas se ordenan por el valor del enum.
- **Marca:** una campaña queda marcada si `max |z| > τ` o si se cumple la regla horaria.
- **Regla horaria (presupuesto agotado):** en algún día de W48, la última hora con gasto es ≤ `L_hist − cap_hour_margin` (3). `L_hist` es la mediana de la última hora con gasto de cada día de las `hourly_history_weeks` (3) semanas previas. Las horas a 0 seguidas de horas con gasto se ignoran. No se aplica a `email`, **ya en el detector**.
- **Sesgo conocido:** la latencia de atribución de los dos últimos días baja las `conversions` de W48 en torno a un 4-5 %, lo que sesga `tracking_ratio` y `cvr` hacia abajo (aproximadamente −1σ). `DETECTION.md` reporta aparte el recall de `tracking_loss` sutil.

### 2. Calibración de τ (regla fijada antes de ejecutar)
- **Set:** `eval/scenarios/calibration_v1.yaml`, con 30 escenarios (12 simples, 6 sanos, 8 confundidos y 4 simples adversariales). Usa semillas 1000-1999 e ids `sc_101` a `sc_130`.
- **Rejilla:** τ ∈ {2,0, 2,25, …, 5,0}.
- **Objetivo:** maximizar el **F1 medio por escenario** en los escenarios con anomalía, con la restricción de que **la media de falsos positivos por escenario sano sea ≤ 0,5**.
- **Desempates:**
  - si hay empate de F1, el τ más alto;
  - si ningún τ cumple la restricción, el de menos falsos positivos en sanos; si siguen empatados, el de mayor F1 y, después, el τ más alto.
- **τ queda congelado al cerrar la Fase 2.** Recalibrarlo exige un ADR nuevo.
- **Cobertura:** solo estratos diagnosticables. Los estratos `open` e `insufficient_or_out_of_scope` llegan en la Fase 5.
- **Semillas de test** (Fase 5): 2000-2999. Ningún código de la Fase 2 las genera.

### 3. Pipeline C (determinista; el LLM redactor llega en la Fase 4)
- **Nivel canal:** `tracking_loss` si el `tracking_ratio` del canal tiene z < −τ. No impide evaluar otras causas en sus campañas.
- **Nivel campaña,** se aplica la primera regla que encaje:
  1. `budget_cap` (no en `email`);
  2. `creative_fatigue`: `ctr` z < −τ;
  3. `cpc_increase`: `cpc` z > τ, `|ctr z| ≤ τ` y `|cvr z| ≤ τ` (esta última se relaja si el canal tiene `tracking_loss`); no en `email`;
  4. `cvr_drop`: `cvr` z < −τ, `|ctr z| ≤ τ` y el canal sin `tracking_loss`.
- **Orden entre causas:** por impacto observado en DuckDB, `|Δ Σ(conversion_value − spend)|` de W48 frente a la mediana de las 8 semanas previas. Se quedan como mucho 2 causas. Sin causas, el resultado es `no_anomaly`.
- **Palancas propias** (`PIPELINE_LEVERS`), sin importar las etiquetas del generador.
- **Limitación aceptada:** C ignora la pregunta.

## Consecuencias
- El baseline es explicable y barato, y su debilidad esperada (las preguntas abiertas y lo que queda fuera de sus reglas) es justo lo que mide el benchmark.
- La independencia la garantiza `tests/test_independence.py`: el detector y C no importan ni el generador ni los escenarios.

## Alternativas descartadas
- **STL sobre la serie diaria:** aporta poco con 26 semanas, porque la agregación semanal ya elimina la estacionalidad del día de la semana.
- **Isolation Forest:** menos explicable y con hiperparámetros propios.
- **τ fijo de 3,0 sin calibrar:** menos defendible.

## Resultado de la calibración (2026-12-06, τ = 3,5 aprobado por el usuario)
- Con la regla de §2 y la Enmienda 1, sale **τ = 3,5**. En calibración: precisión micro 1,00, recall 0,85, F1 medio por escenario 0,75 y 0 falsos positivos en sanos. Detalle en `eval/reports/DETECTION.md`.
- Pipeline C en calibración, acierto de la causa principal: simple 0,63, confounded 0,88 y healthy 1,00.
- **Limitación conocida:** `MAD_FLOOR = 5 %` y el error estándar de muestreo enmascaran las caídas leves de CTR y de CVR. Recall por causa con entidades propias (corregido en T2.5): `creative_fatigue` 3/6 y **`cvr_drop` 0/5**; el resto, 100 %. En calibración, el baseline no detecta ninguna caída de CVR. `sc_005` queda marcado como `xfail` estricto en `tests/test_pipeline.py`. No se reajusta a mano para no sobreajustar la calibración.
