# Pre-revisión del plan de la Fase 3 (Ronda 2 — Scope Lock)

- **Auditor:** Gemini 4 Neon (medium)
- **Objeto:** `docs/superpowers/plans/2026-12-06-fase-3-herramientas-verificador.md`
- **Referencia:** `docs/phases/audits/FASE_3_prerevision_plan.md`
- **Veredicto:** **APROBADO** *(con un ajuste P1 acotado al abrir T3.5)*

Los siete hallazgos de la ronda 1 quedan resueltos de forma coherente con ADR-002 y sin añadir dependencias. No hay bloqueantes P0 para pasar a aprobación del usuario e implementación.

## Estado de los hallazgos de Ronda 1

| ID | Hallazgo | Estado | Evidencia en el plan |
|---|---|---|---|
| P0-1 | Catálogo incompatible con herramientas de diagnóstico | Resuelto | Separa `BASE_METRICS` (`== labels.METRIC_UNITS`) y `AUX_METRICS`; `detect_anomalies` ya no registra z-scores; tabla de formato completa. |
| P0-2 | Huecos del verificador y cortes en `literal_digit` | Resuelto | Añade `action_entity_mismatch`, `claim_without_refs`, entidades planas en `Action.target_entity` y validación de cortes con `parse_entity`. |
| P1-1 | `aggregate` incompleto y `share` sobre ratios | Resuelto | Incluye `channel` y `campaign`; limita `share` a `ADDITIVE_METRICS` (`None` en ratios). |
| P1-2 | Bordes LMDI y canonicalización para Fase 5 | Resuelto | Fija `x1 == x0` (`0.0`), valores `≤ 0` (`ToolError`) y forma canónica única `<entidad>|<dim>=<valor>`. |
| P1-3 | Bordes fijos e idempotencia de poda | Resuelto | Baterías fijas en T3.3–T3.5 y propiedad de cierre `verify(prune_unverified(a, verify(a))).ok is True`. |
| P2-1 | Independencia bidireccional y transitiva | Resuelto | Prohíbe `agent/` → `store` y `generator/` → `agent/` en `test_independence.py`. |
| P2-2 | YAGNI en `TOOL_REGISTRY` | Resuelto | `ToolSpec` minimalista, desacoplado de proveedores de Fase 4. |

## Hallazgos nuevos (P0/P1)

- **P1 — Falsos positivos en `number_word` con `cero…diez` (T3.5):** incluir `uno`/`una` en la lista cerrada bloqueará prosa normal en español (*«una caída de {ev_1}»*, *«uno de los canales»*) y provocará podas indebidas. **Ajuste:** excluir `uno`/`una` de la lista (`cero`, `dos…diez`, …) y añadir un caso positivo en CA-3 de T3.5 que verifique esa frase.
