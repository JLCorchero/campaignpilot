# Auditoría de cierre — Fase 2 (`fase-2-detector`)

**Veredicto: APROBADO CON CONDICIONES**

## Resumen de verificación

- **TDD ticket a ticket (`git log`):** cumplido en todos los tickets (`test` antes que `feat`): T2.1 (`3bd0b3c` → `c0d4f68`), T2.2 (`2267949` → `7625105`), T2.2b (`39d28d0` → `df3c908`), T2.3 (`6a1162b` → `676b49a`) y T2.4 (`be25d88` → `dfe8602`). Las modificaciones de tests en `df3c908` y `dfe8602` están justificadas y trazadas en ADR-004 y el entregable.
- **Independencia y fugas de verdad:** verificada. `detector.py` y `pipeline.py` operan solo sobre tablas públicas de DuckDB (`campaigns`, `ad_metrics_daily`, `ad_metrics_hourly`, `shop_orders_daily`), sin importar `generator` ni `scenarios`, ni leer `anomaly_ranges.yaml`, `true_*` ni `shop_multiplier`. `PIPELINE_LEVERS` es propio.
- **Determinismo:** verificado. Semillas disjuntas `1000–1029` (sin tocar `2000–2999`), desempates totales en `detector.py`, `pipeline.py` y `calibrate_tau`, y scripts reproducibles. `make check` pasa (127 en verde, 1 `xfail` estricto) y `make smoke` ejecuta 8/8 escenarios v0.
- **Honestidad del `xfail` de `sc_005`:** confirmada. En `sc_005` (`creative_fatigue`, magnitud `0.35`, 7 días), el CTR semanal cae `-16.6 %` (`0.00996` frente a mediana `0.01194`). Con `MAD_FLOOR = 0.05` (`0.00060 > SE = 0.00023`), el z-score es `-3.321`, por debajo de `τ = 3.5`. La limitación es real, está documentada en ADR-004 y protegida con `xfail(strict=True)`.

## Hallazgos

### P1 · TIPO 1 (corrección obligatoria)

1. **Contaminación cruzada en «Métricas por causa raíz» (`scripts/calibrate_detector.py`, L36-50 y L234-239).**
   `_metrics_by_group` asigna el `DetectionScore` del escenario completo a cada causa presente en `spec.anomalies`. En escenarios `confounded`, los TP y FN de una causa contaminan a la otra:
   - `cvr_drop` aparece en `eval/reports/DETECTION.md`, `ADR-004` y `FASE_2_ENTREGABLE.md` con recall `0.286` (2/7), cuando su recall real sobre las entidades afectadas por `cvr_drop` es **`0.000` (0/5)**: recibe como propios los TP de `creative_fatigue` en `sc_127` (`cmp_03`) y de `budget_cap` en `sc_128` (`cmp_09`).
   - A la inversa, `budget_cap` (`sc_128`) y `creative_fatigue` (`sc_127`) absorben los FN de `cvr_drop`, deprimiendo artificialmente su recall.
   No altera `τ = 3.5` (calibrado por escenario), pero falsea la tabla principal del entregable. **Acción:** calcular el desglose por causa sobre las entidades propias de cada anomalía (o reportar recall por causa sin atribución cruzada), añadir test unitario en `test_detection_eval.py` y regenerar `DETECTION.md`, `detection_calibration.json`, `ADR-004` y `FASE_2_ENTREGABLE.md`.

### P2 · TIPO 2 (mejora diferible)

2. **`tracking_loss` sutil sin cobertura en `calibration_v1` (`0/0`).**
   ADR-004 §1 exige reportar aparte el recall de `tracking_loss` sutil para vigilar el sesgo de atribución (−1σ), pero `scenario_builder.py` no fuerza ninguno y `calibration_v1.yaml` tiene 0. Diferible a Fase 5 al construir el set de test (garantizando ≥ 2 `tracking_loss` sutiles).
3. **Endurecimiento menor de tests.**
   En `tests/test_detector.py` (L249-264), los tests de la Enmienda 1 usan `tau=3.75` en lugar del `3.5` calibrado; conviene alinearlos con `load_detector_config()`. Además, `tests/test_independence.py` no inspecciona `scripts/calibrate_detector.py`.

## Preguntas de desafío

1. Con un recall real de **`0/5` en `cvr_drop`** en calibración, ¿basta con documentar en ADR-004 que `SE` + `τ = 3.5` deja ciego al baseline ante caídas de CVR < 40 %, o afectará a la interpretabilidad de C como rival en Fase 5?
2. Al no haber ningún `tracking_loss` sutil en calibración (`0/0`), ¿qué evidencia tenemos de que `τ = 3.5` no pierde señal frente al sesgo de atribución de los dos últimos días?
3. En `pipeline.py`, `_cause_impacts` ordena causas por `|Δ(conversion_value − spend)|` observado; en `tracking_loss` ese margen cae artificialmente por pérdida de medición. ¿Aceptamos que C priorice casi siempre `tracking_loss` sobre un `cpc_increase` concurrente?
