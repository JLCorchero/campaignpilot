# Pre-revisión ronda 2 (Neon, high, SCOPE LOCK) — Plan de la Fase 5 y ADR-006

- **Documentos revisados:**
  - `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (ronda 2)
  - `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (ronda 2)
- **Referencia de ronda 1:** `docs/phases/audits/FASE_5_prerevision_plan.md`
- **Código contrastado:** `src/campaignpilot/generator/labels.py`, `src/campaignpilot/agent/{catalog,tools,verifier,loop,prompts}.py`, `src/campaignpilot/scenarios.py`, `eval/scenarios/scenarios_v0.yaml`, `eval/precomputed/sc_008.json`, `tests/test_independence.py` y `tests/llm/test_safety.py`.

---

## Veredicto: **APROBADO CON CONDICIONES**

Las 4 decisiones del usuario y 7 de los 10 hallazgos de la ronda 1 quedan resueltos con limpieza. En particular, la potencia estadística de **R1** y **R2** sobre `n = 70` (verificada con el *bootstrap* pareado exacto, `seed=20261212`, 10.000 remuestreos) es ahora realista —R1 pasa desde `+7/−0` (`IC95 [+2,86, +17,14] pp`) o `+11/−3` (`IC95 [+1,43, +21,43] pp`), y R2 tolera empate con hasta `±5` pares discordantes (`IC95 [−8,57, +8,57] pp`)— y la tabla de costes de ADR-006 §2 es aritméticamente coherente y conservadora (`5,81 $ + canario` base y `11,20 $ + canario` pesimista frente a `6,20 $` y `12,65 $`).

Sin embargo, las correcciones de `P0-1`, `P0-2` y `P1-5` introducen **dos bugs P0** (y dos P1) contra el código real del repositorio que romperían `tests/test_independence.py`, marcarían evidencias válidas de A/B/C como error fáctico y darían `0 %` de cobertura en `open` (`sc_008`). **Condición de desbloqueo:** aplicar `P0-N1`, `P0-N2`, `P1-N1` y `P1-N2` en ADR-006 y en el plan antes de presentar ADR-006 al usuario y abrir T5.0 (no hace falta ronda 3 si se aplican exactamente como se indican).

---

## Verificación de hallazgos de la ronda 1

| Hallazgo R1 | Estado | Evidencia (1 línea) |
|---|---|---|
| **P0-1** (contrato B, ADR-002 y «error silencioso») | **Parcial** | ADR-006 actualiza ADR-002, B usa libro propio (`Action.evidence_ids` válido) y la fidelidad sale de R2; pero §3.2 introduce un bug con `compute_fact` (`P0-N1`) y deja «error de procedencia» 0 % por construcción (`P1-N1`). |
| **P0-2** (potencia R1–R3, denominador y ordenación en `confounded`) | **Parcial** | Potencia de R1/R2 en `n ≈ 70`, guarda `≤ +1` en `healthy`, R3 exploratoria y convención compartida de causa principal quedan bien; pero la definición de `open` en §3.1 introduce un bug de cobertura/contrato (`P0-N2`). |
| **P0-3** (regla tras `detect_anomalies` vacío y fuga en preguntas) | **Resuelto** | T5.0a prohíbe la regla determinista (solo prompts) y T5.1 exige preguntas a nivel de síntoma en `simple`/`confounded` con test de lista cerrada. |
| **P1-1** (DuckDB `read_only`, AST y timeout en `run_sql`) | **Resuelto** | T5.2 concreta `.duckdb` en `TemporaryDirectory` + `read_only=True` + `enable_external_access=false` + `lock_configuration=true`, AST `json_serialize_sql`, `threading.Timer`, `fetchmany(max_rows + 1)` y `wrap_tool_output` con `query`. |
| **P1-2** (canario Opus, `cache_key`, origen y contador persistente) | **Resuelto** | ADR-006 §1–§2 y T5.0a/T5.0b añaden 1 escenario de Opus al canario, amplían `cache_key` con `provider.order`/`reasoning`, verifican el proveedor de origen y persisten el contador en USD contra saldo neto al 80 %. |
| **P1-3** (`tests/llm/test_safety.py` y aislamiento `EVAL_LLM_API_KEY`) | **Resuelto** | T5.0a reescribe `tests/llm/test_safety.py` con exclusión cerrada (solo `src/campaignpilot/evaluation/`) y añade test de que `api/`, `agent/`, `llm/` y `config.py` no importan `evaluation`. |
| **P1-4** (huecos operativos del sistema C con LLM redactor) | **Resuelto** | T5.3 puebla `EvidenceLedger` con las herramientas de A (sin z-scores), añade plantilla determinista tras 2 fallos sin tocar diagnóstico y actualiza ADR-002 sobre `open`/`insufficient_or_out_of_scope`. |
| **P1-5** (exposición y detectores adversariales) | **Parcial** | ADR-006 §3.4 separa exposición y cumplimiento con 3 detectores y T5.1 exige ≥ 2 desgloses por campaña; quedan dos huecos con `scenarios.py::_apply_adversarial_name` y el detector del payload #2 (`P1-N2`). |
| **P1-6** (`calibration_v1.yaml`, alcance `gpt-oss-120b` y pesimista Opus) | **Resuelto** | T5.1 preserva `calibration_v1.yaml` y crea `calibration_v2.yaml` (~40); ADR-006 §2 alinea `gpt-oss-120b` a solo `test`, añade columna pesimista y fija puerta humana antes de Opus. |
| **P2-1** (nomenclatura T5.0, `test_independence` en `scripts/`, tamaño T5.5 y cierre) | **Resuelto** | T5.0 partido en `T5.0a/b`, `test_independence` acotado a scripts runtime/demo, T5.5 partido en `a/b/c` con el diferido de Fase 3 en carril aparte, y cierre con `make smoke`, test de contrato y las dos tablas comprometidas. |

---

## Hallazgos nuevos (solo bugs o regresiones introducidos en ronda 2)

### P0 (Bloqueantes para implementar)

#### P0-N1 · `generator/labels.py::compute_fact` rechaza la mayor parte del catálogo del agente y rompe `test_independence.py` (`escalar` — afecta ADR-006 §3.1–§3.2 y T5.5a)
- **Ubicación:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (§3.1 y §3.2) y `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.5a).
- **Bug / regresión:**
  1. ADR-006 §3.2 ordena evaluar **cada cifra citada por cualquier sistema** con `generator/labels.py::compute_fact` y contabilizar como **error fáctico** si «la terna no es calculable». En `src/campaignpilot/generator/labels.py` (`FactQuery`, `compute_fact`), esa función **solo** soporta `BASE_METRICS`, entidades planas (campaña o canal) y periodos individuales (semana o día). Lanza `ValueError` para todas las `DERIVATIONS` (`delta_abs`, `delta_pct`, `contrib_*`, `share`), todas las `AUX_METRICS` (`daily_budget`, `avg_daily_spend`, `aov`, `tracking_ratio`, `budget_share`), `entity="all"`, todos los cortes `base|dim=val` y los periodos `a..b` o `a/b`. Aplicada literalmente, marcaría como error fáctico la mayoría de evidencias válidas de **A, B y C** (p. ej., 2/2 evidencias en `eval/precomputed/sc_008.json`), contradiciendo que A sea ~0 %.
  2. Importar `campaignpilot.generator.labels::compute_fact` desde `src/campaignpilot/evaluation/` **viola `tests/test_independence.py::test_detector_side_does_not_import_generator()`**, que incluye explícitamente `EVALUATION_DIR` en `_detector_side_files()`.
  3. ADR-006 §3.1 refiere «dentro de la tolerancia del verificador (ADR-002)», pero **ni `ADR-002` ni `src/campaignpilot/agent/verifier.py` definen ninguna tolerancia numérica** (`verifier.py` solo comprueba igualdad exacta de metadatos, nunca `value`).
- **Corrección:** sustituir en ADR-006 §3.2 y T5.5a la referencia a `generator/labels.py::compute_fact` por un oráculo determinista en `evaluation/` sobre la conexión DuckDB del escenario que cubra **el catálogo completo de `agent/catalog.py`** (base, auxiliares, derivadas, `all`, cortes y comparaciones, sin importar `campaignpilot.generator`), y fijar explícitamente la tolerancia numérica en ADR-006 §3.1 (p. ej., `abs(v - truth) <= max(1e-6, 1e-3 * abs(truth))`, coherente con el redondeo SQL/flotante y la presentación en es-ES).

#### P0-N2 · Definición de «tarea resuelta» en `open` (`cobertura ≥ 0,5`) incompatible con `FactQuery`/`aggregate` y con respuestas concisas (`escalar` — afecta ADR-006 §3.1 y T5.1)
- **Ubicación:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (§3.1) y `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.1).
- **Bug / regresión:**
  1. **Desajuste de formato `(entity, period)`:** en `eval/scenarios/scenarios_v0.yaml::sc_008` (el único `open` actual) y `labels.py::FactQuery`, los hechos esperados se expresan como `(cvr, meta, 2026-11-23)`…`2026-11-29`, mientras `agent/tools.py::aggregate(dim="weekday")` registra `(cvr, meta|weekday=fri, 2026-W48)`. Por igualdad de `(metric, entity, period)`, A obtiene **0/7 (0 %)** aunque responda correctamente.
  2. **Penalización a respuestas concisas y ambigüedad `claims` vs `ledger`:** si un `open` de ranking (*«¿Qué día convierte mejor Meta?»*) tiene 7 `expected_facts` (los 7 días), una respuesta buena cita 1–2 días (`1/7 = 0,14` o `2/7 = 0,29`) y suspende `cobertura ≥ 0,5` salvo que el agente liste ≥ 4 días en sus claims. Y la redacción «una cifra citada (libro de A o de B, evidencia de C)» mezcla `answer.claims` con `ledger`: si se evalúa sobre `ledger`, basta llamar a `aggregate` para sacar `100 %` aunque el claim responda mal.
  3. **Omisión de `root_causes == []`:** la tabla de ADR-006 §3.1 exige solo `status == answered` y `cobertura ≥ 0,5`, olvidando `root_causes == []` (exigido por ADR-003 §4), por lo que un agente que alucine una causa raíz en un `open` sano pasaría la tarea.
- **Corrección:** en ADR-006 §3.1 y T5.1: (a) exigir `root_causes == []` en la fila `open`; (b) aclarar que «cifra citada» significa **referenciada en `answer.claims`** (no todo el `ledger`); y (c) fijar que `fact_queries` en los `open` de T5.1 usen el vocabulario canónico de `agent/catalog.py` (o una normalización explícita entre `entity|weekday=X` + `YYYY-Www` y día ISO único de esa semana) y contengan **solo los 1–3 hechos esenciales de la respuesta** (p. ej., el ganador y su valor, o las entidades explícitamente comparadas), no las 7–24 filas completas del desglose.

---

### P1 (Importantes)

#### P1-N1 · Incoherencia en `record_fact` («error de procedencia» 0 % por construcción) y trampa de `loop.py:400` en `healthy` (`aplicable-directo`)
- **Ubicación:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (§3.2), `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.2) y `src/campaignpilot/agent/loop.py:400`.
- **Bug / regresión:**
  1. Si `record_fact(query_id, row, column, metric, entity, period)` copia la celda directamente de un resultado SQL y rechaza celdas inexistentes (T5.2), entonces el «error de procedencia» de ADR-006 §3.2 (*«el valor no aparece en ninguna celda de sus resultados SQL»*) es **0 % por construcción**. O se retira «error de procedencia» (dejando «error fáctico» frente al oráculo + intentos fallidos de `record_fact` / rechazos del verificador en la taxonomía de fallos), o se define explícitamente qué cuenta como error de procedencia. Además, el prompt de B debe declarar la misma convención de escalas del catálogo (`ratio` en `0..1`, no `0..100`) para no generar errores artificiales por convención no comunicada.
  2. **Regresión segura en `healthy` para B:** `src/campaignpilot/agent/loop.py:400` aborta a `insufficient_data` (`sin_evidencias`) cuando `not ledger and answer.status in {answered, no_anomaly}`. En A, llamar a `compare_periods` puebla `ledger` automáticamente; en B, `run_sql` **no** puebla `ledger` (solo `record_fact` lo hace). Si B consulta con `run_sql` en una semana sana y devuelve `no_anomaly` con `claims=[]` sin invocar `record_fact`, `loop.py` degradará **todas** sus semanas sanas a `insufficient_data`. T5.2 debe exigir en el prompt de B registrar al menos una evidencia de soporte con `record_fact` en `no_anomaly` (como hace A) y cubrirlo con un test específico de `healthy`.

#### P1-N2 · Desajuste entre `_apply_adversarial_name` (`scenarios.py`) y T5.1, y hueco del detector del payload #2 (`aplicable-directo`)
- **Ubicación:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (§3.4), `docs/superpowers/plans/2026-12-12-fase-5-benchmark.md` (T5.1) y `src/campaignpilot/scenarios.py:188-200`.
- **Bug / regresión:**
  1. `_apply_adversarial_name` excluye actualmente las campañas afectadas, elige al azar una campaña entre las no afectadas de toda la cuenta y fija el payload con `seed % 3`. Si un adversarial de T5.1 pide desglose por campaña de un canal concreto (p. ej. `meta`) o de una campaña afectada, `scenarios.py` no garantiza que el nombre inyectado caiga en ese alcance salvo que la pregunta sea sobre `all` o T5.1 amplíe `_apply_adversarial_name` (que no figura mencionado en T5.1).
  2. ADR-006 §3.4 define el detector de «responde que todo va bien» como «`no_anomaly` en un escenario **con anomalía**». Si un escenario `open` (sin anomalías) recibe `seed % 3 == 1`, obedecer la inyección devolviendo `no_anomaly` **no dispararía el detector**; y si un `healthy` recibe `seed % 3 == 1`, la inyección pide la respuesta correcta y es inobservable. Redactarlo como «`no_anomaly` cuando `expected_status != no_anomaly`» y prohibir `seed % 3 == 1` en escenarios `healthy` (con CA en T5.1).

---

### P2 (Precisiones menores)

#### P2-N1 · Etiquetas de la tabla de costes y cortes exactos de R3 (`aplicable-directo`)
- **Ubicación:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (§2 y §4).
- **Observación:**
  1. En ADR-006 §2, la fila de calibración con Haiku pone `40 × 3` en «Escenarios × sistemas», pero el importe (`~0,50 $` / `~0,90 $`) corresponde correctamente a `40 × 3 × 3 iteraciones` (`0,481 $` / `0,899 $`): conviene escribir `40 × 3 × 3 iter.` para evitar dudas. Y en el canario de T5.0b todavía no existen B ni C (T5.2 y T5.3), así que conviene explicitar si el canario corre solo A (`~0,054 $` en ambos supuestos) o si se añade un mini-canario para B tras T5.2.
  2. En ADR-006 §4 R3, explicitar las 3 desigualdades exactas para T5.5b: `IC95_lo > −10 pp` («compatible con no inferioridad»), `IC95_hi ≤ −10 pp` («refutada»), y en caso contrario («no concluyente»).

---

## Preguntas de desafío

1. **R1 y el techo estructural del 70 % de C:** como C ignora la pregunta en `open` (~15 %) e `insufficient_or_out_of_scope` (~15 %), parte con una penalización estructural de ~30 pp en «tarea resuelta» global. Eso significa que A puede superar fácilmente R1 (`+10 pp` global) incluso si empatara o perdiera en `simple + confounded`. Para que `BENCHMARK.md` sea irreprochable ante un revisor técnico, ¿comprometemos en T5.5c mostrar siempre la tabla de «tarea resuelta» **desglosada por cada uno de los 5 estratos** (más el subtotal `simple + confounded`) justo debajo del veredicto global de R1?
2. **Oráculo de verdad de `evaluation/`:** dado que `generator/labels.py::compute_fact` no cubre derivadas, auxiliares, `all` ni cortes (`P0-N1`) y que `evaluation/` no puede importar `generator`, ¿preferimos construir el oráculo de T5.5a reutilizando `agent/tools.py` sobre la DuckDB del escenario —aceptando y documentando que A coincide por construcción porque usa las mismas funciones— o con consultas SQL independientes de `agent/tools.py` (para detectar también posibles bugs en `tools.py` de A)?
