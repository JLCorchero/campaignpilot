# MEMORY.md — Estado vivo de CampaignPilot

> **Regla de higiene:** solo edita el Orquestador (Opus 5.5), al cerrar una fase, tras una auditoría o al final del día. Se **sobrescribe** con el estado actual; nunca es un log. Menos de 150 líneas.

---

## 1. Foto actual
- **Última actualización:** 2026-12-15
- **Fase activa:** Fase 6 (UI completa, README, RGPD y Reglamento de IA, vídeo y cierre público) en la rama `fase-6-cierre`. Plan `docs/superpowers/plans/2026-12-15-fase-6-cierre.md` y ADR-008 aceptados (2026-12-15, umbrales incluidos). Fases 0-5 fusionadas en `main` (Fase 5 en `2550f25`).
- **Producción:** API en el Space de HF `JLCorchero/campaignpilot-api`; web en `https://campaingpilot.vercel.app` (Vercel publica desde `main`).
- **Remoto:** `github.com/JLCorchero/campaignpilot` (privado; renombrado desde `CPilot` el 2026-12-13; GitHub redirige y el `origin` local aún apunta a `CPilot`). `main` subida en `2550f25`, con la rama `fase-5-benchmark` y la etiqueta `bench-v1` (commit congelado del benchmark, `49c0e36`).
- **Bloqueantes (P0):** ninguno.
- **Carriles rápidos desde la última auditoría:** 0. Registro de la auditoría (P1-2): `1666c75` (ampliación de la lista blanca en `llm/providers.py`, fichero crítico) y `f249da7` (`merge_runs`, carril rápido) se commitearon sin un `test(...)` en rojo previo; la auditoría de cierre los cubrió. Desde ahora, rojo previo también en ampliaciones de 2 líneas.
- **Siguiente acción:** T6.5b (parada limpia ante el cupo) y después T6.5c: perfil de calibración por **OpenRouter hacia Groq** (`OpenRouterBenchProvider`, clave `EVAL_OPENROUTER_API_KEY`), con tope local de 4,00 $ y el saldo prepago de 4,49 $ como corte. Aprobado por el usuario el 2026-12-15 (Enmienda 3 de ADR-008, que sustituye a la 2 porque Groq Developer no está disponible). Después:
  - el canario;
  - la línea base de `dev` repetida por esa ruta;
  - la ablación en `dev`: primero `sin_serie`, con hasta 3 rondas; luego `con_serie`;
  - T6.6 con bloques de 10 emparejados;
  - T6.7.
  - Mientras tanto avanzan T6.9 (README) y el vídeo con HyperFrames, **sin voz en off** (la voz local Kokoro sonaba demasiado sintética): textos del guion en pantalla y música baja. **Se hace cuando la UI esté cerrada** (decisión del usuario del 2026-12-15: puede proponer más ideas de UI), es decir, después de T6.7 (precalculados nuevos y despliegue).
- **Estado de la Fase 6:** commiteados T6.0-T6.4, T6.8b, T6.5 (prompts de la ronda 1 y `--variant`), T6.5a (3 etiquetas `insufficient_data` corregidas) y el retoque de UI (KPI y píldora).
  - **Línea base de `dev`:** 50,0 % (12/24), con `healthy` en 0/6.
  - **Cupo real de Groq:** 100 peticiones al día, unas 4 por escenario.
  - **Pendiente para T6.7:** bajar `daily_limit` a 15 y responder con HTTP 429 cuando Groq devuelva 429 (P1-3 de Neon; ruta protegida, se consulta al usuario).
- **Implementador B:** Gemini 4 Hydrogen `gemini-4-hydrogen-medium` en Antigravity (decidido por el usuario el 2026-12-13).

> Las reglas de trabajo viven solo en `AGENTS.md` (protocolo v2.3.5); aquí no se duplican.

## 2. Invariantes activos
- **Coste:** 0 € en el producto y la demo. El pago es solo para la evaluación (ADR-001 y ADR-006); el benchmark está cerrado con un gasto de 20,62 $. No hay más gasto aprobado.
- **Agente A:** herramientas tipadas, libro de evidencias, marcadores `{ev_N}`, renderizador y verificador deterministas, sin aritmética en el LLM. Es la arquitectura del producto (ADR-007).
- **Benchmark congelado:** `eval/config/freeze_v1.json` (`49c0e36`). Cualquier mejora del agente se valida en un set de calibración nuevo, nunca sobre `test` ni sobre los 43 de calibración ya usados (ADR-006, Enmienda 4).

## 3. Decisiones del usuario
- **ADR-007 (aceptado el 2026-12-14):** se mantiene A. R1 «A compensa» (+30 pp); R2 no demostrada por el borde, aunque A y B empatan en acierto y B comete errores semánticos en las cifras (también con Opus); R3 no concluyente. Opus se descarta por coste (~35 veces más) y por el invariante de 0 €.
- **Benchmark:** se priorizó un proyecto top frente a ahorrar, pero cada gasto requiere visto bueno.
- **Demo de pago:** solo en la Fase 6 y con ADR.

## 4. Fases
| Fase | Estado |
|---|---|
| 0-4 | Cerradas y fusionadas |
| 5 | Cerrada y fusionada (2026-12-14) |
| 6 | En curso |

## 5. Hallazgos abiertos (para la Fase 6)
- **Detector (ADR-004):** τ = 3,5 congelado; es ciego ante caídas de CVR y `sc_005` queda como `xfail` estricto.
- **Demo con `gpt-oss-120b`:**
  - A se queda en `detect_anomalies` vacío y da `healthy` 0/11;
  - el verificador rechaza `2026-W48` escrito con el libro vacío (`literal_digit`).
- **A y el historial semanal:** 26 escenarios con llamadas fallidas por rangos de semanas. Siguiente experimento: una herramienta de serie semanal.
- **Desafío 2 de la auditoría:** `test_independence` no inspecciona `scripts/bench_*.py` ni `calibrate_detector.py`.
- Limitación aceptada: el verificador no entiende la prosa (ADR-002).

## 6. Comandos
- `make install` · `make check` · `make smoke` · `make calibrate` · `make space` · `make check-ui`
- De pago, solo con visto bueno: `make canary` · `make eval` · `make bench`
- `make report RUNS="…"` regenera `eval/reports/BENCHMARK_ANEXO.md` y `benchmark.json`; la narrativa de `BENCHMARK.md` nunca se regenera.
