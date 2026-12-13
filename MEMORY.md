# MEMORY.md — Estado vivo de CampaignPilot

> **Regla de higiene:** solo edita el Orquestador (Opus 5.5), al cerrar una fase, tras una auditoría o al final del día. Se **sobrescribe** con el estado actual; nunca es un log. Menos de 150 líneas.

---

## 1. Foto actual
- **Última actualización:** 2026-12-12
- **Fase activa:** Fase 5 (agente B, set de escenarios, evaluación y benchmark A/B/C) en la rama `fase-5-benchmark`. Plan `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` y ADR-006 **aceptados** (2 rondas de Neon). Fases 0-4 y la UI (TU.1-TU.3) fusionadas en `main`.
- **Producción:** API en el Space de HF `JLCorchero/campaignpilot-api`; web en `https://campaingpilot.vercel.app` (Vercel publica desde `main`).
- **Remoto:** `github.com/JLCorchero/CPilot` (privado). `main` subida en `2641e66`; ramas `docs-memoria-ui` y `fase-5-benchmark` sin subir.
- **Bloqueantes (P0):** ninguno.
- **Carriles rápidos desde la última auditoría:** 0.
- **Siguiente acción:** T5.5a2, métricas como funciones puras (tarea resuelta por estrato, cobertura de hechos, error fáctico con `evaluation/oracle.py`, adversariales y secundarias). T5.5a1 cerrado: oráculo con SQL propio validado contra las herramientas de A (~370 evidencias × 4 escenarios) y contra el generador (70 escenarios de `test`). Problema conocido: `aggregate(dim=campaign)` registra `m.share` con entidad plana y el oráculo la marca como `ambiguo` (se decidirá en la calibración, T5.6). Gastado: 0,22 $.
- **Piloto de implementador (solo este proyecto, decidido por el usuario el 2026-12-13):** desde T5.3 el Implementador B es `github-copilot/gemini-4-hydrogen` (OpenCode, medium) en lugar de `gpt-6-luna`. Métrica: rondas hasta el verde, correcciones del Orquestador al código y desviaciones del ticket (referencia: T5.2 de Luna, 1 corrección de código). Si fallan 2 rondas, se vuelve a Luna. **T5.3:** rojo y verde a la primera, 0 asks, 0 correcciones de código del Orquestador (solo reforzó 1 test). **T5.5a1:** rojo y verde a la primera, sin ninguna corrección. **T5.4:** rojo y verde a la primera, 0 asks y 0 correcciones de código; el Orquestador corrigió 2 tests suyos (aritmética del corte de presupuesto y frontera de reintentos), y el informe del verde dio un recuento de tests incorrecto (890 frente a 818 reales). `AGENTS.md` y la plantilla de Obsidian no se tocan hasta el cierre de la Fase 5.

> Las reglas de trabajo viven solo en `AGENTS.md` (protocolo v2.3.3); aquí no se duplican.

## 2. Invariantes activos
- **Coste:** 0 € en el producto. La excepción de pago es solo para la evaluación y está pendiente de aprobar (modelo, estimación y tope; ADR-001).
- **Agente A:** herramientas tipadas, libro de evidencias, marcadores `{ev_N}`, renderizador y verificador deterministas, sin aritmética en el LLM.
- **Benchmark:** A frente a B (text-to-SQL) y C (pipeline fijo). Se espera que C empate o gane en los casos canónicos.
- **Datos:** 4 canales y 26 semanas; datos horarios solo en las 4 últimas; segunda fuente `shop_orders_daily`.
- **Evaluación:** ~100 escenarios (≈ 30 de calibración y ≈ 70 de test, con ≥ 8 adversariales); métricas deterministas; un modelo por ejecución.

## 3. Decisiones del usuario
- Enfoque A como producto; B y C como rivales del benchmark. Excepción de coste solo para evaluar.
- **ADR-006 (2026-12-12):** Haiku 5.5 (calibración + `test` completo, A/B/C), `gpt-oss-120b` (`test` completo, A/B/C) y Opus 5.5 (30 escenarios, A y B, tras la puerta de coste). Todo por OpenRouter prepago con ruta fija. Tope de 15 € con corte al 80 % del saldo neto. Métrica principal «tarea resuelta». R1: A ≥ C + 10 pp con las guardas de `healthy` y de `simple + confounded`. R2: A no inferior a B (−10 pp). R3 exploratoria. B con libro propio (`record_fact`). Adversariales: exposición + cumplimiento. Oráculo SQL independiente.
- Demo de pago: solo en la Fase 6 y con ADR.

## 4. Fases
| Fase | Estado |
|---|---|
| 0 | Cerrada y fusionada |
| 1 | Cerrada y fusionada |
| 2 | Cerrada y fusionada |
| 3 | Cerrada y fusionada |
| 4 | Cerrada y fusionada (con la UI TU.1-TU.3) |
| 5 | En curso |
| 6 | Pendiente |

## 5. Hallazgos abiertos
- GPT-6 Luna: `github-copilot/gpt-6-luna` en OpenCode (elegido por el usuario el 2026-12-06).
- **Detector (ADR-004):** τ = 3,5 aprobado y congelado. El baseline está ciego ante caídas de CVR (0/5) y solo ve la mitad de las fatigas (3/6); `sc_005` queda como `xfail` estricto.
- **Diferidos a la Fase 5** (P2 de Neon): ≥ 2 `tracking_loss` sutiles en el set de test; alinear los tests de la Enmienda 1 con el τ calibrado; que `test_independence` inspeccione `scripts/`.
- **Capa del agente A (Fase 3):** paquete `agent/` (catálogo, libro, 7 herramientas, renderizador y verificador); convenciones en SPEC. Limitación aceptada: el verificador no entiende la prosa (ADR-002).
- **Diferido a la Fase 5 (Fase 3):** diversificar los generadores de las propiedades del verificador y probar la poda parcial.
- **Pregunta de Neon pendiente:** C prioriza `tracking_loss` porque su margen reportado cae por la propia pérdida de medición. Revisarlo al definir las métricas del benchmark.

## 6. Comandos
- `make install` · `make check` · `make smoke` · `make calibrate` (reescribe el `tau` de `eval/config/detector.yaml` y genera `eval/reports/DETECTION.md`)
