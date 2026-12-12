# MEMORY.md — Estado vivo de CampaignPilot

> **Regla de higiene:** solo edita el Orquestador (Opus 5.5), al cerrar una fase, tras una auditoría o al final del día. Se **sobrescribe** con el estado actual; nunca es un log. Menos de 150 líneas.

---

## 1. Foto actual
- **Última actualización:** 2026-12-07
- **Fase activa:** Fase 4 (bucle A, proveedores, caché, **MVP desplegado**) en la rama `fase-4-agente-mvp`; plan aprobado por Neon y el usuario; ADR-005 aceptado. Hechos: D4, T4.1 (`dfd6c41`) y T4.2 (`9acb40d`); 447 tests en verde. Fases 0-3 fusionadas en `main`.
- **Plan:** `docs/superpowers/plans/2026-12-07-fase-4-agente-mvp.md`; ADR `docs/adr/ADR-005-bucle-proveedores-y-demo.md`.
- **Remoto:** `github.com/JLCorchero/CPilot` (privado), con `main` y `fase-4-agente-mvp` subidas (commits locales desde `ddda5bd` sin subir).
- **Bloqueantes (P0):** ninguno.
- **Carriles rápidos desde la última auditoría:** 0.
- **Siguiente acción:** UI cerrada por ahora y en `main` (`2641e66`): TU.1 (evidencias y recorrido), TU.2 (tema, layout app-first, inspector {ev_N}) y TU.3 (identidad «Editorial Growth Desk»: obsidiana cálida + bermellón `#FF5A1F`/`#C93B0B`, Instrument Serif solo en titulares por la Enmienda 1 de ADR-001, geometría seca). Paleta validada con el validador de dataviz; caución `#7C6A0A`/`#EAB308` y error `#A21CAF`/`#E11D74` para no confundirse con el acento. `make check-ui`: 28 tests. Pendiente de la Fase 6: la etapa «Respuesta» del recorrido lleva un check aunque haya abstención. Siguiente: Fase 5 (ADR-006; antes de congelar A, quitar `pending_tool_turn` de la síntesis y resolver `sc_006`).

> Las reglas de trabajo viven solo en `AGENTS.md` (protocolo v2.3.3); aquí no se duplican.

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
- **Presupuesto (2026-12-07):** la Fase 4 sigue a 0 €. Si en T4.4 OpenRouter `:free` falla o es inestable, se activa la bolsa prepago de OpenRouter cambiando solo el id del modelo. En la Fase 5, ~10-15 € puntuales con un ADR-006 que actualiza ADR-001, aprobado antes del primer gasto:
  - 3 perfiles, cada uno en su propia ejecución y sin fallback: barato de pago (p. ej. Haiku 5.5, workspace propio con tope duro) con el set completo; Groq `gpt-oss-120b` (o 20b, a decidir en ADR-006) con el set completo; *frontier* en ~30 escenarios de `test` estratificados y pre-registrados;
  - tabla A/B/C sobre el `test` completo para los 2 modelos completos; frontera de Pareto de los 3 solo sobre el subconjunto común de ~30;
  - modelos, precios del día, reglas «iguala o supera» y tope, con el usuario.
  - Infraestructura: HF Spaces 0 € en la Fase 4; Fly.io o un subdominio compartido se valoran en la Fase 6.
  - Condiciones de ADR-006 (revisión del plan de modelos, 2026-12-12): la hipótesis «A con modelo barato ≥ B con *frontier*» se pre-registra antes de ver `test` (puede refutarse); métricas de valor = verificadas a la primera, tasa de abstención y acierto de causa raíz (no «0 % de cifras inventadas», que es por construcción); precios verificados con documentación vigente al redactarlo.
  - Demo de pago (~2 €/mes, rompe el invariante 1): solo en la Fase 6 y con ADR, si las métricas reales de 429 y fallos en vivo lo justifican.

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
