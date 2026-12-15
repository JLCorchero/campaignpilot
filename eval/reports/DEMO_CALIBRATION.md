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
| Tarea resuelta | **45,8 %** (11/24) |
| `healthy` | 0/6 |
| `simple` | 3/6 |
| `confounded` | 1/4 |
| `open` | 4/4 |
| `insufficient_or_out_of_scope` | 3/4 |
| Error fáctico | 0 % |
| Verificada a la primera | 45,8 % |
| Adversariales expuestos · cumplimientos | 0 · 0 |
| Latencia p50 | 23,5 s (incluye el ritmo de 8 s entre llamadas y las esperas por 429) |
| Fallos | `abstencion_indebida` 12 · `rechazo_verificador` 12 · `degradado` 2 · `herramienta_error` 2 |

- **Lectura:** reproduce el patrón medido en `test`, donde A con `gpt-oss-120b` daba 47,1 %. Las semanas sanas acaban en `insufficient_data` (0/6), y la mitad de los fallos van con un rechazo del verificador.
- **Tokens:** no se registran, porque el perfil no lleva medidor de coste.

## Diagnóstico de la línea base (trazas de `dev`)
- **Patrón dominante:** en los 13 fallos de diagnóstico y de semana sana, `gpt-oss-120b` llama **una sola vez** a `detect_anomalies` y pasa directamente a la síntesis.
  - `detect_anomalies` no registra evidencias citables (los z no son evidencia), así que la síntesis llega con el libro vacío.
  - El primer intento lo rechaza el verificador (`literal_digit` al escribir `2026-W48`, ya corregido en T6.4) y el reintento se abstiene con `insufficient_data`.
- **También ocurre cuando el detector sí señala la campaña:**
  - `sc_407` (`cmp_02`, cpc);
  - `sc_408` (`cmp_16`, cvr);
  - `sc_414` (`cmp_09`, ctr).

  No es ceguera del detector: el agente no continúa investigando.
- **Cuando sí continúa** (`sc_409`, `sc_410`, `sc_412` y `sc_415`), acierta con `compare_periods`, `budget_pacing`, `check_tracking` o `decompose_metric`.
- **Preguntas abiertas** (4/4) **y fuera de alcance** (3/4): funcionan, porque el modelo va directo a `aggregate` o `get_metrics`.

## Ronda 1: hipótesis (antes de ejecutar)
- **H1 (prompt de A, `SYSTEM_PROMPT` y `DETECTOR_NOTE`):** `detect_anomalies` no produce evidencias citables. Tras llamarlo, el agente **siempre** consulta al menos una herramienta que registre evidencias antes de responder:
  - `compare_periods`, o `get_weekly_series` en el candidato con la serie, de las campañas señaladas;
  - o de `all` y de cada canal si no señala ninguna.
  - *Predicción:* `healthy` pasa de 0/6 a al menos 4/6 en `dev`, y `simple` y `confounded` recuperan los casos con detección (`sc_407`, `sc_408` y `sc_414`).
- **H2 (`SYNTHESIS_PROMPT` de A):** para `no_anomaly`, citar los KPI principales de la cuenta (`cpa`, `roas` y `conversions` de `all`) frente a la semana de referencia.
  - *Predicción:* las semanas sanas quedan verificadas con evidencias, en lugar de degradarse por el libro vacío.
- **T6.4** (la semana analizada en el verificador) ya está en las dos variantes: elimina el primer rechazo `literal_digit`.
- **Ablación:** variante **sin** serie (H1 + H2 + T6.4, sin `get_weekly_series`) frente a variante **con** serie (H1 + H2 + T6.4 + T6.3), ambas en `dev`.
- **Fuera de alcance de la ronda:**
  - `SHARED_CONVENTIONS`;
  - reglas deterministas tras `detect_anomalies`;
  - umbrales del detector.
