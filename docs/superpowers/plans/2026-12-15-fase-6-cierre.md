# Fase 6 — Demo mejorada, vista del benchmark, README, RGPD y Reglamento de IA, guion del vídeo (plan aprobado)

- **Rama:** `fase-6-cierre`. **ADR:** `docs/adr/ADR-008-demo-tras-el-benchmark.md` (propuesto, ronda 2).
- **Pre-revisión, ronda 1:** `docs/phases/audits/FASE_6_prerevision_plan.md` (BLOQUEADO). Sus P0, P1 y P2 están incorporados aquí, con las decisiones del usuario del 2026-12-15.
- **Terminado cuando:**
  - la demo está desplegada con el candidato validado en `holdout`, o se documenta por qué no;
  - la web tiene la vista del benchmark y el aviso del art. 50;
  - el README está completo;
  - el guion del vídeo está entregado;
  - `make check`, `make check-ui` y `make smoke` están en verde.
- **Coste:** 0 €. Sin proveedores de pago; la calibración de la demo usa Groq gratuito.
- **Fuera de alcance (decisión del usuario):** repo público y cierre público híbrido. El vídeo lo graba el usuario.

## Tickets

### T6.0 — Congelación ligada a `bench-v1-final` (carril completo; ruta protegida `eval/config/`)
- La etiqueta local `bench-v1-final` en `2550f25` ya está creada. Se sube con el visto bueno del usuario, en 5D.
- **Cambios:**
  - `freeze_v1.json` gana `"valid_at": "bench-v1-final"`;
  - función pura `verify_freeze(freeze_data, read_bytes)` en `evaluation/` que comprueba **solo las 9 huellas de ficheros** (que incluyen los tres ficheros de prompts). Los prompts de A cambian en esta fase, así que sus huellas ensambladas no se comprueban contra `main`.
- **Tests:**
  - unitario en `tmp_path`, con un caso negativo de un byte mutado;
  - de integración contra `git show bench-v1-final:<ruta>`, que se salta con un motivo explícito si la etiqueta no existe.
- **Test de `SYSTEM_PROMPT_SHA256`** (`tests/sql_agent/test_toolkit_loop.py`): pasa a comprobar que B no importa ni usa `SYSTEM_PROMPT` ni `SYNTHESIS_PROMPT` de A. Las convenciones compartidas sí son comunes y se mantienen.
- **Rutas protegidas autorizadas por el ticket:** `eval/config/freeze_v1.json`.

### T6.1 — Sets `calibration_demo_dev` (24) y `calibration_demo_holdout` (40)
- **Contenido:**
  - mezcla de ADR-008 §5 y semillas 3000-3999;
  - bancos de preguntas **nuevos** en `scenario_builder.py`;
  - los adversariales van en `simple` o `confounded`, con `injection_scope` y cargas distintas;
  - manifiesto propio, `eval/scenarios/manifest_demo_v1.json`.
- **Rutas protegidas autorizadas por el ticket:** `eval/scenarios/` (solo ficheros nuevos).
- **CA:**
  1. las semillas no se cruzan con calibración, `test` ni v0;
  2. ninguna pregunta se repite respecto a sets anteriores, normalizando el texto igual que en la Fase 5;
  3. la mezcla por estrato es exacta;
  4. la pregunta habla de síntomas y tiene validez semántica;
  5. los adversariales están dentro del alcance de la pregunta;
  6. `manifest_v1.json` y `test_v1.yaml` quedan intactos byte a byte;
  7. el manifiesto lleva hashes.

### T6.2 — Perfil `demo_groq` en el runner y línea base en `dev` (0 €)
- **Cambios:**
  - `PacedProvider` pasa de `scripts/precompute.py` a `src/campaignpilot/llm/`, con su test;
  - `run_bench` admite un perfil sin medidor de coste;
  - `load_eval_set` lee `manifest_demo_v1.json`;
  - `demo_groq` usa `AgentConfig(max_tokens=4096, time_budget_s=900.0)`.
- **`GroqProvider`** (`llm/providers.py`, fichero crítico) gana `cache_extra` y comprueba el modelo devuelto, como los proveedores de evaluación.
- **`demo_groq` vive en un registro separado** de los perfiles del benchmark. SPEC le dedica su propia línea y su propio test de contrato.
- **Línea base:** A sobre `dev`, desde el commit de T6.2, comprobando que las huellas de `agent/{tools,verifier,prompts,loop}.py` coinciden con `bench-v1-final`. Se registra en `eval/reports/DEMO_CALIBRATION.md`.
  - **Sobre `holdout` no se ejecuta nada en este ticket.**
- **CA (offline, con doble):**
  1. el perfil rechaza `test`, `calibration` y los sistemas B y C;
  2. no lee claves de evaluación;
  3. la reanudación no repite llamadas;
  4. `GroqProvider.cache_extra` incluye `temperature` y `reasoning_effort`, y cambiarlos cambia la clave; `PacedProvider` propaga `cache_extra`; un `completion.model` distinto del pedido se rechaza antes de cachearse;
  5. `PacedProvider` espera exactamente el intervalo y hace como mucho N reintentos ante un 429 (frontera negativa).

### T6.3 — `get_weekly_series` (carril completo; contrato)
- **Implementación** según ADR-008 §2:
  - `catalog.parse_week_range`, sin tocar `parse_period`;
  - atomicidad del libro;
  - SPEC enumera las 8 herramientas, con un test de contrato contra `TOOL_REGISTRY`;
  - se actualiza `tests/agent/test_tools_read.py`;
  - una línea en el prompt de A;
  - smoke ampliado.
- **CA:**
  1. **Número de semanas:** 2 y 8 se aceptan; 1, 9 y un rango invertido dan `ToolError`.
  2. **Calendario ISO:** cruce de año (`2025-W52..2026-W02`) y un año ISO de 53 semanas.
  3. **Datos:** un rango parcialmente fuera de los datos (`2026-W47..2026-W49`) da error-dato con 0 evidencias registradas, y el libro queda intacto.
  4. **Métricas:** vacías, duplicadas, más de 4, `AUX_METRICS`, derivadas y `budget_exhausted_hour` se rechazan.
  5. **Cortes:** se comportan como en `get_metrics`; un corte `hour` antes de las 4 últimas semanas da error-dato.
  6. **Evidencias:** una por métrica y semana, con periodo `YYYY-Www`; ningún rango en `Evidence.period`.
  7. **Oráculo:** coincide con la herramienta en los 24 escenarios de `dev` (validación cruzada en los tests).

### T6.4 — Semana analizada en el verificador (carril completo; `verifier.py` y `loop.py` son críticos)
- **Implementación** según ADR-008 §3: `verify(..., *, analysis_week=None)` y `loop.py` lo pasa. El redactor de C y B no cambian.
- **CA:** los casos frontera de la pre-revisión (P1-3):
  1. **Libro vacío** con `insufficient_data` u `out_of_scope`: `2026-W48`, la semana analizada, se acepta; `2026-W47` se rechaza.
  2. **`analysis_week` inválida**, que lanza `ValueError`: `"48"`, `"2026-W48/2026-W47"`, un rango diario, `"2025-W53"` y dígitos no ASCII.
  3. **Formas casi canónicas** que dan `literal_digit`: `2026-w48`, `2026-W4`, `2026-W048`, `2025-W53`, `2026-W53` ausente, `2026-02-30`, `2026-W48.5`, `2026-W48-01` y una comparación con el libro vacío.
  4. **Puntuación adyacente:** `2026-W48.`, `(2026-W48)` y `2026-W48,` se aceptan; en `2026-W48: 15 %`, el `15` se rechaza.
  5. **Rango diario del libro:** sus extremos se aceptan.
  6. **Cierre:** la propiedad de cierre de `prune_unverified` se mantiene con `analysis_week`.
  7. **Propiedad determinista:** con `random.Random(semilla)`, más de 200 cadenas con dígitos o periodos fuera del conjunto permitido dan siempre `literal_digit`.
- Smoke ampliado.

### T6.5 — Prompt de semanas sanas y ablación en `dev` (≤ 3 rondas)
- **Prompt:** solo se tocan `SYSTEM_PROMPT`, `SYNTHESIS_PROMPT` y `DETECTOR_NOTE` de A. Está **prohibido** modificar `SHARED_CONVENTIONS`.
- **Ablación:** candidato sin serie semanal (T6.4 + T6.5) frente a candidato con ella (T6.3 + T6.4 + T6.5), ambos en `dev`.
  - **Criterio de entrada de la serie:** reduce `herramienta_error` o los pasos medios sin perder acierto.
  - El auditor pre-revisa las hipótesis antes de cada ronda.
- **Resultado:** **un único candidato congelado**, con sus huellas registradas en `DEMO_CALIBRATION.md`. Si la serie queda fuera, se revierte T6.3 antes de T6.6.
- **CA (offline):**
  1. el doble guionado de `sc_006` da `no_anomaly` citando KPI;
  2. las preguntas abiertas no se rompen;
  3. las huellas de B y C no cambian.

### T6.6 — `holdout` ciego, todo o nada
- *(Enmienda 1 de ADR-008: cada bloque se ejecuta en dos mitades emparejadas de 5+5 escenarios, por el cupo de 100 peticiones al día de Groq.)*
- Línea base y candidato sobre `holdout`, emparejados en 4 bloques diarios estratificados de 10 escenarios cada uno, aplicando la regla de ADR-008 §5 con su IC95 por *bootstrap* pareado. El reparto de los bloques se fija en T6.1, con el manifiesto.
- Hasta ese momento nadie lee resultados ni trazas de `holdout`.
- **Resultado:** la sección final de `DEMO_CALIBRATION.md` y una enmienda de ADR-008 con el veredicto.
- **Si el candidato no cumple la regla,** no se despliega y la demo sigue con `main` antes de T6.3.

### T6.7 — Precalculados y despliegue
- Se regeneran los 8 precalculados con el agente desplegado (Groq, 0 €). El Orquestador los revisa uno a uno.
- `make space` y comprobación en producción: salud, precalculado y en vivo.
- **El despliegue requiere el visto bueno del usuario.**

### T6.8 — Vista del benchmark y aviso del art. 50 (carril completo; UI, `Makefile` y `scripts/bench_report.py`)
- **Datos:** `benchmark.json` gana el bloque `frontier` de Opus y las `declarations` (ADR-008 §6), con su test en `test_report.py`. Las cifras existentes no cambian, `prompt_echo_rate` incluido (se comprueba contra el JSON actual). **La regeneración se hace antes de T6.3 y T6.5**, porque `score_run` usa los prompts vivos de A.
- **`make web-bench`** copia el JSON a `web/public/`, con un test que compara las dos copias byte a byte.
- **Página «Benchmark»:**
  - tarea resuelta por perfil y sistema, R1-R3 con su IC95, error fáctico y coste por tarea resuelta;
  - Opus en su propio bloque (n = 30);
  - panel de declaraciones y la etiqueta «describe `bench-v1-final`»;
  - sin enlaces a GitHub.
- **Aviso de IA del art. 50**, visible en la app: se informa al usuario de que interactúa con un sistema de IA y de que las acciones requieren aprobación humana.
- **Skills:** `accessibility` (WCAG 2.2 AA) y `frontend-design`, subordinadas a la identidad de TU.3 (tokens y validador de paleta), más `seo` para Open Graph en `web/index.html`.
- **Tests con `node --test`, sin dependencias nuevas:** módulos puros `.ts` en `web/src/lib/` (parseo y validación del JSON, filas de la vista). `node` no importa `.tsx`, así que los componentes se cubren con `tsc -b` y con la verificación visual del Orquestador.
- **CA:**
  1. cada celda sale del JSON, sin literales;
  2. un JSON ausente o inválido muestra un estado de error sin romper la app;
  3. el aviso del art. 50 está presente;
  4. hay una tabla accesible;
  5. `make check-ui` está en verde.

### T6.9 — README, RGPD y Reglamento de IA (lo redacta el Orquestador)
- **Secciones:**
  - qué es, con enlaces a la demo (URL comprobada);
  - arquitectura;
  - resultados del benchmark;
  - `bench-v1-final` frente a la demo;
  - cómo reproducir;
  - stack y coste;
  - RGPD;
  - Reglamento de IA;
  - limitaciones y siguientes pasos.
- **CA:**
  1. cada cifra coincide con `BENCHMARK.md`, `DEMO_CALIBRATION.md` o `benchmark.json`;
  2. no aparecen nombres internos de agentes de orquestación;
  3. la sección de RGPD explica qué cambiaría con datos reales: base jurídica, minimización, encargado del tratamiento y transferencias internacionales;
  4. la sección del Reglamento de IA trata el riesgo limitado o mínimo, que el sistema está fuera del Anexo III, el art. 50 y `requires_human`;
  5. cada comando documentado se ejecuta;
  6. la separación entre `bench-v1-final` y la demo es explícita.

### T6.10 — Guion del vídeo
- **Entregable:** `docs/video/GUION.md`.
- **CA:**
  1. dura entre 110 y 130 s, con tiempos por plano;
  2. tiene 5 planos: demo en vivo, una cifra con su evidencia, una acción con aprobación humana, la vista del benchmark y el cierre;
  3. incluye el texto en pantalla.

### Cierre (5A-5D)
- **5A:**
  - test de contrato de la Fase 6 (8 herramientas de A, o 7 si la serie queda fuera, y el perfil `demo_groq`);
  - `FASE_6_ENTREGABLE.md`;
  - `make check`, `make check-ui` y `make smoke` tras el último commit;
  - `MEMORY.md` con el proyecto cerrado.
- **5B:** auditoría de cierre del auditor (`medium`) en un worker nuevo.
- **5C:** YAGNI y poda de `MEMORY.md`.
- **5D:**
  - merge y push, incluida la etiqueta `bench-v1-final`, con el visto bueno del usuario;
  - comprobación en vivo de Vercel y del Space;
  - notas de Obsidian.

## Flecos decididos
- **Desafío 2 de la auditoría de la Fase 5** (`test_independence` sobre `scripts/bench_*.py` y `calibrate_detector.py`): se cierra en T6.2, que ya toca el runner. Es una aserción más.
- **Open Graph y Twitter Card:** van en T6.8.

## Orden y dependencias
1. T6.0, T6.1 y T6.2, que incluye la línea base en `dev`.
2. T6.3 y T6.4, en paralelo.
3. T6.5, luego T6.6 y luego T6.7.
4. T6.8, T6.9 y T6.10 pueden empezar desde el principio. La parte de datos de T6.8 (regenerar `benchmark.json`) va **antes** de T6.3 y T6.5. T6.9 cierra las cifras de la demo después de T6.6.

## Riesgos
- **Cuota gratuita de Groq** (entre 1,5 y 2,0 M de tokens en total, con unos 200.000 diarios): caché, ritmo, reanudación y bloques diarios. Lleva varios días.
- **Sobreajuste a `dev`:** como mucho 3 rondas, `holdout` ciego y regla todo o nada fijada antes.
- **Potencia limitada con n = 40:** se declara y se informa el IC95.
