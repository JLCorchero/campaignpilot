# MEMORY.md — Estado vivo de CampaignPilot

> **Regla de higiene:** solo edita el Orquestador (Opus 5.5), al cerrar una fase, tras una auditoría o al final del día. Se **sobrescribe** con el estado actual; nunca es un log. Menos de 150 líneas.

---

## 1. Foto actual
- **Última actualización:** 2026-12-06
- **Fase activa:** Fase 3 **cerrada en la rama `fase-3-herramientas`, pendiente del push y el merge**. Siguiente: Fase 3 (herramientas tipadas, libro de evidencias, renderizador y verificador).
- **Plan:** `docs/superpowers/plans/2026-12-06-fase-3-herramientas-verificador.md`; entregable `docs/phases/FASE_3_ENTREGABLE.md`.
- **Remoto:** `github.com/JLCorchero/CPilot` (privado), con `main` y `fase-0-esqueleto` subidas.
- **Bloqueantes (P0):** ninguno.
- **Siguiente acción:** merge de la Fase 3 con el visto bueno → plan de la Fase 4 (bucle A, proveedores LLM, caché, **MVP desplegado**). Hay que consultar al usuario los modelos y proveedores.

## 2. Reglas acordadas con el usuario
- Todo en español salvo los identificadores.
- Informes al usuario mínimos: solo lo que influye en una decisión.
- Consultar antes de cualquier decisión crítica (§5 de AGENTS.md).
- Neon pre-revisa todos los planes y ADR antes de llevarlos al usuario. Se lanza como agente de Antigravity en Orca (`orca agent launch --agent antigravity --model gemini-4-neon-medium`), igual que en FinRAG, y escribe su informe en `docs/phases/audits/`.
- El Orquestador hace los commits de los tickets sin preguntar (siempre con rutas explícitas); **push**, repo remoto y merge requieren el visto bueno del usuario (AGENTS.md v2.2).
- Los terminales de los workers de Orca se cierran en cuanto entregan o tras 2 minutos sin actividad. Los informes van a `.worker_reports/`.
- Workflow SDD + TDD v2.1, con la plantilla de Obsidian (`Workflow/Workflow SDD + TDD multi-agente (plantilla).md`).
- El diario técnico vive en Obsidian (`Diarios de Proyectos/CampaignPilot — Diario técnico.md`), sigue `Estructura Diarios.md` y se actualiza tras cada bloque. Sin mini-retos.

## 3. Invariantes activos
- **Coste:** 0 € en el producto. La excepción de pago es solo para la evaluación y está pendiente de aprobar (modelo, estimación y tope; ADR-001).
- **Agente A:** herramientas tipadas, libro de evidencias, marcadores `{ev_N}`, renderizador y verificador deterministas, sin aritmética en el LLM.
- **Benchmark:** A frente a B (text-to-SQL) y C (pipeline fijo). Se espera que C empate o gane en los casos canónicos.
- **Datos:** 4 canales y 26 semanas; datos horarios solo en las 4 últimas; segunda fuente `shop_orders_daily`.
- **Evaluación:** ~100 escenarios (≈ 30 de calibración y ≈ 70 de test, con ≥ 8 adversariales); métricas deterministas; un modelo por ejecución.

## 4. Decisiones del usuario (2026-12-05)
- Enfoque A como producto; B y C como rivales del benchmark.
- Excepción de coste solo para evaluar.
- Horizonte de 6 semanas, con el MVP desplegado en la semana 3.
- UI y despliegue como en FinRAG, más posibles skills de diseño.

## 5. Fases
| Fase | Estado |
|---|---|
| 0 | Cerrada y fusionada |
| 1 | Cerrada y fusionada |
| 2 | Cerrada y fusionada |
| 3 | Cerrada (pendiente del merge) |
| 4-6 | Pendientes |

## 6. Hallazgos abiertos
- GPT-6 Luna: `github-copilot/gpt-6-luna` en OpenCode (elegido por el usuario el 2026-12-06).
- **Detector (ADR-004):** τ = 3,5 aprobado y congelado. El baseline está ciego ante caídas de CVR (0/5) y solo ve la mitad de las fatigas (3/6); `sc_005` queda como `xfail` estricto.
- **Diferidos a la Fase 5** (P2 de Neon): ≥ 2 `tracking_loss` sutiles en el set de test; alinear los tests de la Enmienda 1 con el τ calibrado; que `test_independence` inspeccione `scripts/`.
- **Capa del agente A (Fase 3):** paquete `agent/` (catálogo, libro, 7 herramientas, renderizador y verificador); convenciones en SPEC. Limitación aceptada: el verificador no entiende la prosa (ADR-002).
- **Diferido a la Fase 5 (Fase 3):** diversificar los generadores de las propiedades del verificador y probar la poda parcial.
- **Pregunta de Neon pendiente:** C prioriza `tracking_loss` porque su margen reportado cae por la propia pérdida de medición. Revisarlo al definir las métricas del benchmark.

## 7. Comandos
- `make install` · `make check` · `make smoke` · `make calibrate` (reescribe el `tau` de `eval/config/detector.yaml` y genera `eval/reports/DETECTION.md`)
