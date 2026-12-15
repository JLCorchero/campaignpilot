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
