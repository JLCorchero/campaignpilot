# MEMORY.md — Estado vivo de CampaignPilot

> **Regla de higiene:** solo edita el Orquestador (Opus 5.5), al cerrar una fase, tras una auditoría o al final del día. Se **sobrescribe** con el estado actual; nunca es un log. Menos de 150 líneas.

---

## 1. Foto actual
- **Última actualización:** 2026-12-16
- **Fase activa:** cierre de la Fase 6 en la rama `fase-6-cierre`. Todos los tickets T6.0-T6.12 commiteados; entregable en `docs/phases/FASE_6_ENTREGABLE.md`. Fases 0-5 fusionadas en `main` (Fase 5 en `2550f25`).
- **Producción:** API en el Space de HF `JLCorchero/campaignpilot-api` (ya con el candidato de T6.6 y los límites de T6.7); web en `https://campaingpilot.vercel.app` (Vercel publica desde `main`, así que la UI de T6.8-T6.12 sale al fusionar).
- **Remoto:** `github.com/JLCorchero/campaignpilot` (privado; el `origin` local aún apunta a `CPilot` y GitHub redirige). `main` subida en `2550f25`, con la etiqueta `bench-v1` (`49c0e36`). La etiqueta `bench-v1-final` se sube en 5D.
- **Bloqueantes (P0):** ninguno.
- **Carriles rápidos desde la última auditoría:** 0. Registro de la auditoría de la Fase 6 (P1-2): `7ad7389`, `140d489` y `c80d459` se commitearon sin `test(...)` en rojo previo; se cubrió después (`tests/test_precompute.py`). Rojo previo también en commits de UI sin ticket.
- **Siguiente acción:** 5D (merge y push de `main` y de la etiqueta `bench-v1-final` con visto bueno, comprobación en vivo de Vercel y del Space, notas de Obsidian). 5B hecha (`docs/phases/audits/FASE_6_auditoria.md`, aprobado con condiciones) y sus condiciones cerradas en T6.13 y 5C.
- **Demo calibrada (ADR-008, Enmienda 4):** `holdout` 70,0 % frente a 42,5 % (+27,5 pp, IC95 [+12,5; +42,5]), `healthy` 9/10, error fáctico 0 %. Gasto de OpenRouter 0,68 $ de 4 $ (0,65 $ de calibración y 0,035 $ de precalculados). La serie semanal (T6.3) quedó descartada y revertida (T6.5d); A sigue con 7 herramientas.
- **Vídeo:** dos reels de 48 s con cifras reales: HyperFrames (`video/campaignpilot`) y Remotion (`video/campaignpilot-remotion`, transiciones de remocn MIT, sin sonido). Los MP4 viven fuera de git (`renders/` y `out/`). El reel de 48 s es el vídeo del proyecto: el usuario descartó el de 2 minutos (2026-12-16).
- **Implementador B:** Gemini 4 Hydrogen `gemini-4-hydrogen-medium` en Antigravity (decidido por el usuario el 2026-12-13).

> Las reglas de trabajo viven solo en `AGENTS.md` (protocolo v2.3.5); aquí no se duplican.

## 2. Invariantes activos
- **Coste:** 0 € en el producto y la demo. El pago es solo para la evaluación (ADR-001 y ADR-006); el benchmark está cerrado con un gasto de 20,62 $. No hay más gasto aprobado.
- **Agente A:** herramientas tipadas, libro de evidencias, marcadores `{ev_N}`, renderizador y verificador deterministas, sin aritmética en el LLM. Es la arquitectura del producto (ADR-007).
- **Benchmark congelado:** `eval/config/freeze_v1.json` (`49c0e36`). Cualquier mejora del agente se valida en un set de calibración nuevo, nunca sobre `test` ni sobre los 43 de calibración ya usados (ADR-006, Enmienda 4).

## 3. Decisiones del usuario
- **Cierre público (2026-12-16):** se publica solo `video/campaignpilot-remotion` como muestra de vídeo; se retiran `video/campaignpilot` (HyperFrames) y `.claude/` entero, junto con lo que ya prevé el cierre público de `AGENTS.md` §5. El perfil de pago `demo_openrouter_groq` se conserva, documentado en SPEC como cerrado.
- **ADR-007 (aceptado el 2026-12-14):** se mantiene A. R1 «A compensa» (+30 pp); R2 no demostrada por el borde, aunque A y B empatan en acierto y B comete errores semánticos en las cifras (también con Opus); R3 no concluyente. Opus se descarta por coste (~35 veces más) y por el invariante de 0 €.
- **Benchmark:** se priorizó un proyecto top frente a ahorrar, pero cada gasto requiere visto bueno.
- **Demo de pago:** solo en la Fase 6 y con ADR.

## 4. Fases
| Fase | Estado |
|---|---|
| 0-4 | Cerradas y fusionadas |
| 5 | Cerrada y fusionada (2026-12-14) |
| 6 | Cierre (5A-5C hechos; falta 5D) |

## 5. Hallazgos abiertos (deuda documentada)
- **Detector (ADR-004):** τ = 3,5 congelado; es ciego ante caídas de CVR y `sc_005` queda como `xfail` estricto.
- **Serie semanal:** probada en T6.3 y descartada por la ablación (T6.5d); en el benchmark congelado A tuvo 26 escenarios con rangos de semanas fallidos.
- Limitación aceptada: el verificador no entiende la prosa (ADR-002).

## 6. Comandos
- `make install` · `make check` · `make smoke` · `make calibrate` · `make space` · `make check-ui`
- De pago, solo con visto bueno: `make canary` · `make eval` · `make bench`
- `make report RUNS="…"` regenera `eval/reports/BENCHMARK_ANEXO.md` y `benchmark.json`; la narrativa de `BENCHMARK.md` nunca se regenera.
