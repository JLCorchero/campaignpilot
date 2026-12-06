# Fase 2 — Entregable: detector baseline, calibración y pipeline C

- **Rama:** `fase-2-detector`
- **Plan:** `docs/superpowers/plans/2026-12-06-fase-2-detector-pipeline.md`. Neon lo pre-revisó en dos rondas: la primera, APROBADO CON CONDICIONES con 2 P0; la segunda, APROBADO. ADR-004 tuvo una ronda más, APROBADO CON CONDICIONES.
- **Auditoría de cierre:** Neon, APROBADO CON CONDICIONES (`audits/FASE_2_auditoria.md`). El P1 (TIPO 1) se corrige en T2.5. Los P2 (TIPO 2) se difieren a la Fase 5: garantizar al menos 2 `tracking_loss` sutiles en el set de test, alinear los tests de la Enmienda 1 con el τ calibrado y que `test_independence` inspeccione los scripts.
- **Decisiones del usuario:**
  - detector de z-score robusto con regla horaria;
  - τ calibrado en unos 30 escenarios generados;
  - Enmienda 1 de ADR-004 (z consciente del volumen);
  - **τ = 3,5**.

## Qué se entrega
| Ticket | Resultado | Commits (rojo → verde) | Implementador |
|---|---|---|---|
| D2 | ADR-004 y `eval/config/detector.yaml` | `fd430f6`, `7db7272` | Opus |
| T2.1 | `scenario_builder.py` y `calibration_v1.yaml`: 30 escenarios (16 simples, de ellos 4 adversariales; 6 sanos; 8 confundidos), con semillas 1000-1029 y regenerables byte a byte | `3bd0b3c` → `c0d4f68` | Haiku 5.5 |
| T2.2 | `detector.py`: 6 features semanales como razón de sumas, z robusto frente a 8 semanas, regla horaria de presupuesto agotado (sin email) y solo tablas públicas | `2267949` → `7625105` | Haiku 5.5 |
| T2.2b | Enmienda 1: el denominador del z incluye el error estándar de muestreo (binomial o Poisson) | `39d28d0` → `df3c908` | Haiku 5.5 |
| T2.3 | `evaluation/detection.py` y `make calibrate`: P/R/F1, F1 medio por escenario, falsos positivos en sanos, regla de ADR-004 y `eval/reports/DETECTION.md` | `6a1162b` → `676b49a` | GPT-6 Luna |
| T2.4 | `pipeline.py`: tracking por canal más reglas por campaña, orden por impacto observado en DuckDB, palancas propias y `evaluate_pipeline` | `be25d88` → `dfe8602` | GPT-6 Luna |
| Calibración | τ = 3,5 escrito por `make calibrate` | `56da374`, `d335fae` | Opus |
| T2.5 | Corrección del P1 de la auditoría: recall por causa sin atribución cruzada y `affected_campaign_ids` pública | `a3ea1ab` → (este cierre) | Haiku 5.5 |

## Primera tabla de detección (calibración, τ = 3,5)
| Métrica | Valor |
|---|---|
| Precisión / recall / F1 micro | 1,00 / 0,85 / 0,92 |
| F1 medio por escenario | 0,75 |
| Falsos positivos por escenario sano | 0,00 |
| Recall por causa (entidades propias) | cpc_increase 9/9 · tracking_loss 29/29 · budget_cap 5/5 · creative_fatigue 3/6 · **cvr_drop 0/5** |

**Pipeline C, acierto de la causa principal:** simple 0,63 · confounded 0,88 · healthy 1,00. El smoke v0 da 7/8 (falla `sc_005`).

## Verificación
- `make check`: **128 tests en verde y 1 `xfail` estricto** (`sc_005`).
- `make smoke`: ejecuta C sobre los escenarios v0.
- `make calibrate`: es determinista.

## Desviaciones respecto al plan
- **Enmienda 1 de ADR-004, aprobada por el usuario:** sin ella, el MAD de 8 semanas subestimaba el ruido del CVR (±11 % con 40-80 conversiones) y aparecían falsos positivos de CVR en campañas sanas. Con τ calibrado, C acertaba solo el 62 % y fallaba `sc_001` y `sc_006`.
- **`test_tracking_flags_whole_channel`** ahora exige `tracking_ratio z < −τ`, que es lo que usa C, en lugar de que sea la feature dominante.
- **`test_pipeline_ignores_question`** exige además `status == answered`, para no pasar con un stub vacío.
- **`sc_005` queda como `xfail` estricto:** `MAD_FLOOR = 5 %` enmascara caídas leves de CTR y de CVR. Es una limitación documentada del baseline y no se reajusta a mano.

## Fuera de la fase
- El LLM redactor de C, las evidencias y el verificador (Fases 3 y 4).
- El set de test (Fase 5, semillas 2000-2999).
