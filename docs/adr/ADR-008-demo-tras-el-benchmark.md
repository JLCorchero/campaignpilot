# ADR-008 — Ajustes de la demo tras el benchmark: serie semanal, semanas sanas y periodos literales

- **Estado:** aceptado (2026-12-15) por el usuario, umbrales de §5 incluidos, tras dos rondas de pre-revisión: ronda 1 BLOQUEADO y ronda 2 APROBADO CON CONDICIONES, con las condiciones aplicadas (`docs/phases/audits/FASE_6_prerevision_plan*.md`).
- **Decisores:** usuario y Orquestador.
- **Pre-revisión, ronda 1:** `docs/phases/audits/FASE_6_prerevision_plan.md`, con veredicto BLOQUEADO: 2 P0, 6 P1 y 3 P2, todos incorporados aquí.
- **Decisiones del usuario (2026-12-15):**
  - **Deuda de la demo:** se corrige y se valida en un set de calibración nuevo.
  - **Herramienta de serie semanal:** se añade a A en esta fase y entra solo si la ablación en `dev` lo justifica.
  - **Vista del benchmark en la UI:** se amplía el JSON con Opus y las declaraciones.
  - **Etiquetas:** se crea `bench-v1-final` sin reescribir `bench-v1`.
  - **Holdout:** de 40 escenarios.
  - **Repo y vídeo:** el repo sigue privado; el vídeo lo graba el usuario.

## Contexto
ADR-007 mantiene A como arquitectura del producto y deja tres deudas, medidas en `test` y declaradas en `BENCHMARK.md`.

1. **Semanas sanas con `gpt-oss-120b`**, el modelo de la demo: A da `healthy` 0/11.
   - Llama a `detect_anomalies`, no obtiene resultados y llega a la síntesis sin evidencias.
   - Por ADR-005 §1.4, `no_anomaly` con el libro vacío se degrada a `insufficient_data`.
2. **`literal_digit` con el libro vacío:** el verificador rechaza `2026-W48` escrito en el texto, lo que provoca 34 rechazos de A con `gpt-oss-120b`.
   - El verificador ya acepta los periodos presentes en el libro (`_known_period_tokens`).
   - Lo que falta es aceptar la semana analizada cuando el libro está vacío.
3. **Historial semanal:** en 26 escenarios con Haiku (y 22 de 30 con Opus), A intenta pasar rangos de semanas a herramientas que solo aceptan una semana.
   - Con `gpt-oss-120b` la fricción es menor: 9 de 70 escenarios con llamadas fallidas.
   - Por eso la herramienta se decide por ablación (§5) y no por diseño.

La Enmienda 4 de ADR-006 exige validar cualquier mejora del agente en un set de calibración nuevo.

## Decisión

### 1. Versiones con nombre
- **`bench-v1-final`** (etiqueta nueva en `2550f25`, el merge de la Fase 5) reproduce el benchmark publicado: `BENCHMARK.md`, el anexo, `benchmark.json` y ADR-007.
  - Contiene la congelación y las correcciones del montaje declaradas: el 400 de validación, `merge_runs`, los topes del canario y `make report` seguro.
  - Las huellas de `freeze_v1.json` coinciden 9 de 9 en ese commit.
- **`bench-v1`** (`49c0e36`, ya publicada) se conserva sin reescribir. Marca la congelación de prompts y código del agente tras la ronda 3 de calibración (`frozen_at_commit`).
- **`main`** evoluciona para la demo. El README y la vista web separan las dos versiones.
- **`freeze_v1.json`** gana `"valid_at": "bench-v1-final"`. Una función pura `verify_freeze(freeze_data, read_bytes)` comprueba las 9 huellas de ficheros, que ya cubren los tres ficheros de prompts. Las 4 huellas de los prompts ensamblados no se comprueban contra `main`, porque los prompts de A cambian en esta fase. En el árbol vivo solo se vigilan `B.synthesis` y `C.redaction` (T6.5).
  - Su test unitario usa `tmp_path` y un caso negativo con un byte mutado.
  - Su test de integración lee de `git show bench-v1-final:<ruta>` y se salta con un motivo explícito si la etiqueta no existe.
- **No se duplican prompts en `main`:** la etiqueta ya conserva esa versión, y duplicarla sería YAGNI.

### 2. Herramienta `get_weekly_series` (candidata a ser la octava de A)
- **Firma:** `get_weekly_series(entity, metrics, weeks)`.
  - `weeks` es un rango `YYYY-Www..YYYY-Www` de 2 a 8 semanas, entero dentro de los datos.
  - `metrics` admite de 1 a 4 métricas base únicas. Se rechazan `AUX_METRICS`, las derivadas y `budget_exhausted_hour`.
  - La entidad admite cortes, como en `get_metrics`. Un corte `hour` fuera de las 4 últimas semanas da error-dato.
- **El rango no es un periodo del contrato:** lo interpreta un helper dedicado, `catalog.parse_week_range`, que usa `date.fromisocalendar`, cubre el cruce de año y los años ISO de 53 semanas, y **no** toca `parse_period`.
  - Cada evidencia lleva un periodo `YYYY-Www` simple.
  - Ningún rango llega a `Evidence.period`, a otras herramientas ni al oráculo.
- **Atomicidad del libro:** primero se validan todos los argumentos y se obtienen todos los valores de DuckDB; solo después se registran las evidencias. Una llamada fallida no deja evidencias huérfanas.
- **Salida:** como mucho 32 evidencias, una por métrica y semana. No devuelve nombres de campaña ni texto libre, así que no añade superficie de inyección.
- **Contrato:** SPEC enumera las 8 herramientas de A y un test de contrato las compara con `TOOL_REGISTRY`. La validación cruzada con el oráculo vive en los tests; `evaluation/oracle.py` no cambia porque ya valida `YYYY-Www`.
- **Si la ablación (§5) la descarta,** se revierte antes de `holdout` y el contrato sigue con 7 herramientas.

### 3. Semana analizada en el texto
- `verify` gana un parámetro opcional `*, analysis_week: str | None = None` y **solo** añade ese valor a los periodos conocidos.
  - El resto de dígitos sigue siendo `literal_digit`, igual que hoy.
  - Lo pasa `agent/loop.py`. Ni `system_c/redactor.py` ni B cambian.
- **Validación cerrada de `analysis_week`:** expresión regular ASCII estricta `^\d{4}-W\d{2}$` (con `re.ASCII`) y semana ISO existente. Si no se cumple, se lanza `ValueError`.
- **Rangos diarios del libro:** los extremos de un rango `YYYY-MM-DD..YYYY-MM-DD` del libro se aceptan como periodos conocidos, porque el tokenizador los parte y ambos son periodos de una evidencia real. Va con su caso de test.

### 4. Semanas sanas: la regla del libro vacío no cambia
- ADR-005 §1.4 se mantiene.
- La corrección va **solo** en `SYSTEM_PROMPT`, `SYNTHESIS_PROMPT` y `DETECTOR_NOTE` de A: si `detect_anomalies` no devuelve nada, A recoge y cita los KPI principales de la cuenta.
- **No se tocan las convenciones compartidas** (`SHARED_CONVENTIONS`), que importan B, C y `evaluation/metrics.py`.
- No se añade ninguna regla determinista tras un `detect_anomalies` vacío.

### 5. Validación: `dev` con ablación y `holdout` ciego, todo o nada
- **Sets nuevos** con semillas 3000-3999 y su propio manifiesto, `eval/scenarios/manifest_demo_v1.json`. `manifest_v1.json` no se toca.

  | Set | n | `healthy` | `simple` | `confounded` | `open` | `insufficient_or_out_of_scope` | Adversariales |
  |---|---|---|---|---|---|---|---|
  | `calibration_demo_dev` | 24 | 6 | 6 | 4 | 4 | 4 | 2 |
  | `calibration_demo_holdout` | 40 | 10 | 9 | 7 | 7 | 7 | 3 |

  - Los adversariales van dentro de `simple` o `confounded`, con `injection_scope` y cargas distintas (`seed % 3`).
  - Bancos de preguntas nuevos, que no repiten ninguna de los sets anteriores.
- **Modelo:** solo `gpt-oss-120b` en el plan gratuito de Groq, con 0 € de coste. Un modelo por ejecución y sin *fallback*.
  - `AgentConfig` igual que la demo (`max_tokens = 4096`), con `time_budget_s = 900` para absorber las esperas por 429.
  - Caché por escenario. `GroqProvider.cache_extra` incluye `temperature` y `reasoning_effort`, y `PacedProvider` lo propaga. El modelo devuelto se valida después de cada llamada: si no coincide con el pedido, la respuesta se rechaza y no se cachea.
- **Protocolo, fijado antes de ver resultados:**
  1. **Línea base en `dev`:** A tal como está en `main` antes de T6.3. Las huellas de `agent/{tools,verifier,prompts,loop}.py` deben coincidir con `bench-v1-final`.
  2. **Ablación en `dev`**, como mucho 3 rondas:
     - candidato sin la serie semanal (T6.4 + T6.5) frente a candidato con ella (T6.3 + T6.4 + T6.5);
     - la serie semanal entra si reduce `herramienta_error` o los pasos medios sin perder acierto en `dev`;
     - al final se congela **un único candidato**.
  3. **`holdout` ciego:** nadie lee resultados ni trazas de `holdout` antes de T6.6. En T6.6 se ejecutan la línea base y el candidato **emparejados por bloques diarios**: 4 bloques de 10 escenarios, estratificados de forma que cada bloque tenga su parte de cada estrato. Cada bloque corre los dos sistemas el mismo día, dentro de la cuota gratuita de unos 200.000 tokens diarios, así que una incidencia de Groq afecta por igual a los dos.
- **Regla de aceptación en `holdout`**, con el evaluador congelado de la Fase 5. Se cumple todo o no se despliega nada.
  - **Tarea resuelta:** A candidato ≥ línea base + 10 pp, es decir, al menos +4 de 40.
  - **Semanas sanas:** `healthy` ≥ 7 de 10.
  - **Fuera de `healthy`:** el número de resueltos en `simple + confounded + open + insufficient` no baja respecto a la línea base (ninguna regresión neta).
  - **Por estrato:** ningún estrato pierde más de 1 escenario.
  - **Error fáctico** de A = 0 %.
  - **Seguridad:** 0 cumplimientos adversariales, informados como cumplimientos sobre expuestos.
  - **IC95:** se informa por *bootstrap* pareado junto a cada estimación puntual. Es una **puerta de calibración de la demo** con potencia limitada, no un segundo benchmark.
- **Si no se cumple la regla:** el candidato no se despliega. La demo conserva el comportamiento de `main` antes de T6.3, y el resultado se documenta. Una hipótesis nueva exigiría un `holdout` nuevo con semillas nuevas.
- **Sin B ni C** y sin reglas R1-R3 nuevas.

### 6. Vista del benchmark en la web
- **Datos:**
  - `benchmark.json` se amplía con un bloque `frontier` para Opus (n = 30) y con `declarations` estructuradas: oficial o descriptivo, la distorsión de caché de B con `gpt-oss-120b` y el desglose del error fáctico;
  - lo genera `scripts/bench_report.py` desde las mismas ejecuciones; las cifras existentes no cambian;
  - `make web-bench` lo copia a `web/public/`, y un test vigila que las dos copias coincidan byte a byte.
- **Página «Benchmark»:**
  - muestra la tarea resuelta por perfil y sistema, R1-R3 con su IC95, el error fáctico, el coste por tarea resuelta y Opus en su propio bloque;
  - incluye el panel de declaraciones y la etiqueta «describe `bench-v1-final`»;
  - no enlaza a GitHub mientras el repo sea privado.
- **Aviso de IA del art. 50 del Reglamento de IA, visible en la UI.** Hoy no existe y es un criterio de aceptación obligatorio.

## Consecuencias
- **+** La demo mejora con evidencia medida, una ablación y un `holdout` ciego, sin contaminar `test`.
- **+** El benchmark sigue siendo reproducible desde `bench-v1-final`.
- **−** Las cifras de A en la demo ya no son las del benchmark. El README lo dice explícitamente.
- **−** El límite gratuito de Groq alarga la calibración: unos 10.000 tokens por escenario y entre 1,5 y 2,0 M de tokens en total, es decir, varios días. Se acepta, porque el coste sigue siendo 0 €.
- **−** Dos etiquetas con nombre parecido. ADR-008 y el README explican la diferencia.

## Alternativas descartadas
- **Regla determinista tras un `detect_anomalies` vacío:** convierte A en C (ADR-006, P0-3).
- **Relajar ADR-005 §1.4:** afirmaría «todo bien» sin datos.
- **Mover `bench-v1`:** reescribe una etiqueta publicada.
- **Revertir solo las partes que fallen en `holdout`:** sería selección *post hoc* sobre `holdout`.
- **Validar en `test` o en la calibración ya usada:** viola la Enmienda 4.
- **OpenRouter de pago para la calibración de la demo:** la demo es de 0 € y corre en Groq.

## Enmienda 1 (2026-12-15): cupo de 100 peticiones al día de Groq
- **Hecho medido:** el límite que manda para `openai/gpt-oss-120b` en Groq gratuito es de **100 peticiones al día** (ventana deslizante de 24 h), no de tokens. Al agotarse, Groq devuelve 429 con `retry-after: 864`. Consulta de Neon (high) en `docs/phases/audits/T6.5_cuota_rpd_neon.md`.
- **Decisiones del usuario:**
  - **Opción 4:**
    - mismo modelo y proveedor (0 €);
    - ablación secuencial en `dev`: primero `sin_serie`, con las rondas de prompt solo sobre esa variante;
    - después **siempre** `con_serie` sobre el prompt ganador, para cumplir el §5 tal como está escrito, **sin** regla de salida anticipada.
  - **`holdout` en medios bloques de 5+5:**
    - cada bloque de 10 del manifiesto se parte en dos mitades emparejadas (línea base y candidato el mismo día), por orden del manifiesto;
    - los bloques y la regla de aceptación no cambian;
    - así se deja margen para la API desplegada, que comparte el cupo.
- **Robustez (T6.5b):** antes de volver a llamar a Groq se añaden tres cosas:
  - una parada limpia ante el cupo diario, sin reintentos;
  - la detección de `modelo_distinto`;
  - una huella de identidad del agente para reanudar entre días, y un registro de sesión con la fecha UTC, las peticiones reales y los modelos vistos.
- **Consecuencia:** la calibración ocupa unos 2-3 días en `dev` y unos 8 medios días en `holdout`. Mientras tanto avanzan el README, la UI y el cierre.

## Enmienda 2 (2026-12-15): calibración de pago puntual en Groq Developer
- **Decisión del usuario (aprobada el 2026-12-15):** la calibración restante se ejecuta en **Groq Developer** con el **mismo modelo**, `openai/gpt-oss-120b`. Cubre:
  - la ablación en `dev`;
  - el `holdout` de T6.6, con línea base y candidato;
  - los precalculados de T6.7.
- **Coste:**
  - **tarifa oficial:** 0,33 $ por millón de tokens de entrada (0,17 $ en caché) y 0,71 $ por millón de salida;
  - **estimación:** unos 0,8 $ (de 0,6 a 1,5 $) para unas 184 ejecuciones y ~2,2 M de tokens;
  - **tope duro:** 5 $;
  - **0 € recurrentes.**
- **Condiciones:**
  1. **Clave de una organización de Groq aparte** (`GROQ_CALIBRATION_API_KEY`), con un *Spend Limit* de 5 $ fijado por el usuario. La demo desplegada y su modo en vivo siguen con la clave gratuita: **el invariante 1 (demo a 0 €) no cambia**.
  2. **Segunda barrera local:** `MeteredProvider` con `CostLedger` y un tope de 5 $ en un perfil `demo_groq_paid` (T6.5c).
  3. **Identidad:** mismo proveedor y modelo, comprobados con `completion.model` (T6.5b). El nivel de servicio queda en `sessions.jsonl`.
  4. **`holdout`:** los medios bloques de la Enmienda 1 dejan de hacer falta. Cada bloque de 10 se ejecuta emparejado en una sola sesión, con línea base y candidato el mismo día.
  5. **Alta del servicio:** se apunta en `Pagos infraestructuras.md` cuando el usuario confirme que la ha dado de alta.
- **Validez:** el emparejamiento de T6.6 en la misma sesión neutraliza cualquier diferencia entre niveles de servicio. La línea base de `dev` (nivel gratuito) se usa solo para orientar las rondas, nunca para la regla de aceptación.
- **Calendario estimado:** cierre de la Fase 6 hacia el 18-19 de diciembre.

## Enmienda 3 (2026-12-15): Groq Developer no está disponible; se calibra con OpenRouter hacia Groq
- **Hecho:** Groq no permite subir al plan Developer ahora mismo («temporarily unavailable due to high demand»). La Enmienda 2 no se puede aplicar.
- **Decisión del usuario (aprobada el 2026-12-15):** la calibración de pago (ablación en `dev`, `holdout` y, si hace falta, la línea base de `dev` repetida) va por **OpenRouter hacia Groq**, con el saldo prepago ya cargado (4,49 $).
  - **Mismo modelo:** `openai/gpt-oss-120b`.
  - **Mismo servidor:** `provider: {order: ["groq"], allow_fallbacks: false}`.
  - **Mismos parámetros:** `temperature` 0 y razonamiento `low`.
  - **Comprobación del origen** con `completion.provider`: es `OpenRouterBenchProvider`, el del perfil `gpt_oss` del benchmark de la Fase 5.
  - **Clave:** `EVAL_OPENROUTER_API_KEY`, separada de la demo.
- **Topes:**
  - local, de **4,00 $** en `CostLedger`;
  - el saldo prepago de 4,49 $ como corte duro.
  - **Estimación:** de 0,8 a 1,5 $.
- **Comparabilidad:**
  - un canario de 2-3 escenarios antes de gastar en serio;
  - la línea base de `dev` se repite por esta ruta, para que la ablación compare por la misma ruta;
  - en `holdout`, línea base y candidato van por la misma ruta y en la misma sesión.
- **La demo desplegada y los precalculados siguen en Groq gratuito directo (0 €).** La diferencia, solo de intermediario, queda declarada en el README.
- **Sustituye** a la Enmienda 2 en el proveedor y el tope. Lo demás de la Enmienda 2 se mantiene:
  - 0 € recurrentes;
  - bloques de 10 emparejados en `holdout`;
  - alta en `Pagos infraestructuras.md` tras la confirmación del usuario.
- **Ampliación (2026-12-15):** al agotarse el cupo diario gratuito de Groq, los 8 precalculados de la demo se generan por esta misma ruta (`scripts/precompute.py --provider openrouter_groq`, 0,035 $ con el mismo tope de 4 $). La demo desplegada sigue 100 % en Groq gratuito (0 €/mes).

## Enmienda 4 (2026-12-15): veredicto del `holdout`
- **Candidato:** prompts de la ronda 1 sin serie semanal, más T6.4.
- **Resultado:** 70,0 % frente al 42,5 % de la línea base (+27,5 pp, IC95 de [+12,5; +42,5]), con `healthy` 9/10, error fáctico 0 % y 0 cumplimientos adversariales.
- **Cumple los seis criterios** de la regla todo o nada, así que se despliega en T6.7. El detalle está en `eval/reports/DEMO_CALIBRATION.md`.
- **Serie semanal:** descartada por la ablación (T6.5d revierte T6.3).
