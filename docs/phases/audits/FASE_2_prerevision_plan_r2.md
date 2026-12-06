# Pre-revisión del plan · Fase 2 (Ronda 2)

**Veredicto:** **APROBADO**

Los 6 hallazgos de la ronda 1 quedan resueltos y las correcciones no introducen bloqueantes; solo dos detalles menores de especificación (P2).

## Estado de los hallazgos de la ronda 1

| ID | Hallazgo (R1) | Estado | Verificación |
|---|---|---|---|
| **P0-1** | Confusiones en reglas de C (`email`, `confounded`) | Resuelto | Niveles no excluyentes (`tracking_loss` canal vs. campaña); `creative_fatigue` precede a `cpc_increase`; este exige `\|ctr z\| ≤ τ`, excluye `email` y relaja `\|cvr z\| ≤ τ` con `tracking_loss` (T2.4). |
| **P0-2** | División por cero en `tracking_ratio` (`m = 1,0`) | Resuelto | Invertido a `conversions / shop_orders` (`NULL` si `shop_orders = 0`), z negativo y `test_total_tracking_loss_no_division_error` (D2, T2.2). |
| **P1-1** | Sesgo del F1 micro y cota en `healthy` | Resuelto | `scenario_f1` medio con `healthy_fp_rate ≤ 0,5`, *fallback* al menor FP sano y `test_calibrate_tau_respects_healthy_fp` (D2, T2.3). |
| **P1-2** | Cobertura parcial de `calibration_v1` | Resuelto | D2 documenta estratos diagnosticables y congela `τ` tras Fase 2 (ver P2-1 para `DETECTION.md`). |
| **P1-3** | `score = +inf` y latencia en W48 | Resuelto | `score` finito (`budget_exhausted` aparte), ranking por impacto `\|Δ Σ(conversion_value − spend)\|` en DuckDB y latencia documentada (D2, T2.2, T2.4). |
| **P2-1** | Huecos en tests e independencia | Resuelto | `test_independence.py` bloquea `scenarios` en `detector.py`/`pipeline.py`; añadidos tests pedidos y eliminado el umbral `≥ 60 %`. |

## Hallazgos nuevos

### P0 / P1
Ninguno.

### P2 (menores, no bloqueantes)
1. **P2-1 · Desalineación D2 vs. T2.3 en `DETECTION.md`:** D2 compromete reportar aparte el *recall* de `tracking_loss` sutil y la cobertura parcial de `calibration_v1`, pero el punto 4 de T2.3 los omite. Incluirlos en `scripts/calibrate_detector.py`.
2. **P2-2 · Desempate del *fallback* y `week` en `pipeline.py`:** en `calibrate_tau` (D2/T2.3), fijar desempate si varios `τ` empatan al mínimo FP sano (mayor `scenario_f1`, luego mayor `τ`). En T2.4, añadir `week: str = "2026-W48"` a `diagnose` y `run_pipeline` para alinearlos con `detect`.
