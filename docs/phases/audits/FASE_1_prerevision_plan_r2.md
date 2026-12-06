### Veredicto: **APROBADO CON CONDICIONES**

Los 7 hallazgos de la [ronda 1](file:///Users/wesk/CampaignPilot/docs/phases/audits/FASE_1_prerevision_plan.md) quedan resueltos en [2026-12-05-fase-1-datos-sinteticos.md](file:///Users/wesk/CampaignPilot/docs/superpowers/plans/2026-12-05-fase-1-datos-sinteticos.md) (0 P0). Las correcciones introducen **dos P1 acotados** que conviene ajustar en el plan antes de lanzar T1.3 y T1.4 (no requieren tercera ronda).

---

### Estado de los hallazgos de la ronda 1

| ID | Hallazgo | Estado |
|---|---|---|
| **P0-1** | Cascada en `shop_orders_daily` y `conversion_value` (T1.1–T1.2) | **Resuelto** |
| **P0-2** | `rank_by_impact` sobre mundo base y margen reportado (T1.4) | **Resuelto** |
| **P1-1** | Señal/ruido en `tracking_loss` (canal completo) y tests de latencia/`email` | **Resuelto** |
| **P1-2** | Entidad plana, `METRIC_UNITS` y razón de sumas (Fase 3) | **Resuelto** |
| **P1-3** | `FactQuery` para `open` y tests negativos de coherencia/duplicados | **Resuelto** |
| **P2-1** | Rango `subtle` de `budget_cap` y las 5 derivadas en T1.3 | **Resuelto** |
| **P2-2** | Autorización explícita de `pyproject.toml`/`uv.lock` en T1.1 | **Resuelto** |

---

### Hallazgos nuevos

#### P0 (Bloqueantes)
Ninguno.

#### P1 (Importantes)
1. **P1-N1 · Columnas internas filtradas de forma incompleta en DuckDB (T1.3):**
   T1.1 añade `true_conversion_value` (en métricas) y `shop_multiplier` (en `shop_orders_daily`) como columnas internas que DuckDB no debe publicar, pero T1.3 (`load_world` y `test_true_conversions_not_exposed`) solo excluye y comprueba `true_conversions`. Si se filtran las otras dos, se expone información de *ground truth* a los agentes.
   *Condición:* excluir y verificar en T1.3 las tres columnas (`true_conversions`, `true_conversion_value`, `shop_multiplier`).

2. **P1-N2 · Calibración inconsistente en `test_rank_by_impact_counts_cpc_cost` (T1.4):**
   Al pasar `tracking_loss` a **canal completo** (5 campañas en `meta`), `tracking_loss` con m = 0,1 desplaza `0,1 × 5 × ROAS × spend_cmp` mientras `cpc_increase` con m = 0,8 en una campaña desplaza `0,8 × spend_cmp`. Con cualquier ROAS realista > 1,6 en `meta`, `tracking_loss` ganará en impacto y el test fallará salvo que se distorsionen los `ChannelParams`.
   *Condición:* ajustar el test para comparar `cpc_increase` frente a una anomalía de campaña única (p. ej. `cvr_drop` sutil) o usar una magnitud coherente con los `ChannelParams` reales.

#### P2 (Mejoras)
3. **P2-N1 · Detalles de contrato en `tracking_loss` y `budget_cap` (T1.2 y T1.4):**
   Con `tracking_loss` a nivel de canal, conviene explicitar si el hecho `conversions` de `FACT_METRICS` usa `entity == channel` (coherente con `shop_orders`) o `spec.campaign_id`, y aclarar qué valor toma `magnitude` en `budget_cap` (p. ej. `0.0` o `None`).

---

### Preguntas de desafío

1. En `rank_by_impact`, si una campaña tiene ROAS cercano a 1,0, `|Δ(conversion_value − spend)|` puede infraestimar `budget_cap` o `creative_fatigue` (bajan ambos a la vez): ¿es aceptable mantener margen reportado o preferís comprobar que los `ChannelParams` de todos los canales de pago tengan ROAS ≥ 2,0?
2. En el escenario confundido con `tracking_loss` en `meta` + `cpc_increase` en `cmp_06`, ¿`affected_entities` incluirá las 5 campañas de `meta` para garantizar que el nombre *adversarial* de T1.4 nunca caiga en una campaña afectada?
