# Fase 6 — Entregable: demo calibrada, UI completa, README y vídeo

- **Rama:** `fase-6-cierre`
- **Plan y decisiones:** `docs/superpowers/plans/2026-12-15-fase-6-cierre.md` y ADR-008 (aceptado el 2026-12-15, con las Enmiendas 1-4).
- **Pre-revisiones del auditor:** `audits/FASE_6_prerevision_plan.md`, `audits/FASE_6_prerevision_plan_r2.md`, `audits/UI_preplan_neon.md`, `audits/T6.5_cuota_rpd_neon.md` y `audits/T6.5_ronda1_hipotesis_neon.md`.
- **Condición de terminado:** UI completa, README con RGPD y Reglamento de IA, y vídeo → **cumplida**. El vídeo es el reel de 48 s para LinkedIn; el usuario decidió (2026-12-16) no grabar el de 2 minutos, y `docs/video/GUION.md` queda solo como referencia.

## Resultado en una línea
La demo gratuita (Groq, `gpt-oss-120b`) pasa de abstenerse en las semanas sanas a aprobar el `holdout` ciego: **70,0 % frente a 42,5 % de la línea base** (+27,5 pp, IC95 [+12,5; +42,5]), `healthy` 9/10 y error fáctico 0 %. El benchmark `bench-v1-final` no se toca.

## Qué se entrega
| Ticket | Resultado | Commits |
|---|---|---|
| T6.0 | `verify_freeze` comprueba las 9 huellas contra `bench-v1-final`; `freeze_v1.json` registra `valid_at` | `68acca3` → `ce8f79a` |
| T6.1 | Sets `calibration_demo_dev` (24) y `calibration_demo_holdout` (40), semillas 3000-3999 | `1f6ba94` → `d879d99` |
| T6.2 | Perfil `demo_groq` a 0 € (solo A, sin claves de evaluación, reanudación) y línea base en `dev` | `bbfdcb2` → `d633104`, `4944318` |
| T6.3 / T6.5d | `get_weekly_series`; la ablación la descarta y se revierte: A sigue con 7 herramientas | `f0ab277` → `86ba78d`; `5136d7d` → `07f3b9e` |
| T6.4 | El verificador acepta la semana analizada validada en cerrado | `a021ac3` → `c4d3632` |
| T6.5 / T6.5a-c | Prompts de la ronda 1; 3 etiquetas `insufficient_data` corregidas; parada limpia ante el cupo de Groq; calibración por OpenRouter hacia Groq (Enmiendas 1-3) | `182b13b` → `78b45e6`; `7af8eb8` → `596e5d4`; `2ec9825` → `9704332`; `7b00c2a` → `60a23e5` |
| T6.6 | `holdout` ciego aprobado (Enmienda 4) | `ae25530`, `06a64fa`, `41ee0b1` |
| T6.7 | 8 precalculados nuevos (7 con diagnóstico); en vivo, 15 preguntas al día y 429 si el proveedor agota su cupo; API desplegada en el Space | `140d489`, `7ad7389`, `c504d41`, `01fa80b` |
| T6.8a-b | `benchmark.json` con frontera por perfil y declaraciones; pestaña Benchmark con el aviso del art. 50 | `1e0c814` → `a0d08e3`; `e6025b6` → `b7a25de`, `c80d459` |
| T6.9 | README: demo, arquitectura, benchmark, reproducción, coste, RGPD y Reglamento de IA | `a353c72` |
| T6.10 | Guion del vídeo de 2 minutos (sustituido por el reel de 48 s) | `7956b8d` |
| T6.11-T6.12 | Pulido visual de la UI: Pareto en SVG, veredictos, anillo, barras A/B/C, evidencias legibles y cifras subrayadas | `185231c` → `d055852`; `176d8d8` → `77d5cd4`, `74086ca` |
| Vídeo | Reel de 48 s en HyperFrames y reel de 48 s en Remotion (MP4 final renderizado, fuera de git) con cifras reales | `2e5a9b8`; `39ac006` → `919cea7` |

## Gasto
- Pago por OpenRouter hacia Groq: **0,68 $** de un tope de 4 $ (0,65 $ de calibración y 0,035 $ de los 8 precalculados de T6.7; Enmienda 3). El producto y la demo siguen a 0 €.

## Verificación (tras el último commit, `919cea7`)
- `make check`: **1271 tests en verde y 1 `xfail` estricto** (`sc_005`).
- `make check-ui`: **66 tests en verde**, más `tsc` y lint.
- `make smoke`: bucle A, verificador de T6.4 con libro vacío, bucle B y pipeline C, todos verificados.
- Contrato de SPEC de la Fase 6: las 7 herramientas de A (`tests/agent/test_spec_contract_tools.py`), el perfil `demo_groq` separado de los de evaluación (`tests/evaluation/test_demo_profile.py`, CA-7) y los códigos de error de la API (`tests/api/test_spec_contract.py`).

## Pendiente fuera del código
- Cierre público híbrido (archivo de `AGENTS.md` y `MEMORY.md` en Obsidian y `AGENTS.md` público mínimo), cuando el usuario decida hacer público el repo.

## Deuda conocida
- Detector (ADR-004): τ = 3,5 congelado, ciego ante caídas de CVR; `sc_005` sigue como `xfail` estricto.
- Limitación aceptada: el verificador no entiende la prosa (ADR-002).
- `gpt-oss · B` del benchmark tiene el coste infravalorado por la caché (declarado en `benchmark.json` y en la UI).
