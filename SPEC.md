# SPEC.md — Índice vivo de CampaignPilot

> Es un índice, no repite el diseño. Si este fichero y el diseño se contradicen, prevalece el ADR más reciente. Límite: 120 líneas.

## Fuentes
- **Diseño aprobado:** `docs/superpowers/specs/2026-12-05-campaignpilot-design.md`
- **Constitución y protocolo:** `AGENTS.md`
- **Estado vivo:** `MEMORY.md`
- **ADR:**
  - `docs/adr/ADR-001-stack-y-coste.md`: stack, proveedores LLM y excepción de coste de la evaluación.
  - `docs/adr/ADR-002-arquitectura-agente.md`: agente A, libro de evidencias, verificador y rivales B y C.
  - `docs/adr/ADR-003-protocolo-evaluacion.md`: escenarios, split, métricas y reproducibilidad.
- **Planes por fase:** `docs/superpowers/plans/`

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
- **API HTTP** (Fase 4): `/api/ask`, `/api/scenarios`, `/api/eval/summary`, `/api/health`. Su esquema se fijará en la Fase 4.

## SLO de la demo
- Se fija en la Fase 4, tras medir en HF Spaces.

## Configuración servida
- `Settings` (pydantic-settings, `.env`): `groq_api_key`, `google_api_key`, `openrouter_api_key` (todas opcionales), `llm_temperature = 0.0` y `data_dir = data`.

## Estado por fase
| Fase | Estado | Plan / entregable |
|---|---|---|
| 0 | En curso | `docs/superpowers/plans/2026-12-05-fase-0-esqueleto.md` |
| 1-6 | Pendiente | — |
