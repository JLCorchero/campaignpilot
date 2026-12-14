# Auditoría de cierre de la Fase 5 (Neon, medium, sesión limpia)

- **Fecha:** 2026-12-14
- **Rama auditada:** `fase-5-benchmark` frente a `main` (`HEAD`: `e181144`, 91 commits)
- **Alcance:** `AGENTS.md` (§2 y §5, puertas 5A y 5B), `MEMORY.md`, `SPEC.md`, `docs/phases/FASE_5_ENTREGABLE.md`, `ADR-006` (Enmiendas 1–5), `ADR-007`, `eval/reports/{BENCHMARK.md,BENCHMARK_ANEXO.md,benchmark.json}`, `eval/config/freeze_v1.json`, pre-revisiones `docs/phases/audits/T5.*`, `git log main..HEAD`, `git diff main..HEAD`, módulos nuevos/modificados (`sql_agent/`, `system_c/`, `evaluation/`, `llm/providers.py`, `llm/cache.py`, `agent/loop.py`, `agent/prompts.py`, `scripts/`), y ejecución offline de `make check` y `make smoke`.
- **Veredicto:** **APROBADO CON CONDICIONES**

La Fase 5 cumple su definición de terminado (`BENCHMARK.md` reproducible, anexo y JSON estático coherentes, y ADR-007 aceptado), mantiene `test` sin contaminar (las 9 huellas de `eval/config/freeze_v1.json` coinciden al 100 % y las correcciones posteriores a `49c0e36` están acotadas y declaradas), pasa `make check` y `make smoke` en verde y no presenta hallazgos `P0` de seguridad, invariantes ni corrección científica. Quedan **2 hallazgos `P1` (`escalar`)** y **5 hallazgos `P2` (4 `aplicable-directo` y 1 `escalar`/5C)** que conviene cerrar o decidir en 5B/5C antes del merge a `main`.

---

## 1. Verificación del TDD ticket a ticket (`git log main..HEAD`)

De los 22 bloques de código/datos de la fase (`T5.0a1` a `T5.9`), **20 cumplen el ciclo Rojo → Verde** con commit `test(...)` previo y separado:
- **Cumplen:** `T5.0a1` (`9501295`→`ea5aaf4`), `T5.0a2` (`2ff9032`→`eea0360`), `T5.0a3` (`d41adc6`→`4ede5c9`), `T5.0b` (`6069984`→`655faef`), `T5.0c` (`4575a49`→`da68503`), `T5.1` (`6b29327`…`497980e`→`e3b1c8a`), `T5.2` (`afb2dce`, `2a49fd4`→`0ad67e5`), `T5.3` (`523b910`→`73859f5`), `T5.4` (`cb16c04`→`db522d0`), `T5.5a1` (`a474a8c`→`bfeab4f`), `T5.5a2` (`0557b57`→`f629df7`), `T5.5b` (`5aa0a78`, `a11716c`→`bd89c5f`), `T5.5c` (`7542523`→`bf87dea`), `T5.5d` (`957f0c9`→`08564ee`), `T5.5e` (`91f0f82`→`db66376`), `T5.6a` (`a23e4d4`, `85d8961`→`0541aa5`), `T5.6b` (`c70b1c5`→`0cfb0df`), `T5.6c` (`5f10587`, `2f9909d`→`017da94`), `T5.6d` (`f717347`→`49c0e36`), y la entrega principal de `T5.7a` (`18db66f`→`0cebe72`).
- **Excepciones o desvíos detectados:**
  1. **`1666c75` (`fix(T5.7a)`):** añade 2 líneas en `src/campaignpilot/llm/providers.py` (fichero crítico) y 15 líneas de tests en `tests/llm/test_providers.py` en un único commit **sin commit `test(...)` en rojo previo**. Aunque los tests incluyen fronteras negativas cruzadas, los ficheros críticos exigen carril completo (§5). Ver **P1-2**.
  2. **`f249da7` (`fix(T5.8a)`):** añade 31 líneas en `src/campaignpilot/evaluation/report.py` y 55 líneas en `tests/evaluation/test_report.py` en un único commit **sin commit `test(...)` en rojo previo**. Por tamaño y rutas encaja en **carril rápido**, pero no se incrementó el contador en `MEMORY.md` (sigue en `0`). Ver **P1-2**.
  3. **`1748930` (`chore(bench)`):** actualiza 2 constantes de tope de gasto en `src/campaignpilot/evaluation/canary.py` junto con `tests/evaluation/test_canary.py`, `freeze_v1.json` y `ADR-006` tras la recarga de crédito. Aceptable como ajuste operativo de presupuesto, aunque conviene mantenerlo señalado en el registro.
  4. **`6567af6` (`test(T5.9)`):** añade `SPEC.md` (+10), `scripts/smoke.py` (+126) y `tests/evaluation/test_spec_contract_fase5.py` (+73); no toca código bajo `src/`, corresponde al cierre de contrato de 5A.
- **Higiene pública de commits (v2.3.5, desde `de9a974`):** tras `de9a974` no hay ninguna línea `Co-Authored-By` ni menciones a agentes internos (`Hydrogen`, `Neon`); las menciones a `Opus` corresponden al modelo evaluado en el benchmark (`claude-opus-5-5`).

---

## 2. Verificación de la Puerta 5A

| Requisito de 5A (`AGENTS.md` §5) | Estado | Evidencia verificada |
|---|---|---|
| Test de contrato contra `SPEC.md` | **OK** | `tests/evaluation/test_spec_contract_fase5.py` (7 tests) compara herramientas de B, perfiles del benchmark, taxonomía de fallos (`FAILURE_TAGS`), veredictos R1/R2/R3 y `ProviderOutputValidationError` (`kind`) contra `SPEC.md`. |
| `make check` en verde tras el último commit (`e181144`) | **OK** | Ejecutado offline en esta auditoría: `ruff check .` OK, `ruff format --check .` (168 ficheros) OK, `pytest` **1056 passed, 1 xfailed** (`sc_005`, estricto de la Fase 2). |
| `make smoke` en verde tras el último commit (`e181144`) | **OK** | Ejecutado offline: escenarios v0 con pipeline C, capa determinista A, `bucle A`, `bucle B` (`run_sql` + `record_fact`) y `pipeline C` verificados en DuckDB en memoria. |
| `MEMORY.md` apunta a la fase siguiente correcta | **OK (con poda en 5C)** | La línea 14 apunta correctamente al cierre de la Fase 5 y a la **Fase 6**, pero conserva entradas obsoletas de fases previas que deben podarse en 5C (ver **P2-5**). |
| Integridad de `eval/config/freeze_v1.json` | **OK** | 9/9 ficheros coinciden byte a byte con su SHA-256 congelado (`49c0e36`); `git diff --stat 49c0e36..HEAD` confirma que `sql_agent/`, `agent/tools.py`, `metrics.py`, `rules.py`, `detector.yaml` y los escenarios no cambiaron tras congelar. |

---

## 3. Revisión de seguridad, invariantes, robustez y coherencia

- **Seguridad y secretos:** ninguna lectura ni impresión de `.env`; `EVAL_ANTHROPIC_API_KEY` y `EVAL_OPENROUTER_API_KEY` están aisladas en `evaluation/bench_provider.py` y `evaluation/canary.py`, nunca entran en `Settings` ni en el paquete del Space (`scripts/build_space.py:39` elimina `evaluation/`, cubierto por `test_deploy.py` y `test_independence.py`).
- **Aislamiento de DuckDB en B (`sql_agent/engine.py`):** `open_readonly_copy` copia solo `BASE TABLE` de `main` a un `tempfile.TemporaryDirectory` fuera del repo, hace `DETACH` y abre con `read_only=True`, `enable_external_access=False` y `lock_configuration=True`. `validate_select` usa `json_serialize_sql` y rechaza `TABLE_FUNCTION`, esquemas distintos de `main`, catálogos explícitos, multi-sentencia y no-`SELECT`; `run_sql` impone `MAX_ROWS=100` y `TIMEOUT_S=5.0` con `conn.interrupt()`.
- **Invariantes §2:** `record_fact` exige `extra="forbid"`, rechaza valores manuales, `NULL`, `bool` y no finitos, y valida el lote de forma atómica; todas las salidas de herramientas y errores recuperables de validación HTTP 400 se envuelven con `wrap_tool_output` como datos; `stats.py` y `metrics.py` son deterministas con semilla `20261212` y ordenaciones estables.
- **Coherencia `BENCHMARK.md` / `BENCHMARK_ANEXO.md` / `benchmark.json` / `ADR-007`:** las cuatro condiciones `P0` y los `P1` de la pre-revisión `T5.8` quedaron aplicados correctamente (separación de `A-Opus` vs R3 en ADR-007, desglose de redondeo vs error semántico en Haiku B y Opus B, exposición real `2/4` de A con Opus, gasto real `20,62 $`, distorsión por caché de `gpt_oss-test-B-r3`, anexo separado en `BENCHMARK_ANEXO.md` y datos en `benchmark.json`).

---

## 4. Hallazgos (`P0` / `P1` / `P2` × `aplicable-directo` / `escalar`)

### P0 — Bloqueantes
Ninguno.

### P1 — Importantes

#### P1-1 · `make report` conserva por defecto `--md eval/reports/BENCHMARK.md` y sigue pudiendo sobrescribir la narrativa
- **Clasificación:** `P1` · `escalar` (toca `Makefile`, fichero crítico, y/o el valor por defecto de `scripts/bench_report.py` con su test en `test_report.py`).
- **Evidencia:** `Makefile:45-46` invoca `uv run python scripts/bench_report.py --runs $(RUNS)` sin `--md`, y `scripts/bench_report.py:31` fija `default="eval/reports/BENCHMARK.md"`. Aunque `eval/reports/BENCHMARK.md:128` añade una advertencia (*«no lo uses para regenerar este documento»*), el objetivo `make report` sigue destruyendo las 130 líneas de narrativa si se ejecuta sin recordar la advertencia.
- **Acción recomendada:** cambiar `Makefile:45-46` a pasar `--md $(or $(MD_OUT),eval/reports/BENCHMARK_ANEXO.md)` (o cambiar el valor por defecto de `--md` en `scripts/bench_report.py` a `eval/reports/BENCHMARK_ANEXO.md` con su test actualizado), para que el camino seguro sea el predeterminado.

#### P1-2 · Dos commits de corrección (`1666c75` y `f249da7`) sin commit `test(...)` en rojo previo y contador de carriles rápidos sin actualizar
- **Clasificación:** `P1` · `escalar` (proceso TDD; no requiere reescribir historial git, solo registro y cierre en 5C).
- **Evidencia:**
  - `1666c75` (`fix(T5.7a)`) modificó `src/campaignpilot/llm/providers.py` (fichero crítico) y `tests/llm/test_providers.py` en el mismo commit.
  - `f249da7` (`fix(T5.8a)`) modificó `src/campaignpilot/evaluation/report.py` y `tests/evaluation/test_report.py` en el mismo commit (carril rápido), pero `MEMORY.md:13` sigue indicando `Carriles rápidos desde la última auditoría: 0`.
- **Acción recomendada:** dejar constancia en el cierre de fase (5C) y mantener la disciplina de commit `test(...)` previo incluso en ampliaciones de 2 líneas sobre ficheros críticos.

### P2 — Menores

#### P2-1 · Guardia de despliegue desactualizado: `test_deploy.py` solo comprueba el nombre antiguo `EVAL_LLM_API_KEY`
- **Clasificación:** `P2` · `aplicable-directo` (TIPO 1).
- **Evidencia:** `tests/test_deploy.py:98-107` (`test_ca7_clave_de_evaluacion_fuera_del_despliegue`) comprueba únicamente `"EVAL_LLM_API_KEY" not in t`, variable reemplazada en `ADR-006` Enmienda 1 por `EVAL_ANTHROPIC_API_KEY` y `EVAL_OPENROUTER_API_KEY`. No hay fuga real porque `build_space.py:39` elimina `evaluation/` y `test_t50a2` lo verifica, pero la aserción por nombre quedó desfasada.
- **Acción recomendada:** comprobar los tres nombres (`EVAL_LLM_API_KEY`, `EVAL_ANTHROPIC_API_KEY`, `EVAL_OPENROUTER_API_KEY`) en `test_ca7_clave_de_evaluacion_fuera_del_despliegue`.

#### P2-2 · `merge_runs()` en `report.py` no valida que las ejecuciones fusionadas compartan `model` y `set_sha256`
- **Clasificación:** `P2` · `aplicable-directo` (TIPO 1).
- **Evidencia:** `src/campaignpilot/evaluation/report.py:253-274` agrupa por `(run.profile, run.set_name, run.subset or "")` y sobrescribe `scores` conservando `previous.model` y `previous.set_sha256` sin comprobar que `run.model == previous.model` ni `run.set_sha256 == previous.set_sha256`.
- **Acción recomendada:** lanzar `ReportError` si al fusionar dos ejecuciones con la misma clave difieren `model` o `set_sha256`, con su test negativo en `tests/evaluation/test_report.py`.

#### P2-3 · `_sanitize_validation_detail` no redacta claves con prefijo `gsk_` de Groq
- **Clasificación:** `P2` · `aplicable-directo` (TIPO 1, aunque `llm/providers.py` es fichero crítico: conviene tratarlo en ticket acotado o posponerlo en 5C si se aplica YAGNI).
- **Evidencia:** `src/campaignpilot/llm/providers.py:397,447` redacta `sk-[A-Za-z0-9_-]*`, URLs y `bearer`, pero no `gsk_[A-Za-z0-9_-]*` (formato de claves de Groq).
- **Acción recomendada:** ampliar `_SK_KEY_RE` (o añadir `_GSK_KEY_RE`) para redactar también `gsk_[A-Za-z0-9_-]*`.

#### P2-4 · Docstrings residuales `"Stub del proveedor..."` en `evaluation/bench_provider.py`
- **Clasificación:** `P2` · `aplicable-directo` (TIPO 1).
- **Evidencia:** `src/campaignpilot/evaluation/bench_provider.py:16` y `:71` describen `OpenRouterBenchProvider` y `AnthropicBenchProvider` como `"Stub del proveedor de evaluación..."`, texto heredado de la entrega en rojo.
- **Acción recomendada:** sustituir `"Stub del proveedor..."` por `"Proveedor de evaluación..."`.

#### P2-5 · Entradas obsoletas en `MEMORY.md` pendientes de poda en 5C
- **Clasificación:** `P2` · `escalar` (ruta protegida; corresponde al paso 5C del Orquestador).
- **Evidencia:** `MEMORY.md` mantiene `Última actualización: 2026-12-12` (línea 8), protocolo `v2.3.3` (línea 17; `AGENTS.md` ya es `v2.3.5`), «excepción de pago… pendiente de aprobar» (línea 20), `GPT-6 Luna` (línea 43), diferidos a la Fase 5 ya atendidos o reclasificados (líneas 45–48) y la lista de comandos sin `make eval`, `make bench`, `make report`, `make space` ni `make check-ui` (línea 51).
- **Acción recomendada:** podar y actualizar `MEMORY.md` en 5C dejando solo el estado vivo hacia la Fase 6.

---

## 5. Preguntas de desafío para el Orquestador y el usuario

1. **¿Qué hacemos con `make report` antes de cerrar la Fase 5?** Si un revisor externo del portfolio sigue `Makefile` y corre `make report RUNS=...`, sobrescribirá `eval/reports/BENCHMARK.md` pese a la nota de la línea 128. ¿Merece un ticket mínimo ahora para apuntar `make report` a `BENCHMARK_ANEXO.md` o se aplaza a la Fase 6?
2. **En `tests/test_independence.py` (diferido de la Fase 2 en `MEMORY.md:45`), `scripts/` solo inspecciona los 3 scripts de runtime (`smoke.py`, `precompute.py`, `build_space.py`) y no `calibrate_detector.py` ni `bench_*.py`.** ¿Es suficiente esa frontera (porque `bench_*.py` sí usa `scenarios.materialize`) o conviene fijar explícitamente en `test_independence.py` que ningún script de evaluación importe `campaignpilot.generator` directamente?
3. **Al regenerar los 8 precalculados de la demo en la Fase 6 con el nuevo prompt de A (y tras corregir la deuda de `healthy`/`literal_digit` en `gpt-oss-120b`), el código de la demo divergiría del `commit` congelado del benchmark (`49c0e36`).** ¿Se va a etiquetar en git el commit de cierre del benchmark (p. ej. un tag `bench-v1`) o se documentará en el README de la Fase 6 la separación entre la versión congelada del benchmark y la versión de la demo?
