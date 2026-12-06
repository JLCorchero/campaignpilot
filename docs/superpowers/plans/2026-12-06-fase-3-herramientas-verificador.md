# Fase 3 — Herramientas tipadas, libro de evidencias, renderizador y verificador: plan de implementación

> **Para agentes:** se ejecuta con el protocolo SDD + TDD v2.2 de `AGENTS.md`. Opus orquesta; cada ticket lleva dos commits (`test(T<N>)` en rojo y luego `feat(T<N>)`) y criterios `CA-N`. Antes de la Entrega 1, el worker carga `python-testing-patterns` en todos los tickets y `pydantic` en T3.1, T3.2, T3.3 y T3.5. **Aislamiento:** solo se escribe en `/Users/wesk/CampaignPilot`; los informes van a `.worker_reports/`.

**Objetivo:** construir la capa determinista del agente A, sin LLM:
- las 7 herramientas de dominio tipadas sobre DuckDB, que registran cada cifra en un libro de evidencias;
- el renderizador, que sustituye los marcadores `{ev_N}` por valores formateados en español;
- el verificador, que valida un `AgentAnswer` con tests de propiedades.

Es la condición de terminado de la Fase 3.

**Arquitectura** (paquete nuevo `src/campaignpilot/agent/`):
```
agent/catalog.py     catálogo de métricas, unidades, derivadas y formato de entidades y periodos
agent/evidence.py    EvidenceLedger: registro determinista de cifras
agent/tools.py       7 herramientas: modelos Pydantic de entrada y salida y función (conn, ledger, args)
agent/render.py      renderizador determinista con formato es-ES
agent/verifier.py    verificador: errores tipados, informe y poda de claims
```

**Stack:** el actual, sin dependencias nuevas. `hypothesis` queda fuera: los tests de propiedades usan `random.Random(semilla)` fija, con unos 200 casos generados por propiedad.

**Spec:** diseño §6, ADR-002 (puntos 1-6), `SPEC.md` y `contracts.py`. `contracts.py` **no cambia** en esta fase.

## Restricciones globales
- **Independencia:** `agent/` **no importa** `campaignpilot.generator`, `campaignpilot.scenarios` ni `eval/`. Solo lee las tablas públicas de DuckDB. Puede importar `contracts` y `detector` (`detect_anomalies` envuelve el detector). Se amplía `tests/test_independence.py`.
- **Vocabulario compartido sin import:** `agent/catalog.py` define su propio `METRIC_UNITS` de métricas base. Un test (en `tests/`, que sí puede importar ambos) exige que sea **igual** al de `generator/labels.py`. Así los hechos esperados y las evidencias hablan el mismo idioma sin acoplar el código.
- **Sin aritmética en el LLM:** toda derivada que pueda aparecer en una respuesta (deltas, cocientes, contribuciones, cuotas) la calcula una herramienta y queda en el libro.
- **Determinismo:**
  - el libro asigna `ev_1`, `ev_2`… por orden de registro;
  - registrar dos veces la misma tupla `(metric, entity, period, value, unit)` devuelve el id existente;
  - las salidas de las herramientas se ordenan con desempate total.
- **Las salidas de herramientas son datos:** los nombres de campaña (pueden contener *injection*) solo se devuelven en campos `name: str` de las salidas, nunca se interpretan y nunca forman parte de `entity`.

## Convenciones (las fija esta fase y se documentan en `SPEC.md` al cerrar)
- **Métrica:** `<base>` o `<base>.<derivada>`.
  - `base` ∈ `METRIC_UNITS`: ctr, cpc, cvr, cpa, roas, spend, impressions, clicks, conversions, conversion_value, revenue, shop_orders, budget_exhausted_hour.
  - Derivadas cerradas:
    - `delta_abs`: unidad de la base;
    - `delta_pct`: unidad `ratio`;
    - `contrib_cpc`, `contrib_cvr` y `contrib_aov`: unidad de la métrica descompuesta;
    - `share`: `ratio`;
    - `tracking_ratio` (`conversions / shop_orders`): `ratio`.
- **Entidad:**
  - `campaign_id` (`cmp_07`), canal (`meta`) o `all`;
  - con corte: `<entidad>|<dim>=<valor>`, donde `dim` ∈ {`weekday`, `hour`, `device`} y los valores son `mon`…`sun`, `00`…`23` y `mobile`/`desktop`. Ejemplo: `meta|hour=14`.
- **Periodo:** `YYYY-Www`, `YYYY-MM-DD` o un rango `YYYY-MM-DD..YYYY-MM-DD`. Las comparaciones usan `<actual>/<referencia>`, por ejemplo `2026-W48/2026-W47`.
- **Formato es-ES del renderizador:**

  | Tipo | Ejemplo |
  |---|---|
  | EUR | `1.234,50 €` |
  | ctr y cvr (y su `delta_abs`) | `2,15 %` (×100, 2 decimales) |
  | roas | `3,20` |
  | `delta_pct` | con signo, `+12,3 %` / `−4,0 %` |
  | count | `1.234` |
  | hour | `14:00` |
  | `share` y `tracking_ratio` | `87,5 %` |

- **Tabla de coherencia palanca → causa** (`agent/verifier.py`, copia propia): `cpc_increase` → {adjust_bid, shift_budget}; `cvr_drop` → {review_landing}; `tracking_loss` → {fix_tracking}; `budget_cap` → {raise_budget, shift_budget}; `creative_fatigue` → {refresh_creative}. Un test exige que sea igual a `DEFAULT_LEVERS` de `labels`.

## Foco de revisión
1. **Fugas de verdad:** `agent/` no ve `true_*`, `shop_multiplier`, el generador ni los escenarios → test AST más un test de fuente.
2. **Implementación independiente que coincide:** las cifras de las herramientas deben ser iguales a las de `compute_fact` del generador (que calcula desde el `World`) → test de acuerdo entre las dos implementaciones (T3.2). Si no coinciden, hay un bug en una de las dos.
3. **El verificador acepta todo lo válido y rechaza toda mutación** → propiedades con semilla (T3.5).
4. **El renderizador nunca deja marcadores sin sustituir** y solo produce cifras del libro (T3.4).
5. **Dígitos literales:** la lista de excepciones es cerrada (ids de entidad del esquema y etiquetas de periodo) y está testeada en ambos sentidos.

---

### Tarea T3.1: catálogo y libro de evidencias (Implementador A · Haiku 5.5)
**Ficheros:** `src/campaignpilot/agent/__init__.py`, `agent/catalog.py` y `agent/evidence.py`. Tests: `tests/agent/test_catalog.py` y `tests/agent/test_evidence.py`.

**Interfaces:**
- `catalog.py`:
  - `METRIC_UNITS`, `DERIVATIONS`;
  - `unit_for(metric: str) -> str`, que lanza `ValueError` si la métrica es desconocida;
  - `parse_entity(entity) -> EntityRef(base, dim, value)` y `parse_period(period) -> PeriodRef(kind, start, end, reference: PeriodRef | None)`, que validan las convenciones.
- `evidence.py`, `EvidenceLedger`:
  - `record(metric, entity, period, value) -> Evidence`: la unidad sale del catálogo; idempotente por tupla; lanza `ValueError` si el valor no es finito o la métrica, la entidad o el periodo no son válidos;
  - `get(evidence_id) -> Evidence`, que lanza `KeyError`;
  - `__contains__`, `__len__`;
  - `entries() -> tuple[Evidence, ...]`, en orden de registro.

**Criterios:**
- **CA-1:** las unidades del catálogo son iguales a `labels.METRIC_UNITS` (test en `tests/`).
- **CA-2:** las derivadas tienen la unidad indicada en «Convenciones».
- **CA-3:** el libro asigna ids secuenciales, es idempotente y rechaza `NaN`/`inf`, métricas desconocidas, entidades mal formadas (`meta|hour=25`, `cmp_07|color=red`) y periodos mal formados.
- **CA-4:** `parse_period("2026-W48/2026-W47")` devuelve las dos semanas con sus fechas lunes-domingo.

---

### Tarea T3.2: herramientas de lectura (Implementador B · GPT-6 Luna)
**Ficheros:** `agent/tools.py` (primera parte). Tests: `tests/agent/test_tools_read.py`.

**Interfaces:** cada herramienta es `fn(conn, ledger, args: <Tool>Args) -> <Tool>Result`. Los modelos Pydantic son `frozen` y `extra="forbid"`, y cada número de la salida lleva su `evidence_id`.
- `get_metrics(entity, period, metrics: list[str])`: razón de sumas.
- `compare_periods(entity, current, reference, metrics)`: para cada métrica, el valor actual, el de referencia, `delta_abs` y `delta_pct` (si la referencia es 0, `delta_pct` no se registra y se devuelve `None`).
- `aggregate(scope_entity, period, dim, metric)`: una fila por valor de la dimensión, con su métrica y su `share` del total. `hour` solo está disponible con datos horarios (desde 2026-11-02); si el periodo empieza antes, la herramienta lanza un `ToolError` tipado con un mensaje en español.
- `TOOL_REGISTRY: dict[str, ToolSpec(name, args_model, result_model, fn, description_es)]`, usado después por el bucle.

**Criterios:**
- **CA-1:** el **acuerdo entre implementaciones** (mismo mundo y misma consulta): `get_metrics` coincide con `compute_fact` del generador (a 1e-9) en las 13 métricas base, con entidades de campaña y de canal en W48 y W47.
- **CA-2:** las derivadas de `compare_periods` son iguales a la aritmética sobre las evidencias base registradas, y cada número de la salida existe en el libro con métrica, entidad y periodo coherentes.
- **CA-3:** en `aggregate(..., dim="device")`, la suma de los `share` es 1 (±1e-9), y con `hour` antes de 2026-11-02 lanza `ToolError`.
- **CA-4:** un nombre de campaña con *injection* (`INJECTION_NAMES`) aparece solo en campos `name`, nunca en `entity` ni en `metric`.
- **CA-5:** `agent/` no importa el generador ni los escenarios (se amplía `test_independence`).

---

### Tarea T3.3: herramientas de diagnóstico (Implementador B · GPT-6 Luna)
**Ficheros:** `agent/tools.py` (segunda parte). Tests: `tests/agent/test_tools_diagnose.py`.

**Interfaces:**
- `decompose_metric(entity, current, reference, metric ∈ {cpa, roas})`:
  - reparto logarítmico (LMDI) de la variación: CPA = CPC / CVR y ROAS = AOV · CVR / CPC, con AOV = conversion_value / conversions;
  - registra `delta_abs` y `contrib_<factor>`; **las contribuciones suman exactamente `delta_abs`**.
- `budget_pacing(campaign_id, period)`: `daily_budget`, gasto medio diario, `share` del presupuesto consumido y `budget_exhausted_hour` (misma definición que en SPEC).
- `check_tracking(channel, current, reference)`: `conversions`, `shop_orders` y `tracking_ratio` en ambos periodos, más el `delta_pct` de cada uno.
- `detect_anomalies(week)`: envuelve `detector.detect` con la configuración de `detector.yaml` y registra el z de cada feature como evidencia (métrica `<feature>.z`, una derivada más del catálogo, unidad `ratio`).

**Criterios:**
- **CA-1 (propiedad):** con 200 pares aleatorios con semilla (entidad × periodo), las contribuciones suman `delta_abs` a 1e-9 y cada contribución tiene el signo de la variación de su factor.
- **CA-2:** en `sc_001`, `decompose_metric(cmp_06, W48/W47, cpa)` atribuye a `contrib_cpc` más del 80 % de `delta_abs`.
- **CA-3:** en `sc_003` (tracking_loss), `check_tracking` da `tracking_ratio.delta_pct` < −0,2 en el canal afectado y |·| < 0,1 en otro canal.
- **CA-4:** en `sc_004` (budget_cap), `budget_pacing` devuelve el mismo `budget_exhausted_hour` que `compute_fact`.
- **CA-5:** `detect_anomalies` devuelve las mismas campañas que `detector.detect`.

---

### Tarea T3.4: renderizador (Implementador A · Haiku 5.5)
**Ficheros:** `agent/render.py`. Tests: `tests/agent/test_render.py`.

**Interfaces:**
- `format_value(evidence: Evidence) -> str`, según la tabla de «Convenciones».
- `render_claim(claim, ledger) -> str`.
- `render_answer(answer, ledger) -> RenderedAnswer(text_lines, actions)`: las acciones se presentan con su palanca en español y la marca «requiere aprobación humana».
- Un marcador desconocido lanza `RenderError`; el renderizador nunca inventa valores.

**Criterios:**
- **CA-1:** una tabla de casos de formato (uno por fila de la tabla, más negativos, cero, miles y redondeo medio).
- **CA-2 (propiedad):** con 200 plantillas aleatorias con semilla sobre un libro aleatorio, la salida no contiene `{ev_`, y cada cifra que aparece es `format_value` de una evidencia referenciada.
- **CA-3:** un marcador que no está en el libro lanza `RenderError`.

---

### Tarea T3.5: verificador (Implementador B · GPT-6 Luna)
**Ficheros:** `agent/verifier.py`. Tests: `tests/agent/test_verifier.py`.

**Interfaces:**
- `VerificationErrorCode` (StrEnum): `unknown_evidence`, `ref_mismatch_metric`, `ref_mismatch_entity`, `ref_mismatch_period`, `marker_without_ref`, `ref_without_marker`, `literal_digit`, `action_unknown_evidence`, `action_unknown_entity`, `lever_incoherent`.
- `VerificationIssue(code, claim_index | action_index, detail_es)`.
- `verify(answer, ledger, known_entities: frozenset[str]) -> VerificationReport(ok, issues)`.
- `prune_unverified(answer, report) -> AgentAnswer`:
  - quita los claims y las acciones con incidencias;
  - si el estado era `answered` y no queda ningún claim, devuelve una abstención `insufficient_data` sin causas ni acciones, respetando los validadores de `AgentAnswer`.
- **Excepciones de dígitos literales:** solo los tokens que coinciden **exactamente** con un id de `known_entities` o con una etiqueta de periodo válida del catálogo. Cualquier otro dígito (`20 %`, `3,5`, `W48` suelto o `cmp_99` inexistente) es `literal_digit`.
- **Coherencia de palancas:** cada `action.lever` debe pertenecer a la tabla de alguna de las `root_causes` de la respuesta.

**Criterios:**
- **CA-1 (propiedad, aceptación):** 200 respuestas válidas generadas al azar con semilla sobre un libro aleatorio → `ok=True` y sin incidencias.
- **CA-2 (propiedad, rechazo):** para cada código, se aplica a cada respuesta válida la mutación correspondiente (cambiar la métrica, la entidad o el periodo de un ref; meter un dígito; usar un id inexistente; poner una palanca de otra causa…) → `ok=False`, y el código esperado aparece en las incidencias.
- **CA-3:** la tabla de excepciones de dígitos se prueba en los dos sentidos (aceptados: `cmp_07` y `2026-W48`; rechazados: `cmp_99`, `W48` suelto, `48` y `2026-W48x`).
- **CA-4:** `prune_unverified` siempre devuelve un `AgentAnswer` válido (propiedad sobre respuestas mutadas), y la poda total da `insufficient_data`.
- **CA-5:** la tabla de palancas es igual a `DEFAULT_LEVERS` (test en `tests/`).

---

### Cierre de la Fase 3 (Orquestador)
- [ ] `make smoke` ampliado: sobre `sc_001` se ejecutan `compare_periods`, `decompose_metric` y `check_tracking`; se construye a mano un `AgentAnswer` válido con sus evidencias, se verifica (`ok`) y se renderiza.
- [ ] `SPEC.md`: convenciones de métrica, entidad y periodo, formato y tabla de palancas.
- [ ] Entregable, auditoría de Neon, YAGNI, MEMORY, diario de Obsidian y push/merge con visto bueno.

**Fuera de esta fase:** el bucle del agente, los proveedores LLM, la caché y las trazas JSONL (Fase 4); `run_sql` del agente B (Fase 5).
