# Fase 5 — Agente B, set de escenarios, evaluación y benchmark A/B/C (plan)

- **Rama:** `fase-5-benchmark`. **ADR:** `docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md` (propuesto).
- **Terminado cuando:** `eval/reports/BENCHMARK.md` reproducible con `make bench` desde el manifiesto, ADR de decisión con R1-R4 resueltas y `make check` + `make smoke` en verde (offline).
- **Regla de gasto:** ningún ticket llama a un proveedor de pago hasta que el usuario apruebe ADR-006 y cargue el crédito. Todos los tests siguen offline con dobles deterministas.

## Orden y tickets

### T5.0 — Congelación previa de A, canario de pago y salvaguardas
- **Contenido:**
  - Quitar `pending_tool_turn` de la petición de síntesis (algunos proveedores de pago dan 400 con mensajes `tool` sin `tools`).
  - Semana sana: que A pueda responder `no_anomaly` (prompt y, si hace falta, regla determinista tras `detect_anomalies` vacío); se ajusta **solo** mirando `calibration`.
  - Proveedor `bench` con OpenRouter de pago: ruta fija (`provider.order` + `allow_fallbacks=false`), lectura de `EVAL_LLM_API_KEY` solo en `evaluation/` y contador de coste con corte al 80 % del tope.
  - Canario de 3 escenarios de calibración con Haiku 5.5 y con `gpt-oss-120b` (≈ 0,05 $).
- **Ficheros críticos (carril completo):** `agent/loop.py`, `agent/prompts.py`, `llm/providers.py` y `evaluation/`.
- **CA principales:**
  - la síntesis nunca lleva mensajes `tool` sin `tools`;
  - `sc_006` → `no_anomaly` con el doble guionado;
  - un test falla si `Settings`, `deploy/` o `src/campaignpilot/api/` mencionan `EVAL_LLM_API_KEY`;
  - el contador corta exactamente al cruzar el 80 % (frontera negativa).

### T5.1 — Set de escenarios completo (`calibration` + `test`)
- **Contenido:**
  - unos 70 escenarios de `test` con semillas 2000-2999, disjuntas de las de calibración;
  - mezcla de ADR-003 (simple 30 %, confundido 25 %, sana 15 %, insuficiente o fuera de alcance 15 %, abierta o compuesta 15 %);
  - adversarial como etiqueta ortogonal (≥ 5 en `test`, ≥ 8 en total);
  - ≥ 2 `tracking_loss` sutiles (P2 diferido de la Fase 2);
  - completar `calibration` con los estratos que le faltan (insuficiente o fuera de alcance, y abiertas);
  - `test_independence` inspecciona también `scripts/` (P2 diferido).
- **Rutas protegidas (autorización expresa del ticket):** `eval/scenarios/`.
- **CA principales:**
  - mínimo por estrato en `test`;
  - semillas disjuntas (test);
  - manifiesto del set con hash;
  - el subconjunto común de 30 para Opus queda fijado y estratificado en este ticket (antes de ver resultados).

### T5.2 — Agente B (text-to-SQL)
- **Contenido:**
  - mismo bucle propio y mismo contrato de salida (`AgentAnswer`: estado, causas, palancas y claims);
  - una sola herramienta `run_sql` sobre una conexión DuckDB **de solo lectura**;
  - solo `SELECT`/`WITH` (lista blanca sobre el árbol del parser de DuckDB, no regex);
  - tope de filas y de tiempo, y resultados devueltos como datos (salvaguarda de *injection*).
  - B escribe cifras literales: no usa el libro de evidencias ni el verificador (es el rival).
- **CA principales:**
  - rechazo de DDL/DML, `ATTACH`, `COPY`, `PRAGMA` y funciones de fichero (parametrizado, con caso negativo de cada una);
  - tope de filas exacto (frontera);
  - la salida valida contra el contrato.

### T5.3 — Sistema C con LLM redactor
- **Contenido:** el pipeline C existente decide estado, causas y palancas de forma determinista; el LLM solo redacta los claims con marcadores `{ev_N}` sobre las evidencias que C ya calculó, y el renderizador y el verificador de A se reutilizan.
- **CA principales:**
  - el LLM no puede cambiar estado, causas ni palancas (test con un doble que lo intenta);
  - C funciona con un redactor nulo (sin LLM) para aislar su parte determinista.

### T5.4 — Runner de evaluación y modo `bench`
- **Contenido:**
  - `make eval` (calibración) y `make bench` (`test`) desde el manifiesto;
  - un perfil por ejecución, caché por escenario y sistema, pausa y reanudación con 429;
  - en cada traza: modelo, proveedor de origen, precio, `git_sha` y semilla.
- **CA principales:**
  - reanudar no repite llamadas cacheadas;
  - cambiar de modelo a mitad de ejecución da error;
  - el runner es 100 % offline con el doble.

### T5.5 — Métricas, IC95 y `BENCHMARK.md`
- **Contenido:**
  - métricas de ADR-003 §4 y ADR-006 §3 (incluida la trazabilidad de cifras de B), *bootstrap* pareado con semilla fija y taxonomía de fallos;
  - evaluación de R1-R4 como funciones puras;
  - `BENCHMARK.md` y un JSON estático para la pestaña de la Fase 6.
- **CA principales:**
  - cada métrica con su tabla de casos (denominador 0, abiertas excluidas del acierto de causa, abstención);
  - *bootstrap* reproducible por semilla;
  - las reglas dan el veredicto esperado en casos sintéticos en ambos lados de cada umbral.

### T5.6 — Calibración y congelación
- **Contenido:**
  - ejecuciones con Haiku sobre `calibration` (máximo 3 iteraciones de prompts de A, B y C, por igual para los tres);
  - después, el commit de **congelación** con el hash de prompts, configuración y ADR-006 en el manifiesto.
- **Puerta:** visto bueno del usuario antes de ejecutar `test`.

### T5.7 — Ejecuciones de `test` y ADR de decisión
- **Contenido:**
  - Haiku (completo), `gpt-oss-120b` (completo) y Opus 5.5 (subconjunto, solo A y B);
  - `BENCHMARK.md` y ADR-007 con el veredicto de R1-R4, publicado tal cual salga.
  - Se actualizan los precalculados de la demo solo si el usuario lo decide (cambian los expected de TU.1).

## Diferidos que entran en esta fase
- Diversificar los generadores de propiedades del verificador y probar la poda parcial (Fase 3), en T5.5 o en un carril rápido.
- Alinear los tests de la Enmienda 1 de ADR-004 con el τ calibrado, en T5.1.
- La pregunta de Neon sobre `tracking_loss` en C (su margen reportado cae por la propia pérdida de medición) se responde en el análisis de `BENCHMARK.md`.

## Fuera de alcance
- La pestaña de Benchmark en la UI y `/api/eval/summary` (Fase 6).
- Demo de pago (Fase 6, solo con ADR).

## Asignación prevista
- **Opus:** T5.0 (crítico), revisión de todos los rojos y ADR-006/007.
- **GPT-6 Luna:** T5.1, T5.2, T5.4 y T5.5.
- **Haiku 5.5 (subagente):** piezas acotadas de T5.3 y T5.5 si se trocean.
- **Neon:** pre-revisión de este plan y de ADR-006 (`high`) y auditoría de cierre (`medium`, otro worker).
