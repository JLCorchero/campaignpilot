# SPEC.md — Índice vivo de CampaignPilot

> Es un índice, no repite el diseño. Si este fichero y el diseño se contradicen, prevalece el ADR más reciente. Límite: 120 líneas.

## Fuentes
- **Diseño aprobado:** `docs/superpowers/specs/2026-12-05-campaignpilot-design.md`
- **Guía para agentes:** `AGENTS.md`
- **Estado del proyecto:** cerrado (fases 0-6); entregables en `docs/phases/`
- **ADR:**
  - `docs/adr/ADR-001-stack-y-coste.md`: stack, proveedores LLM y excepción de coste de la evaluación.
  - `docs/adr/ADR-002-arquitectura-agente.md`: agente A, libro de evidencias, verificador y rivales B y C.
  - `docs/adr/ADR-003-protocolo-evaluacion.md`: escenarios, split, métricas y reproducibilidad.
  - `docs/adr/ADR-004-baseline-detector.md`: reglas del detector, τ y limitaciones del baseline.
  - `docs/adr/ADR-005-bucle-proveedores-y-demo.md`: bucle A, proveedores, caché, límites y despliegue de la demo (Enmiendas 1 y 2).

## Contrato público (fuente de verdad: `src/campaignpilot/contracts.py`, desde T0.2)
- **Enums:**
  - `Channel` = {google_search, meta, tiktok, email}
  - `RootCause` = {cpc_increase, cvr_drop, tracking_loss, budget_cap, creative_fatigue}
  - `Lever` = {raise_budget, shift_budget, adjust_bid, fix_tracking, refresh_creative, review_landing}
  - `AnswerStatus` = {answered, no_anomaly, insufficient_data, out_of_scope}
- **Modelos:**
  - `Evidence` (evidence_id, metric, entity, period, value, unit)
  - `Claim` (text_template con marcadores `{ev_N}`, refs)
  - `EvidenceRef` (evidence_id, metric, entity, period)
  - `Action` (lever, target_entity, evidence_ids ≥ 1 sin duplicados, `requires_human: Literal[True]` obligatorio, sin valor por defecto)
  - `AgentAnswer` (status, root_causes 0-2, claims, actions 0-3)
- **Reglas:**
  - `answered` ⇒ al menos 1 claim.
  - Cualquier otro estado ⇒ sin causas ni acciones.
  - «No hacer nada» se expresa como `actions=[]`.

## API HTTP de la demo (desde la Fase 4; fuente de verdad: `src/campaignpilot/api/`)
- **Rutas:** `GET /api/health`, `GET /api/scenarios`, `POST /api/ask`. (la ruta /api/eval/summary se aplaza a la Fase 5/6).
- **AskRequest:** `scenario_id`, `question`, `mode` (question de 1 a 500 caracteres; mode = precomputed | live; scenario_id de la lista cerrada).
- **AskResponse:** `scenario_id`, `mode`, `status`, `text_lines`, `segments`, `actions`, `evidences`, `trace`, `degraded_reason` (evidences = solo las citadas; segments = texto troceado con el evidence_id de cada cifra).
- **Códigos de error:** `404`, `422`, `429`, `503` (escenario fuera de lista o sin precalculado; validación; límite diario o por IP, o proveedor sin cupo, con mensaje distinto para cuota diaria agotada y saturación temporal; modo en vivo sin clave de Groq). Cuerpo: un JSON con detail y el mensaje en español.
- **Arranque:** `uvicorn --factory campaignpilot.api.main:create_production_app`; paquete del Space con `make space` (ver `deploy/DESPLIEGUE.md`).

## Contrato de datos y evidencias (desde la Fase 1)
- **Periodo:** semana ISO `YYYY-Www` o día `YYYY-MM-DD`. La semana analizada es `2026-W48`.
- **Entidad:** un identificador plano, el `campaign_id` (`cmp_06`) o el canal (`meta`).
- **Unidades** (`METRIC_UNITS` en `generator/labels.py`): los ratios como fracción (`ratio`), los importes en `EUR`, los recuentos en `count` y `budget_exhausted_hour` en `hour`. Las derivadas de periodo se calculan como razón de sumas.
- **`budget_exhausted_hour`:** la primera hora desde la que el gasto queda a 0 hasta las 23:00; si hay varios días, la mediana. La herramienta de la Fase 3 debe usar exactamente esta definición.
- **Escenarios:** `ScenarioSpec` y `GroundTruth` en `src/campaignpilot/scenarios.py`; los ejemplos están en `eval/scenarios/scenarios_v0.yaml`.

## SLO de la demo
- Medido en HF Spaces (CPU basic, 2026-12-12): precalculado ≈ 0,19 s de mediana (máx. 0,42 s en 10 peticiones); en vivo, 1,3-2,5 s por pregunta con Groq `gpt-oss-120b` (presupuesto del bucle: 60 s). Arranque en frío del Space: 30-60 s. **SLO aprobado por el usuario:** precalculado p95 < 1 s; en vivo p95 < 15 s (corte duro del bucle en 60 s); arranque en frío < 90 s, avisado en la UI.

## Configuración servida
- **Settings:** `groq_api_key`, `openrouter_api_key`, `llm_temperature`, `groq_model`, `openrouter_model`, `llm_max_tokens`, `data_dir`, `allowed_origin`, `trusted_proxies`, `scenarios_path`, `precomputed_dir`, `counter_path` (pydantic-settings, .env o entorno; claves opcionales como SecretStr; llm_temperature fija a 0 por el invariante 1).

## Estado por fase
- Proyecto cerrado: cada fase tiene su entregable en `docs/phases/FASE_N_ENTREGABLE.md`.

## Baseline y pipeline C (desde la Fase 2)
- `detector.detect(conn, config, week) -> list[Detection]` y `pipeline.run_pipeline(conn, config, week) -> Diagnosis`; solo leen las tablas públicas de DuckDB. Reglas, τ y limitaciones en ADR-004; configuración en `eval/config/detector.yaml`.

## Capa determinista del agente A (desde la Fase 3)
- **Paquete `campaignpilot.agent`:** `catalog`, `evidence` (`EvidenceLedger`), `tools` (7 herramientas + `TOOL_REGISTRY`), `render` y `verifier`. No importa ni `generator`, ni `scenarios`, ni `store`; recibe la conexión de DuckDB ya abierta.
- **Herramientas de A:** `get_metrics`, `compare_periods`, `aggregate`, `decompose_metric`, `budget_pacing`, `check_tracking`, `detect_anomalies`.
- **Métricas:** `<m>` o `<m>.<derivada>`.
  - `BASE_METRICS` es igual a `labels.METRIC_UNITS` (lo vigila un test).
  - `AUX_METRICS`: daily_budget, avg_daily_spend, aov, tracking_ratio y budget_share.
  - Derivadas: delta_abs, delta_pct, contrib_cpc, contrib_cvr, contrib_aov y share (solo para métricas aditivas).
  - Los z del detector no son evidencia citable.
- **Entidad:** `campaign_id`, canal o `all`, con un corte canónico opcional `<entidad>|<dim>=<valor>` (`weekday`, `hour`, `device`, `channel`, `campaign`). `Action.target_entity` siempre es plana.
- **Periodo:** `YYYY-Www`, `YYYY-MM-DD`, `YYYY-MM-DD..YYYY-MM-DD` o una comparación `<actual>/<referencia>`.
- **Formato es-ES:** `1.234,50 €`; ctr y cvr, `2,15 %`; `delta_pct`, `+12,3 %`; `delta_abs` y `contrib_*` con signo (en ctr y cvr, en pp); horas, `14:00`.
- **Verificador:** 13 códigos de error (`VerificationErrorCode`) y una tabla palanca → causa igual a `DEFAULT_LEVERS`. `prune_unverified` cumple la propiedad de cierre y, si poda todo, devuelve `insufficient_data`.

## Agente B, sistema C y benchmark (desde la Fase 5)
- **Herramientas de B:** `run_sql`, `record_fact` (`sql_agent.tools.build_sql_tool_specs`; `record_fact` registra de 1 a 6 celdas devueltas por `run_sql`).
- **Perfiles del benchmark:** `haiku`, `gpt_oss`, `opus` (ADR-006; `opus` solo con el subconjunto `frontier` y los sistemas A y B).
- **Perfil de calibración de la demo:** `demo_groq` (ADR-008; Groq gratuito `openai/gpt-oss-120b`, solo sistema A, sets `calibration_demo_dev` y `calibration_demo_holdout`).
- **Perfil de pago puntual de la demo (cerrado):** `demo_openrouter_groq` (Enmienda 3 de ADR-008; OpenRouter hacia Groq `openai/gpt-oss-120b`, solo sistema A, clave `EVAL_OPENROUTER_API_KEY`, tope acumulativo `DEMO_PAID_CAP_USD` de 4 $; gastó 0,68 $ en T6.5c-T6.7 y no tiene más gasto aprobado).
- **Taxonomía de fallos:** `degradado`, `rechazo_verificador`, `sintesis_invalida`, `herramienta_error`, `sql_erroneo`, `record_fact_fallido`, `error_factico`, `abstencion_indebida`, `causa_equivocada` (`evaluation.metrics.FAILURE_TAGS`).
- **Veredictos R1:** `A compensa`, `C basta en este set`.
- **Veredictos R2:** `A no inferior a B`, `no se demuestra la no inferioridad de A`.
- **Veredictos R3:** `compatible con no inferioridad`, `refutada`, `no concluyente`.
- **Validación de salida en servidor:** `ProviderOutputValidationError` (subclase de `ProviderError`, HTTP 400, no reintentable) con `kind` en `tool_call`, `json_schema`; el bucle y el redactor de C la tratan como un error recuperable dentro del presupuesto.
- **Informe:** `scripts/bench_report.py` genera `eval/reports/BENCHMARK_ANEXO.md` y `eval/reports/benchmark.json`; la narrativa y las decisiones están en `eval/reports/BENCHMARK.md` y ADR-007.
