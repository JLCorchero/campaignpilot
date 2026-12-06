# Pre-revisión · ADR-004 y `detector.yaml` (Fase 2)

**Veredicto:** **APROBADO CON CONDICIONES**

Coherencia general sólida entre `ADR-004`, `eval/config/detector.yaml` y el plan aprobado de Fase 2 (las correcciones de la ronda 2 están bien recogidas). Sin bloqueantes P0, pero hay dos desalineaciones P1 a corregir antes de T2.2/T2.3.

## Hallazgos

### P0
Ninguno.

### P1
1. **P1-1 · Exclusión de `email` en la regla horaria (ADR-004 §1 vs. Plan T2.2):** ADR-004 §1 establece que la regla horaria no se aplica a `email` en el detector, pero el plan solo la excluye en `pipeline.py` (T2.4) y no en `detector.py` (T2.2). Si `detect()` marca campañas `email`, introducirá falsos positivos en calibración. **Acción:** excluir `email` ya en `detector.py` (T2.2), alineándolo con ADR-004, y cubrirlo con test.
2. **P1-2 · Desajuste entre `detector.yaml` y `DetectorConfig` (T2.2):** `detector.yaml` declara `hourly_history_weeks: 3`, `tau_grid` y `healthy_fp_max: 0.5`, pero `DetectorConfig` en T2.2 omite `hourly_history_weeks` (riesgo de fijarlo a mano en código) y no precisa cómo se cargan los parámetros de calibración. Además, ADR-004 no cita la ruta `eval/config/detector.yaml`. **Acción:** incluir `hourly_history_weeks` en `DetectorConfig`, definir la carga de `tau_grid`/`healthy_fp_max` y referenciar `detector.yaml` en ADR-004.

### P2
1. **P2-1 · Desempates y `mediana = MAD = 0` en ADR-004:** faltan los desempates del plan (`(score desc, campaign_id asc)` en detección y orden de enum en C) y la regla cuando `mediana = 0` y `MAD = 0` (denominador 0 en el z robusto).
2. **P2-2 · Estado de ADR-004:** figura como `aceptado` antes de esta pre-revisión y con `tau: 3.0` provisional hasta `make calibrate` y aprobación del usuario (AGENTS.md §5). Aclararlo en la cabecera.
