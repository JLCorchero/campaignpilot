# Auditoría de cierre de la Fase 6 (Auditor, medium, sesión limpia)

- **Fecha:** 2026-12-16
- **Rama auditada:** `fase-6-cierre` (`HEAD`: `7201299`) frente a `main` (`2550f25`)
- **Alcance:** `AGENTS.md`, `MEMORY.md`, `SPEC.md`, `docs/phases/FASE_6_ENTREGABLE.md`, plan `docs/superpowers/plans/2026-12-15-fase-6-cierre.md`, `ADR-008` (Enmiendas 1–4), pre-revisiones (`FASE_6_prerevision_plan*.md`, `UI_preplan_neon.md`, `T6.5_*.md`), `README.md`, `eval/reports/DEMO_CALIBRATION.md`, `web/public/benchmark.json`, `eval/config/freeze_v1.json`, `docs/video/GUION.md`, historial `git log main..HEAD`, diff `git diff main..HEAD`, y revisión de seguridad y cifras en `video/` y `.claude/skills/`. Ejecución 100 % offline (`make check`, `make check-ui`, `make smoke`).
- **Veredicto:** **APROBADO CON CONDICIONES**

No hay bloqueantes `P0`: los invariantes de §2 (coste 0 € en producto y demo, bucle propio, ninguna cifra sin herramienta, evaluación determinista, aislamiento y ausencia de secretos) se cumplen, `bench-v1-final` permanece intacta (9/9 huellas verificadas, `manifest_v1.json` y `test_v1.yaml` sin cambios byte a byte), y toda la batería offline pasa en verde (`1271 passed, 1 xfailed`, `66/66` tests de UI y `make smoke`). La aprobación queda condicionada a corregir el hallazgo `P1-1` (`TIPO 1`, accesibilidad ARIA en los dos gráficos SVG interactivos de la UI) antes de 5D, junto con los ajustes menores `P2-1` a `P2-3`, y a valorar en 5C los dos hallazgos `escalar` (`P1-2` y `P2-4`).

---

## 1. Verificación del TDD ticket a ticket (`main..HEAD`)

| Ticket | Commits | Cumplimiento TDD | Observaciones |
|---|---|---|---|
| **T6.0** | `68acca3` (`test`) → `ce8f79a` (`feat`) | **CUMPLE** | `verify_freeze` y `valid_at` con entrega roja previa y tests de mutación. |
| **T6.1** | `1f6ba94` (`test`) → `d879d99` (`feat`) | **CUMPLE** | Sets `calibration_demo_dev` (24) y `holdout` (40) con entrega roja previa. |
| **T6.2** | `bbfdcb2` (`test`) → `d633104` (`feat`), `4944318` (`docs`) | **CUMPLE** | Perfil `demo_groq`, `PacedProvider`, caché efectiva de Groq y script de calibración. |
| **T6.3** | `f0ab277` (`test`) → `86ba78d` (`feat`) | **CUMPLE** | `get_weekly_series` con entrega roja previa (revertido después en T6.5d). |
| **T6.4** | `a021ac3` (`test`) → `c4d3632` (`feat`) | **CUMPLE** | Semana analizada en `verifier.py` y `loop.py`, con 240 casos de propiedad y cierre de poda. |
| **T6.5a** | `7af8eb8` (`test`) → `596e5d4` (`fix`) | **CUMPLE** | Corrección de 3 fechas `insufficient_data` con test de regresión en rojo previo. |
| **T6.5** | `182b13b` (`test`) → `78b45e6` (`feat`) | **CUMPLE** | Prompts de ronda 1 y variante de ablación sin serie, protegiendo `SHARED_CONVENTIONS`. |
| **T6.5b** | `2ec9825` (`test`) → `9704332` (`feat`) | **CUMPLE** | Parada limpia ante cuota diaria, `modelo_distinto`, huella de agente y `--half`. |
| **T6.5c** | `7b00c2a` (`test`) → `60a23e5` (`feat`) | **CUMPLE** | Perfil `demo_openrouter_groq` con tope de 4 $, ledger acumulativo y canario. |
| **T6.5d** | `5136d7d` (`test`) → `07f3b9e` (`refactor`) | **CUMPLE** | Fixtures del candidato congelado antes de revertir T6.3. |
| **T6.6** | `ae25530`, `06a64fa`, `41ee0b1` (`docs`) | **EXENTO (sin código)** | Registro de huellas, veredicto de `holdout` (Enmienda 4) y coste. |
| **T6.7** | `140d489` (`feat`), `7ad7389` (`feat`), `01fa80b` (`fix`) | **NO CUMPLE** *(ver P1-2)* | `7ad7389` toca ruta protegida (`src/campaignpilot/api/app.py`) y `tests/api/test_app.py` en un solo commit sin `test(T6.7)` rojo previo; `140d489` añade `--provider openrouter_groq` en `scripts/precompute.py` sin `test(T6.7)` previo ni cobertura unitaria de esa rama. `01fa80b` solo añade fixtures/tests. |
| **T6.8a** | `1e0c814` (`test`) → `a0d08e3` (`feat`) | **CUMPLE** | Ampliación de `benchmark.json` (bloque `frontier` y `declarations`) antes de T6.3/T6.5. |
| **T6.8b** | `e6025b6` (`test`) → `b7a25de` (`feat`) | **CUMPLE** | Vista Benchmark, aviso art. 50, Open Graph y `make web-bench`. |
| *(sin ID)* | `c80d459` (`feat(ui)`) | **NO CUMPLE** *(ver P1-2)* | Añade `buildKpiStrip` y toca 4 ficheros de producción (`benchmark.ts`, `BenchmarkView.tsx`, `App.tsx`, `App.css`) + `benchmark.test.ts` en un único commit sin `test(...)` rojo previo. |
| **T6.9** | `a353c72` (`docs`) | **EXENTO (sin código)** | Redacción de `README.md` (RGPD y Reglamento de IA). |
| **T6.10** | `7956b8d` (`docs`) | **EXENTO (sin código)** | Guion del vídeo de 2 minutos (`docs/video/GUION.md`). |
| **T6.11** | `185231c` (`test`) → `d055852` (`feat`) | **CUMPLE** | Pareto SVG, tarjetas de decisión, atajo `Cmd/Ctrl+Enter` y recorrido. |
| **T6.12** | `176d8d8` (`test`) → `77d5cd4` (`feat`), `74086ca` (`fix`) | **CUMPLE** | Entrega roja previa en `176d8d8`. `74086ca` es ajuste visual de 4 líneas en 2 ficheros (`App.tsx`/`App.css`, sin lógica en `lib/`). |
| **Vídeo / skills** | `2e5a9b8`, `67c393e`, `39ac006`, `c9b2c2d`, `97e5ef0`, `919cea7` | **EXENTO (material de vídeo/skills)** | Composiciones HyperFrames y Remotion y skills de apoyo. |

---

## 2. Verificación de la Puerta 5A

Comprobado directamente tras el último commit (`7201299`), 100 % offline:

1. **Tests de contrato contra `SPEC.md`:**
   - `tests/agent/test_spec_contract_tools.py`: verifica que `Herramientas de A` en `SPEC.md` coincide con `set(TOOL_REGISTRY)` (7 herramientas exactas, sin restos de `get_weekly_series`). **OK.**
   - `tests/evaluation/test_demo_profile.py` (CA-7): verifica que `Perfil de calibración de la demo` (`demo_groq`) coincide con `DEMO_PROFILES` y permanece disjunto de `_PROFILE_SETTINGS`. **OK.**
   - `tests/api/test_spec_contract.py`: verifica rutas, `AskRequest`, `AskResponse`, `Settings` y códigos de error (`404`, `422`, `429`, `503`). **OK.**
   - `tests/test_web_bench.py`: verifica que `web/public/benchmark.json` coincide byte a byte con `eval/reports/benchmark.json` y que `Makefile` define `web-bench`. **OK.**
   - `tests/evaluation/test_freeze.py`: verifica las 9 huellas de `eval/config/freeze_v1.json` contra `git show bench-v1-final:<ruta>` y `valid_at == "bench-v1-final"`. **OK.**
2. **`make check`:** `ruff check .` (0 errores), `ruff format --check .` (285 ficheros formateados) y `pytest` (**1271 passed, 1 xfailed** — `sc_005`, documentado en ADR-004). **OK.**
3. **`make check-ui`:** `tsc -b` (0 errores), `oxlint` (0 warnings, 0 errores en 50 ficheros) y `node --test src/lib/` (**66/66 passed**). **OK.**
4. **`make smoke`:** los 8 escenarios v0, capa determinista A, bucle A, verificador T6.4 con libro vacío y `2026-W48`, bucle B y pipeline C, todos verificados en DuckDB en memoria. **OK.**
5. **`MEMORY.md`:** refleja correctamente el cierre de Fase 6 (5A completado, siguiente acción 5B → 5C → 5D), estado del Space/Vercel y deuda conocida. **OK** *(matiz de cifra de gasto en P2-2)*.

### Comprobaciones transversales (seguridad, congelación, higiene y vídeo)
- **Secretos y aislamiento:** 0 claves reales ni `.env` en el diff, en `video/` ni en `.claude/skills/`. Los archivos temporales `.hyperframes/` con rutas locales no están rastreados por git. `src/campaignpilot/api/` y `deploy/` no referencian ninguna clave `EVAL_*` ni `demo_openrouter_groq`.
- **Contaminación de `bench-v1-final`:** `eval/scenarios/manifest_v1.json`, `test_v1.yaml` y `calibration_v1.yaml` tienen diff vacío frente a `main`. Las semillas de calibración de demo (`3000–3999`) viven en `manifest_demo_v1.json`.
- **Higiene de commits:** ningún mensaje de commit nombra agentes internos ni incluye `Co-Authored-By` (las menciones a `Opus` se refieren al modelo evaluado en el benchmark).
- **Cifras de `video/`:** tanto `video/campaignpilot/compositions/a4.html` como `video/campaignpilot-remotion/src/data.ts` coinciden con `web/public/benchmark.json` (77,1 %, 75,7 %, 47,1 %, +30,0 pp, IC95 [+17,1; +42,9], 0,0 % / 6,6 % / 8,5 %, 0,0076 $, puntos de Pareto y advertencia de caché de `gpt-oss · B`).

---

## 3. Hallazgos (`P0/P1/P2` × `aplicable-directo` / `escalar`)

### P0 — Bloqueantes
*Ninguno.*

### P1 — Importantes

| ID | Tipo | Hallazgo, evidencia y acción |
|---|---|---|
| **P1-1** | `P1` · `aplicable-directo` *(TIPO 1)* | **Conflicto ARIA/WCAG en los dos gráficos SVG interactivos (`BenchmarkView.tsx` y `HeadlineChart.tsx`).** En `web/src/components/BenchmarkView.tsx:426-431` (Pareto) y `web/src/components/HeadlineChart.tsx:108-114` (gráfico de mancuerna), el elemento `<svg>` declara `role="img"`, pero contiene descendientes interactivos focalizables (`<g role="button" tabIndex={0}>` en `BenchmarkView.tsx:126-135` y `HeadlineChart.tsx:146-201`). En ARIA 1.2, `role="img"` marca a todos sus hijos como presentacionales, ocultando la semántica de esos controles a lectores de pantalla aunque reciban foco de teclado. Además, `ParetoPointMark` declara `role="button"` sin manejador `onClick`/`onKeyDown` (solo hover/focus). **Acción:** sustituir `role="img"` por `role="group"` en ambos `<svg>` interactivos (conservando `aria-labelledby`/`aria-describedby` y `<title>`/`<desc>`), y en `ParetoPointMark` añadir activación por clic/`Enter`/`Space` para fijar el punto o usar un rol no-botón (`role="graphics-symbol"`). |
| **P1-2** | `P1` · `escalar` *(TIPO 2)* | **Tres commits de código sin entrega roja `test(...)` previa, uno sobre ruta protegida (`api/app.py`).** `7ad7389` (`feat(T6.7)`) modifica `src/campaignpilot/api/app.py` (ruta protegida → carril completo) y `tests/api/test_app.py` en un mismo commit; `140d489` (`feat(T6.7)`) añade `--provider openrouter_groq` y `CostLedger` a `scripts/precompute.py` sin `test(T6.7)` previo ni test unitario de esa rama; y `c80d459` (`feat(ui)`) modifica 4 ficheros de producción (`benchmark.ts`, `BenchmarkView.tsx`, `App.tsx`, `App.css`) junto a `benchmark.test.ts` en un único commit. La cobertura funcional final en `test_app.py` y `benchmark.test.ts` es sólida (solo falta cobertura offline para `_build_provider` en `precompute.py`); se escala como incumplimiento procedimental para decidir si se añade el test de `precompute.py` en el ticket de cierre. |

### P2 — Menores, coherencia y mantenimiento

| ID | Tipo | Hallazgo, evidencia y acción |
|---|---|---|
| **P2-1** | `P2` · `aplicable-directo` *(TIPO 1)* | **Aserción AST y docstring obsoletos en `tests/evaluation/test_demo_profile.py:141-160`.** `test_ca2_ast_no_eval_keys_or_bench_provider` declara que *«`demo_profile.py` y `demo_calibrate.py` no referencian claves ni proveedores eval»*, pero desde T6.5c `demo_profile.py:10,91` importa y llama a `canary.build_profile("gpt_oss", environ)` (que lee `EVAL_OPENROUTER_API_KEY` y construye `OpenRouterBenchProvider`). El test solo sigue en verde porque busca 4 literales exactos (`EVAL_ANTHROPIC_API_KEY`, `EVAL_OPENROUTER_API_KEY`, `load_eval_api_key`, `bench_provider`). **Acción:** acotar el docstring y el test AST a garantizar que la ruta gratuita (`build_demo_provider`) nunca referencie claves ni constructores de evaluación (coherente con `test_ca2_rejects_env_with_only_eval_api_keys`). |
| **P2-2** | `P2` · `aplicable-directo` *(TIPO 1)* | **Desfase menor en la cifra de gasto de OpenRouter entre documentos (0,65 $ frente a 0,68 $).** `eval/reports/DEMO_CALIBRATION.md:146,149` desglosa correctamente 0,65 $ de calibración + 0,035 $ de los 8 precalculados de T6.7 = **0,68 $** totales (también en `README.md:116,157`), mientras `docs/phases/FASE_6_ENTREGABLE.md:29` y `MEMORY.md:15` citan solo «0,65 $». **Acción:** alinear el entregable y `MEMORY.md` indicando el desglose completo (0,65 $ calibración + 0,035 $ precalculados = 0,68 $ de un tope de 4 $). |
| **P2-3** | `P2` · `aplicable-directo` *(TIPO 1)* | **Literales fijos en `<summary>` de `BenchmarkView.tsx:564` y rótulo en inglés en `App.tsx:323`.** `BenchmarkView.tsx:564` escribe `test n = 70, frontera n = 30 y 6 declaraciones` como texto fijo en vez de leerlos del objeto parseado (`declarations.length`, `mainRows[0]?.n`, `frontierRows[0]?.n`). En `App.tsx:323`, la etiqueta de barra superior `PAID MEDIA AUDIT` está en inglés en una interfaz en español (`AGENTS.md` §4). **Acción:** calcular los conteos del `<summary>` desde los datos del JSON y valorar traducir o retirar `PAID MEDIA AUDIT`. |
| **P2-4** | `P2` · `escalar` *(TIPO 2)* | **`demo_openrouter_groq` fuera de `DEMO_PROFILES` y de `SPEC.md`.** `SPEC.md:76` solo lista `demo_groq` (vigilado por CA-7 en `test_demo_profile.py`), mientras `demo_openrouter_groq` vive en una rama condicional en `demo_profile.py:61-70`. Como fue un apoyo puntual ya cerrado (Enmienda 3), decidir en 5C (YAGNI) si se documenta en `SPEC.md` o se retira del código vivo una vez terminada la calibración. |

---

## 4. Preguntas de desafío (3)

1. **Ticket de corrección de `P1-1` antes del merge (5D):** Dado que Vercel desplegará la nueva UI automáticamente al fusionar `fase-6-cierre` en `main`, ¿abrimos un ticket acotado para corregir `role="img"` → `role="group"` en `BenchmarkView.tsx` y `HeadlineChart.tsx` junto con `P2-1`, `P2-2` y `P2-3` antes del merge?
2. **Vigencia de `demo_openrouter_groq` y `scripts/precompute.py --provider openrouter_groq` (YAGNI en 5C):** Cerrada la calibración de pago (0,68 $ de 4 $) y sin más gasto aprobado (`MEMORY.md` §2), ¿mantenemos el perfil de pago puntual para trazabilidad histórica (documentándolo en `SPEC.md` y añadiendo un test offline de `_build_provider` en `precompute.py`), o lo retiramos para que ningún script del repositorio pueda volver a invocar OpenRouter de pago por error?
3. **Peso de `video/` y `.claude/skills/` antes del cierre público híbrido:** Esta rama añade más de 20.000 líneas entre `.claude/skills/` (~188 ficheros de skills de Remotion/FFmpeg) y dos proyectos completos de vídeo (`video/campaignpilot` y `video/campaignpilot-remotion`). Al preparar el cierre público híbrido (`AGENTS.md` §5), ¿está previsto conservar ambos proyectos de vídeo en GitHub o dejar solo el reel definitivo de Remotion y retirar `.claude/` completo?
