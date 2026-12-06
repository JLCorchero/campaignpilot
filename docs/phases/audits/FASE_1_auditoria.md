### Veredicto: **APROBADO CON CONDICIONES**

La Fase 1 (`fase-1-datos`) cumple el protocolo SDD + TDD y las condiciones de la pre-revisión: `make check` pasa (79 tests, lint y formato limpios) y `make smoke` materializa y carga `sc_001`–`sc_008` en DuckDB. No hay bloqueantes P0, pero sí **tres P1 reproducibles** en el generador/etiquetado que conviene corregir antes de la Fase 2 y de escalar a ~100 escenarios en la Fase 5.

---

### 1. Verificación TDD (T1.1–T1.4)

- **T1.1** (`28287a1` → `daf207a`), **T1.3** (`dab4f16` → `06ec0ea`) y **T1.4** (`42d1a7d` → `65ce91b`): flujo rojo → verde estricto con `git diff -- tests/` vacío entre ambos commits.
- **T1.2** (`8c41597` → `229641d` → `6ab6466`): único cambio de test en `229641d`, aprobado por el Orquestador, que **endurece** `test_cpc_increase_signature` frente al mundo base.
- **Cobertura:** al menos un test por criterio del plan en los cuatro tickets, sin tautologías. Independencia frente a `detector`/`pipeline` comprobada por AST (`tests/test_independence.py`), determinismo verificado entre procesos, columnas internas excluidas en DuckDB, hechos calculados desde datos publicados y `rank_by_impact` sobre margen reportado frente al mundo base.

---

### 2. Hallazgos

#### P0 (Bloqueantes)
Ninguno.

#### P1 (Importantes)

1. **P1-1 · `budget_exhausted_hour` falla con horas nocturnas de 0 clics** (`src/campaignpilot/generator/labels.py:149-153` · enrutamiento: **directo**):
   `_first_zero_hour_median` toma el mínimo `ts` con `spend == 0` de cada día. En campañas con poco tráfico de madrugada hay horas con 0 clics: con `seed=3`, `cmp_07` y `cap_hour=14` devuelve `3.0` en vez de `14.0`. Debe calcular la primera hora desde la cual el gasto permanece en 0 hasta las 23:00 (o `última_hora_con_gasto + 1`).

2. **P1-2 · `creative_fatigue` altera el coste fijo de `email`** (`src/campaignpilot/generator/anomalies.py:286` · enrutamiento: **directo**):
   `email` es compatible con `creative_fatigue`, pero `_creative_fatigue` multiplica `spend` por `keep` (`new_clicks / clicks`). En `seed=7` y `cmp_14` el gasto diario cae de 58,04 € a 28,77 €, violando el invariante de coste fijo ESP de `world.py`. No debe escalar `spend` en `email`.

3. **P1-3 · `_budget_cap` admite `cap_hour=0` produciendo `NaN` y desacopla valores** (`src/campaignpilot/generator/anomalies.py:302-314` · enrutamiento: **directo**):
   `_validate` (`anomalies.py:172-175`) permite `cap_hour=0`, dejando `before` vacío y `daily_budget = NaN`. Además, escalar todas las columnas por `factor` (que puede ser > 1) y redondear solo los recuentos desacopla `conversion_value` de `conversions * aov` y puede alterar `true_conversion_value` sin que `_rebuild_shop` (`anomalies.py:351`) actualice `revenue`.

#### P2 (Mejoras)

4. **P2-1 · Coherencia parcial en `ScenarioSpec`** (`src/campaignpilot/scenarios.py:78-103` · enrutamiento: **escalar**):
   `insufficient_or_out_of_scope` no prohíbe `anomalies` no vacías (permitiría `GroundTruth` con `out_of_scope` y `root_causes` no vacías, contrario a `SPEC.md`), y `simple` admite dos anomalías.

5. **P2-2 · Entregable sin tabla por escenario y warning de pandas** (`docs/phases/FASE_1_ENTREGABLE.md:1-27`, `tests/generator/test_world.py:232` · enrutamiento: **directo**):
   Falta la tabla `sc_001`–`sc_008` (causas, magnitud y hecho principal) pedida en el plan, y `test_weekly_seasonality_present` emite `Pandas4Warning` por `DatetimeIndex.dayofweek` (usar `day_of_week`).

---

### 3. Preguntas de desafío

1. En `scenarios.py:181`, `_apply_adversarial_name` asigna el texto de *injection* siempre a `candidates.iloc[0]` (casi siempre `cmp_01`). ¿Conviene elegir la campaña no afectada de forma determinista con `seed` para evitar sesgo posicional en el benchmark?
2. `rank_by_impact` (`labels.py:274-295`) ordena por impacto marginal individual frente a `base` ignorando interacciones entre dos anomalías en la misma campaña: ¿queda documentada esa definición en `ADR-003` antes de la Fase 5?
3. Si `budget_exhausted_hour` se corrige a «inicio del tramo final sin gasto», ¿se mantendrá exactamente esa definición en la herramienta correspondiente de la Fase 3 para que el verificador no discrepe en campañas pequeñas?
