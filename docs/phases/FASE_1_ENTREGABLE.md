# Fase 1 — Entregable: datos sintéticos, DuckDB y escenarios

- **Rama:** `fase-1-datos`
- **Plan:** `docs/superpowers/plans/2026-12-05-fase-1-datos-sinteticos.md`. Lo pre-revisó Neon en dos rondas: la primera, BLOQUEADO con 2 P0; la segunda, APROBADO CON CONDICIONES.
- **Estado:** implementada, pendiente de la auditoría de cierre.

## Qué se entrega
| Ticket | Resultado | Commits (rojo → verde) | Implementador |
|---|---|---|---|
| T1.1 | `generator/world.py`. Mundo base reproducible por semilla: 16 campañas, 4 canales, 26 semanas; datos horarios internos y diarios como suma exacta; tienda calculada desde las ventas reales; latencia de atribución; coste fijo en email | `28287a1` → `daf207a` | Haiku 5.5 |
| T1.2 | `generator/anomalies.py` y `anomaly_ranges.yaml`. Cinco firmas con cascada, `tracking_loss` a nivel de canal, canales compatibles, rango sutil y reparto determinista por restos mayores | `8c41597` → `229641d` (test ajustado) → `6ab6466` | Haiku 5.5 |
| T1.3 | `store.py`. Carga en DuckDB sin columnas internas; vista diaria por campaña con razón de sumas y `NULLIF` | `dab4f16` → `06ec0ea` | Haiku 5.5 |
| T1.4 | `generator/labels.py` y `scenarios.py`. Hechos esperados calculados desde los datos publicados, con unidad; `rank_by_impact` por margen reportado frente al mundo base; formato de escenario con reglas de coherencia; 8 escenarios en `eval/scenarios/scenarios_v0.yaml` | `42d1a7d` → `65ce91b` | GPT-6 Luna (`github-copilot/gpt-6-luna`) |
| Smoke | `make smoke` materializa los 8 escenarios y los carga en DuckDB | `1bad91e`, `1025928` | Opus |

## Verificación
- `make check`: **79 tests en verde**; lint y formato limpios.
- `make smoke`: los 8 escenarios dan las causas esperadas. El confundido sale como `[tracking_loss, cpc_increase]`; el sano y la pregunta abierta, sin causas.
- Robustez: las pruebas de T1.1 pasan con las semillas 0-39 y las de T1.2 con las semillas 0-19 (comprobado con un script desechable).

## Desviaciones respecto al plan, todas decididas por el Orquestador
- **T1.1:** el factor de la tienda se estrecha a [0,95, 1,05] y la latencia a un 14-16 % (estaban en [0,9, 1,1] y 10-20 %), para que los tests sean robustos entre semillas. El coste fijo de email sube a 55 €/día, con un ROAS de email de 21-38.
- **T1.2:** se sustituye el `Binomial` por un reparto determinista, porque su ruido rompía las tolerancias. `test_cpc_increase_signature` compara ahora con el mundo base (más estricto) en un commit `test(T1.2)` aparte.
- **T1.4:** `test_facts_computed_from_data_not_params` compara con el CPC nominal del canal, porque la inyección es exacta sobre el base. Lo detectó Luna y se corrigió antes del commit en rojo.

## Fuera de la fase
- El detector y el pipeline C (Fase 2) y el set completo de unos 100 escenarios (Fase 5).
