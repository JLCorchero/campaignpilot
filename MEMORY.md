# MEMORY.md — Estado vivo de CampaignPilot

> **Regla de higiene:** solo edita el Orquestador (Opus 5.5), al cerrar una fase, tras una auditoría o al final del día. Se **sobrescribe** con el estado actual; nunca es un log. Menos de 150 líneas.

---

## 1. Foto actual
- **Última actualización:** 2026-12-07
- **Fase activa:** Fase 4 (bucle A, proveedores, caché, **MVP desplegado**) en la rama `fase-4-agente-mvp`; plan aprobado por Neon (ronda 2), pendiente del usuario. Fases 0-3 fusionadas en `main`.
- **Plan:** `docs/superpowers/plans/2026-12-06-fase-3-herramientas-verificador.md`; entregable `docs/phases/FASE_3_ENTREGABLE.md`.
- **Remoto:** `github.com/JLCorchero/CPilot` (privado), con `main` y `fase-0-esqueleto` subidas.
- **Bloqueantes (P0):** ninguno.
- **Siguiente acción:** plan de la Fase 4 (bucle A, proveedores LLM, caché, **MVP desplegado**). Hay que consultar al usuario los modelos y proveedores.

> Las reglas de trabajo viven solo en `AGENTS.md` (protocolo v2.2); aquí no se duplican.

## 2. Invariantes activos
- **Coste:** 0 € en el producto. La excepción de pago es solo para la evaluación y está pendiente de aprobar (modelo, estimación y tope; ADR-001).
- **Agente A:** herramientas tipadas, libro de evidencias, marcadores `{ev_N}`, renderizador y verificador deterministas, sin aritmética en el LLM.
- **Benchmark:** A frente a B (text-to-SQL) y C (pipeline fijo). Se espera que C empate o gane en los casos canónicos.
- **Datos:** 4 canales y 26 semanas; datos horarios solo en las 4 últimas; segunda fuente `shop_orders_daily`.
- **Evaluación:** ~100 escenarios (≈ 30 de calibración y ≈ 70 de test, con ≥ 8 adversariales); métricas deterministas; un modelo por ejecución.

## 3. Decisiones del usuario (2026-12-05)
- Enfoque A como producto; B y C como rivales del benchmark.
- Excepción de coste solo para evaluar.
- Horizonte de 6 semanas, con el MVP desplegado en la semana 3.
- UI y despliegue como en FinRAG, más posibles skills de diseño.

## 4. Fases
| Fase | Estado |
|---|---|
| 0 | Cerrada y fusionada |
| 1 | Cerrada y fusionada |
| 2 | Cerrada y fusionada |
| 3 | Cerrada y fusionada |
| 4-6 | Pendientes |

## 5. Hallazgos abiertos
- GPT-6 Luna: `github-copilot/gpt-6-luna` en OpenCode (elegido por el usuario el 2026-12-06).
- **Detector (ADR-004):** τ = 3,5 aprobado y congelado. El baseline está ciego ante caídas de CVR (0/5) y solo ve la mitad de las fatigas (3/6); `sc_005` queda como `xfail` estricto.
- **Diferidos a la Fase 5** (P2 de Neon): ≥ 2 `tracking_loss` sutiles en el set de test; alinear los tests de la Enmienda 1 con el τ calibrado; que `test_independence` inspeccione `scripts/`.
- **Capa del agente A (Fase 3):** paquete `agent/` (catálogo, libro, 7 herramientas, renderizador y verificador); convenciones en SPEC. Limitación aceptada: el verificador no entiende la prosa (ADR-002).
- **Diferido a la Fase 5 (Fase 3):** diversificar los generadores de las propiedades del verificador y probar la poda parcial.
- **Pregunta de Neon pendiente:** C prioriza `tracking_loss` porque su margen reportado cae por la propia pérdida de medición. Revisarlo al definir las métricas del benchmark.

## 6. Comandos
- `make install` · `make check` · `make smoke` · `make calibrate` (reescribe el `tau` de `eval/config/detector.yaml` y genera `eval/reports/DETECTION.md`)
