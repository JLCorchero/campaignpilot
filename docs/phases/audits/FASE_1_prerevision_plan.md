### Veredicto: **BLOQUEADO**

El plan [2026-12-05-fase-1-datos-sinteticos.md](file:///Users/wesk/CampaignPilot/docs/superpowers/plans/2026-12-05-fase-1-datos-sinteticos.md) está bien estructurado en tamaño de tickets, reproducibilidad e independencia frente al detector ([ADR-003](file:///Users/wesk/CampaignPilot/docs/adr/ADR-003-protocolo-evaluacion.md)), pero tiene **dos P0 de diseño** que rompen el diagnóstico y el etiquetado si se implementan tal cual. Deben corregirse antes de pasarlo al usuario.

---

### Hallazgos

#### P0 (Bloqueantes)

1. **P0-1 · `shop_orders_daily` y `conversion_value` desacoplados de las anomalías reales (T1.1 y T1.2, «Firmas en los datos»):**
   `world.py` genera `shop_orders_daily` desde `true_conversions`, pero `inject()` solo indica mantener intacta la tienda en `tracking_loss`. No especifica recalcular `true_conversions`, `shop_orders_daily` ni `conversion_value` cuando `cvr_drop`, `budget_cap` o `creative_fatigue` reducen conversiones reales (ni escalar `conversion_value` en `tracking_loss`). Sin eso, **todo `cvr_drop` parecerá un `tracking_loss`** (caen conversiones en plataforma y la tienda no se mueve), invalidando la distinción central del benchmark.
   *Acción:* fijar en T1.2 qué columnas se recalculan en cascada para cada causa y añadir aserción de caída en `shop_orders_daily` dentro de `test_cvr_drop_signature`.

2. **P0-2 · `rank_by_impact` da impacto 0 a `cpc_increase` y usa el mundo equivocado (T1.4, «Interfaces»):**
   `rank_by_impact(world, specs)` mide el desvío absoluto de `conversion_value` entre W48 y W47. En `cpc_increase` ni los clics ni el CVR cambian, así que `conversion_value` no varía: `cpc_increase` nunca podría ser causa principal frente a un `tracking_loss` sutil aunque el CPC se duplique. Además, «aplicar cada spec sola» exige recibir el **mundo base** (no el ya inyectado) y medir el delta en `2026-W48` frente al mundo base para no mezclar estacionalidad/ruido de W47.
   *Acción:* pasar el mundo base y definir una métrica de impacto que capture coste e ingresos (p. ej. `|Δ(conversion_value - spend)|` o `|Δspend| + |Δconversion_value|` en `2026-W48`), probándolo con `cpc_increase` fuerte + `tracking_loss` sutil.

#### P1 (Importantes)

3. **P1-1 · Señal/ruido en `tracking_loss` y tests omitidos en mundo base (T1.1 y T1.2):**
   `shop_orders_daily` se agrega por canal (5 campañas en `meta`) con factor `[0.9, 1.1]` más ruido y 10–20 % de latencia de atribución en los 2 últimos días. Una `tracking_loss` normal de 3 días en 1 campaña mueve ~3–4 % del canal y puede quedar tapada por ruido/latencia. Además, T1.1 no tiene test para la latencia de atribución (en `test_shop_orders_track_true_conversions` se excluyen esos 2 días) ni para el coste fijo de `email`.

4. **P1-2 · Contrato incompleto con Fase 3 (Restricciones globales y T1.4):**
   Hay inconsistencia en `entity`: «Restricciones globales» fija `campaign_id`, T1.4 usa `channel` (`"meta"`) para `shop_orders` y el [diseño §6](file:///Users/wesk/CampaignPilot/docs/superpowers/specs/2026-12-05-campaignpilot-design.md#L124) muestra `meta/camp_07`. Además, `ExpectedFact` carece de unidad/escala (riesgo de desajuste `0.04` vs `4.0 %` frente a `Evidence.unit` en [contracts.py](file:///Users/wesk/CampaignPilot/src/campaignpilot/contracts.py#L76-L87)) y `test_facts_computed_from_data_not_params` referencia la vista diaria sin exigir explícitamente razón de sumas (`SUM(spend)/SUM(clicks)`) en lugar de media de ratios diarios.

5. **P1-3 · Formato de `ScenarioSpec` para `open` y casos negativos (T1.4 y T1.2):**
   El cierre afirma que Fase 1 admite el estrato `open` en el formato, pero `ScenarioSpec` no puede declarar hechos esperados cuando `anomalies=[]` ([ADR-003 §4](file:///Users/wesk/CampaignPilot/docs/adr/ADR-003-protocolo-evaluacion.md#L60)). Faltan tests negativos: causas duplicadas en `anomalies` (incompatibles con `_unique_root_causes` en [contracts.py](file:///Users/wesk/CampaignPilot/src/campaignpilot/contracts.py#L136-L140)), incoherencia `expected_status` vs `anomalies`, e `inject(world, [])`.

#### P2 (Mejoras)

6. **P2-1 · Cobertura menor (T1.2 y T1.3):** `anomaly_ranges.yaml` no incluye rango `subtle` para `budget_cap` (p. ej. `cap_hour` tardío `[19, 22]`). En T1.3, `test_derived_metrics` solo comprueba `cpc` y omite `ctr`, `cvr`, `cpa` y `roas`.
7. **P2-2 · Rutas protegidas y asignación (T1.1):** la distribución de tickets entre Haiku 5.5 (T1.1–T1.3) y GPT-6 Luna (T1.4) es adecuada, pero en T1.1 conviene explicitar la autorización de ruta protegida para `pyproject.toml`/`uv.lock` igual que en T1.4 (o que Opus añada las dependencias antes).

---

### Preguntas de desafío

1. Con `shop_orders_daily` a nivel de canal (5 campañas en `meta`), ¿el factor `[0.9, 1.1]` es constante por canal+semilla con ruido diario pequeño (p. ej. ±2 %) para que una `tracking_loss` de 3 días sea detectable frente a la latencia de los 2 últimos días?
2. ¿Qué métrica única de impacto económico en `2026-W48` frente al mundo base usaréis en `rank_by_impact` para ordenar justamente `cpc_increase` frente a `tracking_loss` y `budget_cap`?
3. Para el verificador de Fase 3, ¿unificaréis `entity` a identificadores planos (`cmp_01`, `meta`) actualizando el ejemplo `meta/camp_07` del diseño, o preferís un formato prefijado (`campaign:cmp_01`, `channel:meta`)?
