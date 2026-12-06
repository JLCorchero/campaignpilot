# Pre-revisión del plan de la Fase 3 — Herramientas, libro de evidencias y verificador

- **Auditor:** Gemini 4 Neon (medium)
- **Objeto:** `docs/superpowers/plans/2026-12-06-fase-3-herramientas-verificador.md` (rama `fase-3-herramientas`)
- **Veredicto:** **APROBADO CON CONDICIONES**

El plan respeta ADR-002, mantiene el alcance en 5 módulos limpios y evita dependencias nuevas. Sin embargo, existen inconsistencias internas en el catálogo de métricas/entidades y huecos deterministas en el verificador que deben cerrarse antes de pasar a Rojo.

---

## Hallazgos

### P0 (corregir antes de implementar)

1. **Catálogo incompatible con las herramientas de diagnóstico** *(«Convenciones», T3.1, T3.3, T3.4)*.
   - `budget_pacing` registra `daily_budget` y «gasto medio diario», ausentes de `METRIC_UNITS` y `DERIVATIONS`; añadirlos a `METRIC_UNITS` rompería CA-1 de T3.1 (`== labels.METRIC_UNITS`).
   - `check_tracking` usa `tracking_ratio.delta_pct` y `detect_anomalies` usa `<feature>.z` (incluido `tracking_ratio.z`), violando la gramática `<base>.<derivada>`. Además, `.z` no figura en «Convenciones» y darle unidad `ratio` deja sin definir su formato en T3.4 (no es un porcentaje ni un `roas`).
   - *Corrección:* separar `BASE_METRICS` (`== labels.METRIC_UNITS`) de métricas auxiliares de herramienta (`daily_budget`, `avg_daily_spend`, `aov`, `tracking_ratio`), añadir `.z` con unidad propia (`zscore`) y su fila en la tabla de formato de T3.4.

2. **Huecos deterministas del verificador y cortes en `literal_digit`** *(«Convenciones», T3.5)*.
   - Si `text_template` menciona un corte válido (`meta|hour=14`), el `14` disparará `literal_digit` salvo que la lista de excepciones valide tokens con `parse_entity`. A la inversa, `Action.target_entity` solo debe admitir entidades planas (campaña o canal), no cortes.
   - `verify()` no comprueba coherencia entre `action.target_entity` y las entidades de `action.evidence_ids` (un LLM puede recomendar sobre `cmp_01` citando evidencias de `cmp_06`), ni exige que una respuesta `answered` tenga al menos un `Claim` con `refs` no vacío (permitiendo afirmaciones sin respaldo o con cuantificadores verbales como «se duplicó»).
   - *Corrección:* añadir `action_entity_mismatch`, exigir `refs` ≥ 1 en `answered` (o por claim con afirmación cuantitativa) y fijar el tratamiento de cortes en `literal_digit` y `Action.target_entity`.

### P1 (ajustar en el plan antes de T3.2–T3.5)

1. **`aggregate` incompleto y `share` sobre ratios** *(«Convenciones», T3.2)*. ADR-002 incluye `channel` y `campaign` como dimensiones de `aggregate`, omitidas en «Convenciones». Además, `share` solo tiene sentido matemático para métricas aditivas (`spend`, `clicks`, etc.), no para ratios (`cpa`, `roas`, `ctr`, `cvr`, `cpc`), donde debe omitirse o devolverse `None`.
2. **Bordes de LMDI y puente a «errores silenciosos» de Fase 5** *(T3.3, «Convenciones»)*. Definir en `decompose_metric` el caso `x1 == x0` (media logarítmica = `x0`, contribución `0.0`) y valores ≤ 0 (`ToolError`). Para medir errores silenciosos del agente B en Fase 5 (ADR-002), conviene fijar ya la canonicalización de `entity` con cortes para que `run_sql` y `ExpectedFact` coincidan en clave.
3. **Tests de propiedades sin `hypothesis` e idempotencia de la poda** *(T3.4, T3.5)*. Sin *shrinking*, 200 casos aleatorios pueden omitir esquinas críticas (`0.0`, `-0.0`, `x1 == x0`, `{ev_1}` repetido, dígitos Unicode, redondeo `.5`). Añadir una batería fija de bordes y la propiedad de cierre: `verify(prune_unverified(ans, rep)).ok is True`.

### P2 (mejoras menores)

1. **Independencia bidireccional y transitiva** *(«Restricciones globales», T3.2)*. Ampliar `test_independence.py` para prohibir también que `generator/` importe `agent/` y que `agent/` importe `store.py` (que importa `generator.world`).
2. **YAGNI en `TOOL_REGISTRY`** *(T3.2)*. Mantener `ToolSpec` minimalista (tipos Pydantic + función), sin acoplarlo aún al formato de *tool calling* de los proveedores de Fase 4.

---

## Preguntas de desafío

1. El verificador no detecta el intercambio de marcadores en prosa (*«el CVR fue `{ev_ctr}`»*), la inversión de dirección (*«subió `{ev_negativo}`»*) ni cifras en palabras (*«cincuenta por ciento»*). ¿Se documenta como limitación aceptada de ADR-002 o se añade una lista corta de numerales bloqueados?
2. En `detect_anomalies`, ¿aporta valor registrar `<feature>.z` como evidencia citable por el LLM (con riesgo de confundir z-scores con métricas de negocio), o conviene limitar las evidencias a métricas comprensibles por marketing?
3. En la Fase 5, ¿la tasa de «errores silenciosos» comparará solo las 13 métricas base de `ExpectedFact` o también derivadas (`delta_pct`, `tracking_ratio`) y cortes de `aggregate`?
