# Auditoría de cierre — Fase 3 (`fase-3-herramientas`)

**Veredicto: APROBADO CON CONDICIONES**

`make check` pasa (338 tests, 1 `xfail` estricto) y `make smoke` ejecuta la capa determinista en `sc_001`. No obstante, hay tres hallazgos **TIPO 1** (uno P0) que conviene cerrar antes de fusionar a `main` y abrir la Fase 4.

## Verificación de controles

- **TDD (`git log`):** todos los tickets (T3.1–T3.5) respetan `test` en rojo antes que `feat`. Los tres ajustes de tests (`b329cc0`, `ceb13de`, `412a3d3`) están justificados y documentados antes del `feat` correspondiente. El lint roto en `387ee45` se corrigió en `b2849e7`.
- **Independencia de `agent/`:** ningún módulo de `src/campaignpilot/agent/` importa `generator`, `scenarios`, `store` ni `eval/`.
- **Libro de evidencias:** las seis herramientas numéricas devuelven cada cifra envuelta en `EvidenceValue` respaldado por `EvidenceLedger`; `detect_anomalies` no expone ni registra números.
- **Inyección SQL (`tools.py`):** sin vectores explotables; todos los valores de usuario pasan por parámetros `?` de DuckDB y los identificadores SQL salen de listas cerradas.

## Hallazgos

### P0 · TIPO 1 (corrección obligatoria)
1. **`TOOL_REGISTRY` incompleto (3/7 herramientas):** `src/campaignpilot/agent/tools.py:883-905` solo registra `get_metrics`, `compare_periods` y `aggregate`. Faltan `decompose_metric`, `budget_pacing`, `check_tracking` y `detect_anomalies` (`SPEC.md` exige las 7). `test_tools_read.py:148` fija la igualdad a 3, ocultando la omisión en T3.3.

### P1 · TIPO 1 (corrección obligatoria)
2. **`ZeroDivisionError` en `decompose_metric` (`roas`):** en `tools.py:349`, `conversion_value / conversions` falla con `ZeroDivisionError` en lugar de `ToolError` si `conversions == 0` en un periodo (el test de borde `cvr=0` solo se ejecutó sobre `cpa`).
3. **Huecos de entidad en `verifier.py`:**
   - `_is_known_entity_token` solo comprueba `entity.base`, por lo que `all|campaign=cmp_99` (campaña inexistente) pasa `verify()` con `ok=True`.
   - `_flat_known_entity` acepta `Action(target_entity="all")`, contra el plan («solo campaña o canal»).

### P2 · TIPO 2 (mejoras diferibles)
4. **Cifras que cuelan en `verifier.py`:** pasan con `ok=True` caracteres numéricos Unicode fuera de `\d` (`½`, `²`, `①`) y numerales españoles fuera de `_NUMBER_WORD` (`once`–`quince`, `treinta`–`noventa`, `ciento`, `doscientos`, `millón`).
5. **Propiedades poco diversas:** `_random_valid_answers` (`test_verifier.py`) solo genera 2 métricas, 1 entidad (`cmp_06`), 2 semanas, 1 claim/1 acción y 1 causa; `test_ca_4` nunca prueba poda parcial (p. ej. 2 claims donde solo falla 1). En `test_render.py`, `CA-2` compara contra `format_value` en plantillas triviales.
6. **Cobertura de `test_independence.py`:** falta incluir `campaignpilot.evaluation`/`eval` en `AGENT_FORBIDDEN_MODULES` y el test de fuente sobre `agent/` (`true_`, `shop_multiplier`, `anomaly_ranges`) previsto en el Foco #1 del plan. *(Menor: mojibake en docstring de `render.py:105`.)*

## Preguntas de desafío

1. **`decompose_metric` devuelve `MetricResult.metric="contrib_cpc"` pero registra `"cpa.contrib_cpc"` en el libro:** en Fase 4, ¿no inducirá al LLM a escribir `ref.metric="contrib_cpc"` y provocar falsos `ref_mismatch_metric`?
2. **En `verifier.py`, `known_entities` incluye `all` y cualquier `entity.base` del libro:** si el LLM cita `all|hour=14` o una fecha válida arbitraria (`2026-01-01`) inventada en la prosa, ¿es un riesgo aceptable o conviene restringir fechas/cortes a los presentes en el libro?
3. **Al podar un claim en `prune_unverified`,** una `Action` que solo citaba evidencias de ese claim descartado sobrevive si su `evidence_id` sigue en el libro: ¿debería podarse también o mantenerse?
