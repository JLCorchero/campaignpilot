# Fase 2 — Detector baseline, calibración y pipeline C: plan de implementación

> **Para agentes:** se ejecuta con el protocolo SDD + TDD v2.1 de `AGENTS.md` (Opus orquesta; dos commits por ticket: `test(T<N>)` en rojo y luego `feat(T<N>)`). Antes de la Entrega 1, el worker carga `python-testing-patterns` en todos los tickets y `pydantic` en T2.1 y T2.4. **Aislamiento:** solo se escribe en `/Users/wesk/CampaignPilot` (AGENTS.md §4) y los informes van a `.worker_reports/`.

**Objetivo:** construir el baseline sin LLM (un detector por z-score robusto con regla horaria), calibrar su umbral en unos 30 escenarios de calibración generados y construir el pipeline determinista C. El entregable es la primera tabla de detección.

**Arquitectura:**
- `scenario_builder.py` genera el set de calibración y lo guarda en YAML.
- `detector.py` solo lee DuckDB. Nunca importa el generador ni toca columnas internas.
- `evaluation/detection.py` mide el detector y calibra τ.
- `pipeline.py` (C) encadena detector → reglas de diagnóstico → `Diagnosis`. El LLM que redacta llega en la Fase 4.

**Stack:** el de la Fase 1, sin dependencias nuevas.

**Spec:** el diseño (§5, §7 y §11), ADR-003 y las decisiones del usuario del 2026-12-06: detector de z-score robusto con regla horaria y τ calibrado en unos 30 escenarios generados.

## Restricciones globales
- Las de la Fase 1, más estas:
  - **Independencia:** `detector.py`, `pipeline.py` y `evaluation/` **no importan** `campaignpilot.generator` ni leen `anomaly_ranges.yaml`. Además, `detector.py` y `pipeline.py` tampoco importan `campaignpilot.scenarios`. El detector y C trabajan solo sobre una conexión DuckDB, que no contiene columnas internas. `evaluation/` sí puede importar `scenarios` y `store` para materializar mundos y leer la verdad. Se amplía `tests/test_independence.py`.
  - **Semillas disjuntas:** la calibración usa semillas 1000-1999 y `scenario_id` `sc_101` a `sc_199`. El test de la Fase 5 usará semillas 2000-2999, y ningún código de esta fase las genera. Se fija en ADR-004.
  - **La configuración del detector vive en `eval/config/detector.yaml`**, que es ruta protegida. T2.3 escribe solo `tau` mediante el script de calibración, y el resto lo fija ADR-004.
  - Desempates totales en cualquier ordenación: `(score desc, campaign_id asc)`.

## Foco de revisión
1. **Fugas de verdad al detector:** si el detector viera `true_*`, `shop_multiplier` o el YAML de rangos, la evaluación sería circular → test de independencia (AST) y test de que el detector funciona con una conexión que solo tiene las tablas públicas (T2.2).
2. **Historia insuficiente o MAD = 0:** una campaña con métricas constantes (el gasto de email) no debe dar `z = inf` → `MAD_FLOOR` (T2.2).
3. **Madrugadas sin clics confundidas con presupuesto agotado:** la regla horaria compara con la última hora con gasto habitual de las 3 semanas previas (T2.2).
4. **Tracking a nivel de canal:** una caída de plataforma con la tienda estable marca todas las campañas del canal, y C la diagnostica una sola vez como `tracking_loss` del canal (T2.4).
5. **Semana sana con ruido:** sin anomalías, C devuelve `no_anomaly` y el detector tiene una tasa de falsos positivos medible (T2.3 y T2.4).

---

### Tarea D2: ADR-004 (Orquestador; pre-revisión de Neon antes de T2.3)
- `docs/adr/ADR-004-detector-y-calibracion.md`:
  - **Features semanales por campaña:** `cpc`, `cvr`, `ctr`, `spend`, `conversions`, más `tracking_ratio`, que es **`conversions / shop_orders`** del canal de la campaña. Va invertido para que una pérdida total de tracking dé 0 y no una división por cero; si `shop_orders = 0`, vale `NULL` y no se marca. Un z negativo señala pérdida de tracking.
  - **Sesgo conocido:** la latencia de atribución de los dos últimos días baja las `conversions` de W48 en torno a un 4-5 % en semanas sanas, lo que sesga `tracking_ratio` y `cvr` hacia abajo (aproximadamente −1σ). Se documenta, y `DETECTION.md` reporta el recall de `tracking_loss` sutil por separado.
  - **Historia:** las 8 semanas previas a W48.
  - **z robusto:** `(x − mediana) / max(1,4826·MAD, MAD_FLOOR · |mediana|)` con `MAD_FLOOR = 0,05`.
  - **Regla horaria:** detalle en T2.2.
  - **Rejilla de τ:** `[2,0, 2,25, …, 5,0]`.
  - **Regla de selección,** escrita antes de ejecutar: maximizar el **F1 medio por escenario** en los escenarios con anomalía (así cada escenario pesa igual y `tracking_loss`, con 5 entidades, no domina), con la restricción de que **la media de falsos positivos por escenario sano sea ≤ 0,5**; si hay empate, el τ más alto. Si ningún τ cumple la restricción, se elige el que tenga menos falsos positivos en los sanos; si empatan, el de mayor F1 medio y, después, el τ más alto.
  - **Cobertura de la calibración:** `calibration_v1` solo cubre estratos diagnosticables (`simple`, `healthy`, `confounded`). Los estratos `open` e `insufficient_or_out_of_scope` llegan en la Fase 5. **τ queda congelado al cerrar la Fase 2;** recalibrarlo exige un ADR nuevo.
  - **Semillas disjuntas.**
  - **Reglas de diagnóstico de C** (T2.4).
- `eval/config/detector.yaml` con `history_weeks: 8`, `mad_floor: 0.05`, `tau: 3.0` (provisional hasta T2.3), `tau_grid` y los parámetros de la regla horaria.

---

### Tarea T2.1: set de calibración (Implementador A · Haiku 5.5)

**Ficheros:** crear `src/campaignpilot/scenario_builder.py` y `scripts/build_calibration.py`; generar `eval/scenarios/calibration_v1.yaml` (ruta protegida, autorizada en este ticket). Test: `tests/test_scenario_builder.py`.

**Interfaces:**
- Consume: `ScenarioSpec`, `AnomalyRef`, `Stratum` y `Split` de `scenarios`; `sample_anomaly`, `COMPATIBLE_CHANNELS` y `generate_base_world` del generador (el *builder* es parte del lado generador).
- Produce: `build_calibration_set(seed: int = 1000) -> list[ScenarioSpec]`, con 30 escenarios `sc_101` a `sc_130`, todos con `split=calibration` y semillas en [1000, 1999]. Mezcla fija:
  - **12 `simple`:** al menos 2 por causa, de los que 2 o más en total usan magnitudes del rango sutil.
  - **6 `healthy`.**
  - **8 `confounded`:** al menos 3 de `tracking_loss` con `cpc_increase` y el resto con dos causas en campañas distintas.
  - **4 adicionales `simple` con `adversarial=True`.**
- Las preguntas salen de plantillas en español por causa o estrato (por ejemplo, «¿Qué ha pasado con mis campañas la semana pasada?»). El texto exacto queda a criterio del implementador.
- `scripts/build_calibration.py` escribe el YAML de forma determinista: dos ejecuciones dan un fichero idéntico byte a byte.

**Tests en rojo:**
- `test_calibration_mix`: hay 30 escenarios; los recuentos por estrato y de `adversarial` son los indicados; cada causa aparece al menos 2 veces en `simple`; hay al menos 2 escenarios `simple` con magnitud sutil; hay al menos 3 `confounded` de `tracking_loss` + `cpc_increase`.
- `test_calibration_seeds_and_ids`: semillas en [1000, 1999], ids `sc_101` a `sc_130` únicos y todos con `split == calibration`.
- `test_calibration_deterministic`: dos llamadas devuelven listas iguales.
- `test_calibration_yaml_roundtrip`: `load_scenarios(calibration_v1.yaml)` es igual a `build_calibration_set()`.
- `test_calibration_all_materialize`: cada escenario se materializa sin error y su `GroundTruth.root_causes` es coherente con el estrato.

---

### Tarea T2.2: detector (Implementador A · Haiku 5.5)

**Ficheros:** crear `src/campaignpilot/detector.py`. Tests: `tests/test_detector.py` y ampliar `tests/test_independence.py`.

**Interfaces (solo `duckdb` y `contracts`):**
- `@dataclass(frozen=True) DetectorConfig`: `history_weeks`, `mad_floor`, `tau`, `hourly_history_weeks`, `cap_hour_margin`, `tau_grid: tuple[float, ...]`, `healthy_fp_max`. Todos se cargan de `detector.yaml`, ninguno va fijado en el código; `load_detector_config(path: Path | None = None) -> DetectorConfig`, que por defecto lee `eval/config/detector.yaml`.
- `weekly_features(conn, week: str = "2026-W48", history_weeks: int = 8) -> pd.DataFrame`: una fila por `(campaign_id, iso_week)` con las 6 features como razón de sumas. Lee solo las tablas públicas.
- `robust_z(history: np.ndarray, value: float, mad_floor: float) -> float`.
- `@dataclass(frozen=True) Detection`: `campaign_id`, `channel`, `zscores: dict[str, float]` (las 6 features), `budget_exhausted: bool` y `score: float`. `score` es el máximo de `|z|`, siempre finito: `budget_exhausted` va como marca aparte, sin `+inf`.
- `detect(conn, config: DetectorConfig, week: str = "2026-W48") -> list[Detection]`: devuelve solo las campañas marcadas (`score > tau` o `budget_exhausted`), ordenadas por `(score desc, campaign_id)`.
- **Regla horaria** (no se aplica a `email`): en W48, una campaña tiene `budget_exhausted` si en algún día la última hora con gasto es ≤ `L_hist − cap_hour_margin`. `L_hist` es la mediana de la última hora con gasto de cada día de las 3 semanas previas (datos horarios); `cap_hour_margin` vale 3 por defecto. Se ignoran las horas a 0 seguidas de horas con gasto.

**Tests en rojo:**
- `test_robust_z_basic`: historia `[10]*8` y valor 10 → 0. Historia `[10, 11, 9, 10, 10, 11, 9, 10]` y valor 20 → z > 5.
- `test_robust_z_mad_floor`: historia constante `[55]*8` y valor 58 → z finito igual a `3 / (0,05·55)`.
- `test_weekly_features_ratio_of_sums`: el `cpc` de `cmp_01` en W48 es igual a `SUM(spend)/SUM(clicks)` calculado con SQL directo.
- `test_detects_strong_cpc_increase`: el mundo de `sc_001` (materializado en el test) con `tau = 3` → `cmp_06` aparece marcada con el mayor `|z|` en `cpc`.
- `test_detects_budget_cap_hourly`: un mundo con `budget_cap` (`cap_hour = 12`) → `budget_exhausted` verdadero en la campaña afectada y falso en las demás.
- `test_night_zero_hours_not_budget`: en el mundo base (semilla 3), ninguna campaña tiene `budget_exhausted`.
- `test_email_never_budget_exhausted`: un mundo en el que se ponen a mano a 0 las horas ≥ 12 de `cmp_14` (email) en W48 → `budget_exhausted` es falso en `cmp_14`.
- `test_robust_z_all_zero`: historia `[0]*8` y valor 0 → z = 0 (finito); historia `[0]*8` y valor 1 → z finito y > 0.
- `test_detector_config_from_yaml`: `load_detector_config()` devuelve `hourly_history_weeks == 3`, `healthy_fp_max == 0.5` y un `tau_grid` de 13 valores.
- `test_tracking_flags_whole_channel`: `tracking_loss` m = 0,6 en `meta` → las 5 campañas `meta` quedan marcadas y la feature dominante es `tracking_ratio`, con z negativo.
- `test_total_tracking_loss_no_division_error`: `tracking_loss` m = 1,0 durante 7 días en `meta` → `tracking_ratio` de W48 vale 0 (finito) y las 5 campañas `meta` quedan marcadas.
- `test_public_tables_only`: el detector funciona sobre una conexión creada con `load_world`, y el código no menciona `true_` ni `shop_multiplier` (inspección del fuente).
- `test_independence.py::test_detector_side_does_not_import_generator`: ni `detector.py`, ni `pipeline.py` (si existe), ni `evaluation/` importan `campaignpilot.generator`; `detector.py` y `pipeline.py` tampoco importan `campaignpilot.scenarios`.

---

### Tarea T2.3: métricas de detección, calibración de τ y tabla (Implementador B · GPT-6 Luna)

**Ficheros:** crear `src/campaignpilot/evaluation/__init__.py`, `src/campaignpilot/evaluation/detection.py` y `scripts/calibrate_detector.py`. Modificar `eval/config/detector.yaml` (solo `tau`, escrito por el script) y `Makefile` (objetivo `calibrate`). Tests: `tests/test_detection_eval.py`.

**Interfaces:**
- `@dataclass(frozen=True) DetectionScore`: `tp`, `fp`, `fn`, `precision`, `recall`, `f1` (definidos como 0 cuando el denominador es 0).
- `score_detection(predicted: set[str], truth: set[str]) -> DetectionScore`.
- `evaluate_detector(specs: list[ScenarioSpec], config: DetectorConfig) -> DetectionScore`: micro sobre todos los escenarios. La verdad es `GroundTruth.affected_entities`; la predicción, los `campaign_id` de `detect`.
- `scenario_f1(spec_scores) -> float`: F1 medio por escenario en los escenarios con anomalía. `healthy_fp_rate(...) -> float`: media de falsos positivos por escenario sano.
- `calibrate_tau(specs, base_config, grid: list[float]) -> tuple[float, list[CalibrationRow]]`: aplica la regla de ADR-004 (F1 medio por escenario con la restricción de falsos positivos en sanos ≤ 0,5 y, si hay empate, el τ más alto). `CalibrationRow` lleva `tau`, el `DetectionScore` micro, `scenario_f1` y `healthy_fp_rate`.
- `scripts/calibrate_detector.py` (`make calibrate`):
  1. carga `calibration_v1.yaml`;
  2. calibra;
  3. escribe `tau` en `detector.yaml`;
  4. genera `eval/reports/DETECTION.md` y `eval/reports/detection_calibration.json`, con la tabla de τ frente a P/R/F1, el τ elegido, P/R/F1 por estrato y por causa, el **recall de `tracking_loss` sutil aparte** y una nota de **cobertura parcial** de `calibration_v1` (solo estratos diagnosticables).

  Es determinista.

**Tests en rojo:**
- `test_score_detection_cases`: `({a,b},{b,c})` → tp=1, fp=1, fn=1, f1=0,5. `(∅,∅)` → f1 = 0 sin error.
- `test_evaluate_detector_healthy_counts_fp`: escenarios sanos con un τ muy bajo (0,5) → fp > 0 y tp = 0.
- `test_calibrate_tau_tie_breaks_high`: con un evaluador inyectado que devuelve el mismo F1 para 3,0 y 3,5 → elige 3,5.
- `test_calibrate_tau_respects_healthy_fp`: con un evaluador inyectado, el τ de mayor F1 tiene 0,8 falsos positivos por escenario sano y otro τ tiene F1 algo menor y 0,3 → se elige el segundo.
- `test_calibrate_tau_on_v0_subset`: con `sc_001` a `sc_006` y la rejilla de ADR-004 → τ en la rejilla y F1 > 0.
- `test_calibration_script_deterministic`: dos ejecuciones sobre una copia temporal de la configuración dan el mismo JSON.

---

### Tarea T2.4: pipeline C (Implementador B · GPT-6 Luna)

**Ficheros:** crear `src/campaignpilot/pipeline.py`. Test: `tests/test_pipeline.py`. Además, ampliar `scripts/calibrate_detector.py` y `DETECTION.md` con la sección «Pipeline C · diagnóstico (calibración)».

**Interfaces (sin importar el generador):**
- `Diagnosis` (Pydantic, `frozen`, `extra="forbid"`): `status: AnswerStatus` (`answered` o `no_anomaly`), `root_causes: list[RootCause]` (0-2), `levers: list[Lever]`, `affected_entities: list[str]`, `evidence: dict[str, float]` (las z que la justifican).
- `PIPELINE_LEVERS: dict[RootCause, tuple[Lever, ...]]`. Es una copia **propia** de las palancas de C, no se importa de `labels`: `tracking_loss` → `fix_tracking`; `budget_cap` → `raise_budget`; `cpc_increase` → `adjust_bid`; `cvr_drop` → `review_landing`; `creative_fatigue` → `refresh_creative`.
- `diagnose(detections: list[Detection], config: DetectorConfig, conn, week: str = "2026-W48") -> Diagnosis`. Las reglas **no son excluyentes entre niveles**:
  1. **Nivel canal, `tracking_loss`:** el canal tiene `tracking_ratio` z < −τ, que es igual para todas sus campañas. Se emite una causa de canal y sus campañas pasan a afectadas. **No impide** evaluar otras causas en esas campañas.
  2. **Nivel campaña**, en este orden, con la primera regla que encaje:
     - `budget_cap`: `budget_exhausted` (nunca en `email`);
     - `creative_fatigue`: `ctr` z < −τ;
     - `cpc_increase`: `cpc` z > τ y `|ctr z| ≤ τ`, y además `|cvr z| ≤ τ` **salvo que el canal tenga `tracking_loss`**, porque la pérdida de tracking hunde el CVR (nunca en `email`, que no tiene subasta);
     - `cvr_drop`: `cvr` z < −τ, `|ctr z| ≤ τ` y el canal **sin** `tracking_loss`.
     - Si nada encaja, la campaña queda sin causa.
  3. **Orden entre causas** por **impacto observado en DuckDB**, sin `+inf` ni conocimiento del generador: `|Δ Σ(conversion_value − spend)|` de las entidades de cada causa, entre W48 y la mediana de las 8 semanas previas. Desempate por enum. Se quedan las 2 primeras.
  4. Sin causas → `no_anomaly`.
- `run_pipeline(conn, config, week: str = "2026-W48") -> Diagnosis` = `diagnose(detect(conn, config, week), config, conn, week)`. **C ignora la pregunta**: es su limitación, documentada.
- `evaluate_pipeline(specs, config)` (en `evaluation/detection.py`): acierto de la causa principal, F1 del conjunto de causas y acierto del `status`, por estrato.

**Tests en rojo:**
- `test_pipeline_simple_causes` (parametrizado con `sc_001` a `sc_005`) → la causa principal es la del escenario.
- `test_pipeline_healthy_no_anomaly`: `sc_006` → `status == no_anomaly`, sin causas ni palancas.
- `test_pipeline_confounded_both_causes`: `sc_007` → `set(root_causes) == {tracking_loss, cpc_increase}` y `affected_entities` incluye las 5 campañas `meta`.
- `test_pipeline_email_fatigue_not_cpc`: `creative_fatigue` m = 0,4 en `cmp_14` (email) → la causa es `creative_fatigue`, nunca `cpc_increase`.
- `test_evaluate_pipeline_metrics`: sobre `sc_001` a `sc_006`, `evaluate_pipeline` devuelve el acierto de la causa principal y el del `status` en [0, 1], y el acierto de `status` del estrato `healthy` es 1,0 si `sc_006` da `no_anomaly`.
- `test_pipeline_ignores_question`: el mismo mundo con dos preguntas distintas da el mismo `Diagnosis`.
- `test_pipeline_levers_own_mapping`: `PIPELINE_LEVERS` cubre las 5 causas, y `pipeline.py` no importa `campaignpilot.generator` (también lo cubre `test_independence`).

---

### Cierre de la Fase 2 (Orquestador)
- [ ] `make calibrate` → `DETECTION.md` con la tabla de τ, la detección del baseline y el diagnóstico de C en calibración. **Se presentan τ y los resultados al usuario** porque es un umbral (AGENTS.md §5).
- [ ] `make smoke` ampliado: ejecuta `run_pipeline` sobre `sc_001` a `sc_008`.
- [ ] Entregable, auditoría de Neon (Antigravity en Orca, `--worktree path:/Users/wesk/CampaignPilot`), YAGNI, MEMORY, SPEC, diario de Obsidian y merge con visto bueno.

**Fuera de esta fase:** el LLM que redacta en C, las evidencias y el verificador (Fases 3 y 4); el set de test (Fase 5).
