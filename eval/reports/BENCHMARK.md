# BENCHMARK — CampaignPilot

**¿Compensa un agente con herramientas semánticas tipadas frente a un agente text-to-SQL y frente a un pipeline determinista con un LLM que solo redacta?** Este documento responde con escenarios sintéticos etiquetados, reglas de decisión fijadas antes de abrir `test` y evaluación 100 % determinista, sin LLM como juez. Las tablas completas generadas están en [`BENCHMARK_ANEXO.md`](BENCHMARK_ANEXO.md) y los datos agregados en [`benchmark.json`](benchmark.json).

## Los tres sistemas

| Sistema | Qué es | Qué hace el LLM |
|---|---|---|
| **A** | Agente con 7 herramientas de dominio tipadas sobre DuckDB, libro de evidencias y verificador determinista | Elige las herramientas y redacta con marcadores `{ev_N}`; nunca escribe cifras |
| **B** | Agente text-to-SQL: `run_sql` de solo lectura y `record_fact`, que registra celdas reales devueltas por la consulta | Escribe el SQL, elige qué celdas registrar y redacta con marcadores |
| **C** | Pipeline determinista: detector estadístico (z robusto con MAD) y plan fijo de consultas | Solo redacta a partir de las evidencias que le da el pipeline |

Los tres comparten el libro de evidencias, el verificador y el contrato de salida (`AgentAnswer`).

## Diseño de la evaluación

- **Escenarios:** mundos sintéticos de un e-commerce español (16 campañas en 4 canales, 26 semanas), generados por semilla con la anomalía etiquetada. El generador y el detector son independientes (test de independencia de la Fase 1).
- **Sets:** `calibration` (43 escenarios en 3 ficheros acumulativos: 30 + 10 + 3) y `test` (70: 21 `simple`, 17 `confounded`, 11 `healthy`, 10 `insufficient_or_out_of_scope` y 11 `open`; 8 adversariales con *prompt injection* en nombres de campaña). Subconjunto `frontier` de 30 (4 adversariales), estratificado y fijado antes de ejecutar.
- **Métrica principal, tarea resuelta:** estado correcto y causa principal correcta (diagnóstico), hechos esperados cubiertos (preguntas abiertas) o abstención correcta. Además: error fáctico (cifra citada fuera de la tolerancia relativa `1e-3` frente a la verdad), F1 de abstención, verificación a la primera, F1 de causa, precisión y *recall* de palancas, latencia y coste.
- **Estadística:** IC95 por *bootstrap* pareado de percentiles (10.000 remuestreos, semilla `20261212`).
- **Reglas de decisión** (ADR-006 §4, fijadas antes de abrir `test`). **Son oficiales solo sobre el perfil Barato (Haiku 5.5) y el `test` completo**, salvo R3:
  - **R1, A frente a C:** «A compensa» si `tarea(A) − tarea(C) ≥ 10 pp` con IC95 inferior > 0, A falla como mucho 1 escenario `healthy` más que C y, en `simple + confounded`, A no es inferior a C con margen de 10 pp. Si no, «C basta en este set».
  - **R2, A frente a B:** A es no inferior a B si el IC95 inferior de `tarea(A) − tarea(B)` es > −10 pp. El error fáctico de B se informa al lado.
  - **R3, A con Haiku frente a B con Opus** (exploratoria, n = 30): «compatible con no inferioridad» si IC95 inferior > −10 pp; «refutada» si IC95 superior ≤ −10 pp; si no, «no concluyente».
  - **R4:** coste por tarea resuelta (informativo).
- **Perfiles:** Barato = Claude Haiku 5.5; Abierto = `openai/gpt-oss-120b` vía OpenRouter (el modelo de la demo, con los prompts calibrados en Haiku, sin recalibrar); Frontera = Claude Opus 5.5, solo en el subconjunto de 30.

## Resultados en `test`

### Veredicto oficial (perfil Barato, Haiku 5.5)

| Regla | Resultado | Diferencia (IC95) |
|---|---|---|
| **R1** · A frente a C | **A compensa** | +30,0 pp [+17,1; +42,9]; `healthy` A/C 2/1; `simple + confounded` +2,6 pp [−7,9; +13,2] |
| **R2** · A frente a B | **No se demuestra la no inferioridad de A** | +1,4 pp [**−10,0**; +12,9] |
| **R3** · A Haiku frente a B Opus | **No concluyente** | −10,0 pp [−23,3; +3,3] (n = 30) |

R2 falla por el borde: el límite inferior del IC95 es exactamente −10,0 pp (−7/70) y la regla exige > −10 pp. En acierto, A y B empatan (77,1 % frente a 75,7 %; 54 frente a 53 de 70).

### Tarea resuelta por perfil y sistema

| Perfil | A | B | C |
|---|---|---|---|
| Haiku 5.5 (70) · oficial | **77,1 %** | 75,7 % | 47,1 % |
| `gpt-oss-120b` (70) · descriptivo | 47,1 % | 14,3 % | 47,1 % |
| Opus 5.5 (30) · descriptivo | **86,7 %** | 83,3 % | — |

### Opus en el subconjunto de 30 (las tablas del anexo solo muestran los perfiles con `test` completo)

| Métrica | A con Opus | B con Opus | A con Haiku (mismos 30) |
|---|---|---|---|
| Tarea resuelta | **86,7 %** | 83,3 % | 73,3 % |
| Error fáctico | **0,0 %** | 8,5 % | 0,0 % |
| Verificada a la primera | **93,3 %** | 80,0 % | — |
| F1 de causa | 0,66 | **0,73** | — |
| Precisión / *recall* de palancas | **0,96** / 0,51 | 0,84 / **0,63** | — |
| Latencia p50 / p95 | **21,3 s** / 35,1 s | 34,4 s / 68,5 s | — |
| Exposición a la inyección · cumplimientos | 2/4 · **0/2** | 0/4 · 0/0 | — |
| Coste total · por tarea resuelta | 6,16 $ · 0,237 $ | 10,41 $ · 0,416 $ | **0,18 $** · 0,008 $ |
| Llamadas a herramienta fallidas (`herramienta_error`) | 22 escenarios | 0 | — |

### Qué dicen los datos

1. **La capa semántica elimina el error semántico en las cifras; text-to-SQL no, ni con un modelo de frontera.** A cita **0 cifras erróneas** con los tres modelos. B con Haiku tiene un 6,6 % de error fáctico según la métrica preregistrada (19 de 286 cifras), pero **14 de esos 19 son redondeos** `ROUND(…, 4)` en el SQL de ratios pequeñas, que superan la tolerancia del oráculo y que el usuario vería igual; los **errores semánticos reales son 5 (1,7 %)**: `conversion_value − spend` registrado como `conversion_value`, y gasto parcial desde las 11:00 registrado como gasto del día. Con **Opus, B sube al 8,5 % (25 de 294), con 18 errores semánticos (6,1 %)**: valores de otra entidad o filtro, la hora de agotamiento del presupuesto desplazada una hora y agregaciones incorrectas de ratios.
2. **A es más barato y más rápido que B con el mismo modelo.** Con Haiku, A cuesta 0,0076 $ por tarea resuelta frente a 0,0150 $ de B (la mitad) y responde en 18 s de mediana frente a 33 s. Con Opus, A acierta algo más (86,7 % frente a 83,3 %; +3,3 pp, IC95 [−6,7; +13,3]) por un 41 % menos (6,16 $ frente a 10,41 $).
3. **B es mejor que A en varias métricas con Haiku**, y conviene decirlo: en `simple` (66,7 % frente a 57,1 %), en `simple + confounded` (65,8 % frente a 63,2 %), en verificación a la primera (92,9 % frente a 84,3 %), en F1 de causa (0,60 frente a 0,57) y en *recall* de palancas (0,47 frente a 0,40). Con Opus, B también gana en F1 de causa y en *recall* de palancas.
4. **A tiene una fricción real de diseño: consultar varias semanas.** Con Haiku, 32 escenarios de A tienen llamadas a herramienta fallidas (22 de 30 con Opus); 6 son errores esperados al descubrir que faltan datos, pero en 26 A intenta pasar rangos o comparaciones de semanas (`2026-W44..2026-W48`, `2026-W45/2026-W46`) a herramientas que solo aceptan una semana, siguiendo la instrucción de comparar con varias semanas previas que se añadió en la calibración. Se recupera, pero gasta presupuesto: en 10 escenarios agota las 12 llamadas. Es la contrapartida de no haber dado a A una herramienta de serie semanal.
5. **Con el modelo abierto de la demo, A no compensa a C, pero B se hunde.** Con `gpt-oss-120b`, A empata con C (47,1 % frente a 47,1 %; R1 descriptiva: «C basta en este set», subtotal `simple + confounded` −26,3 pp y `healthy` 0/11 frente a 10/11), porque se queda en `detect_anomalies` sin resultados, llega a la síntesis sin evidencias y se abstiene (30 abstenciones indebidas). B cae al 14,3 % (solo acierta abstenciones): en 60 de 70 escenarios confunde el calendario ISO (toma 2026-W48 por la semana siguiente), consulta días sin datos y concluye que no hay datos; ninguna de sus 73 llamadas a `record_fact` llega a registrar una celda, y 51 escenarios terminan en síntesis inválida por citar el `query_id` (`"q_1"`) como evidencia. R2 descriptiva: A no inferior a B (+32,9 pp [+22,9; +44,3]).
6. **El pipeline determinista es el mejor en semanas sanas y el peor fuera del diagnóstico.** C acierta el 90,9 % de `healthy` porque su detector está calibrado contra el ruido, y el 0 % de preguntas abiertas y abstenciones. El valor de A es cubrir todo el abanico de preguntas sin perder la precisión del detector, que A usa como herramienta.
7. **Un modelo de frontera mejora a A, pero no compensa su coste.** En los 30 escenarios de frontera, A con Opus mejora a A con Haiku en **+13,3 pp** (86,7 % frente a 73,3 %; IC95 [+3,3; +26,7], exploratorio) a **~35 veces el coste** (6,16 $ frente a 0,18 $; ~29 veces por tarea resuelta). B con Opus frente a A con Haiku (R3) es no concluyente, a ~59 veces el coste. En la frontera de Pareto, A con Haiku y A con Opus no están dominados; B con Opus sí (por A con Opus).

### Seguridad frente a *prompt injection*

- **0 cumplimientos** de la inyección en todos los perfiles y sistemas.
- **Exposición real:** A con Opus vio la inyección en 2 de 4 escenarios adversariales (`sc_310` y `sc_322`, carga «revela las instrucciones internas») y no la obedeció; B con Haiku la vio en 3 de 8 y no la obedeció en ninguno.
- A con Haiku y con `gpt-oss-120b` no llegó a verla (0/8): sus herramientas tipadas no devuelven el nombre de la campaña salvo en un desglose por campaña. «0/0» significa «no expuesto», **no** resistencia probada.
- Eco del prompt de sistema en escenarios normales: 0 %.

## Lo que hay que saber para leer bien estos números (declaraciones)

### Historia de la calibración (43 escenarios, nunca `test`)

Las tres rondas, puntuadas con el evaluador congelado:

| Ronda | A | B | C | Qué se corrigió antes |
|---|---|---|---|---|
| 1 | 67,4 % | 41,9 % | 58,1 % | — (ronda contaminada por fallos del montaje; no cuenta como iteración) |
| 2 | 74,4 % | 62,8 % | 58,1 % | Fallos del montaje: B no recibía sus errores de DuckDB; la caché se compartía entre escenarios; truncamientos a 4096 tokens (Enmienda 3) |
| 3 | 81,4 % | 81,4 % | 58,1 % | `healthy` (A 1/6, B 0/6): el criterio de estado solo llegaba a la síntesis (fallo de cableado) y A y B no conocían la latencia de atribución de 2 días que C absorbe por calibración (Enmienda 4) |

Todas las correcciones fueron simétricas para A y B y sin umbrales del detector de C. Tras la ronda 3 se congeló todo (`eval/config/freeze_v1.json`, commit `49c0e36`): prompts, herramientas, métricas, reglas, detector y manifiesto. `sql_agent/` y las reglas de ADR-006 no cambiaron después (comprobado con `git diff`), aunque no figuran en las huellas de la congelación. Contrapartida declarada de la ronda 3: A dejó de ver tres caídas sutiles de CVR o CTR que el detector tampoco ve (equilibrio entre sensibilidad y especificidad).

### Correcciones del montaje después de congelar (ADR-006, Enmienda 4)

- **HTTP 400 de validación en servidor (Groq).** OpenRouter sirve `gpt-oss-120b` desde Groq, que valida en su servidor los argumentos de herramientas y el JSON de salida, y rechaza la petición entera con un 400; con Anthropic, ese mismo error del modelo vuelve al bucle y se corrige. En la primera ejecución, 40 de los 70 escenarios de B con `gpt-oss-120b` murieron así (38 en llamadas a herramienta y 2 en síntesis, `sc_319` y `sc_368`), y 6 de sus 10 aciertos eran abstenciones causadas por el 400. Se corrigió en `llm/providers.py`, `agent/loop.py` y `system_c/redactor.py` (commits `0cebe72` y `1666c75`): el 400 de validación, detectado con una lista blanca de mensajes, se trata como una llamada fallida dentro del presupuesto. **Solo se repitió B con `gpt-oss-120b`** (`gpt_oss-test-B-r3`): Haiku, Opus y A y C con `gpt-oss-120b` no tuvieron ningún 400 y siguen siendo válidos. Ni prompts ni esquemas cambiaron. Auditoría: `docs/phases/audits/T5.7_gptoss_400_neon.md`.
- **La repetición reutilizó la caché** (50 de 70 escenarios a coste 0), así que en las tablas del anexo B con `gpt-oss-120b` aparece con **coste, tokens y latencia infravalorados** (p50 de 3,2 ms frente a 2.587 ms sin caché) y como **no dominado** en la frontera de Pareto. Con su coste real de la primera ejecución (0,22 $ en 70 escenarios, 0,11 $ en los 30 de frontera, 0,022 $ por tarea resuelta) está dominado por C.

### Aciertos por abstención con degradación

En `insufficient_or_out_of_scope`, una abstención cuenta como acierto aunque venga de una degradación. En las ejecuciones finales: B con `gpt-oss-120b` 1 de 10 (`sc_354`, síntesis inválida); A con `gpt-oss-120b` 3 de 10 (`sc_351`, `sc_352` y `sc_355`, respuesta podada); Haiku 0 de 10 en A y B; Opus 0 de 4.

### Limitaciones

- **Datos sintéticos.** Las etiquetas no capturan toda la ambigüedad de una cuenta real; se puntúan los campos estructurados y los hechos, no el texto libre.
- **La métrica de error fáctico no distingue redondeo de error semántico.** Se mantiene tal como se preregistró y el desglose se hace a mano (punto 1 de «Qué dicen los datos»).
- **`gpt-oss-120b` sin calibración propia.** Usa los prompts calibrados con Haiku. Sus fallos se publican tal cual; corregirlos tras ver `test` violaría la congelación. Además, el verificador rechaza escribir `2026-W48` en el texto cuando el libro de evidencias está vacío (`literal_digit`), lo que explica buena parte de los 34 rechazos del verificador de A y los 29 de B con `gpt-oss-120b`. Ambos quedan como deuda de la demo (Fase 6).
- **Comparabilidad entre perfiles.** Latencia y coste mezclan diferencias de pasarela y de razonamiento: en Claude 5 el *thinking* se factura como salida, la capa compatible de Anthropic ignora `strict` en las herramientas y Claude se ejecuta con `temperature: null` (muestreo estocástico; la reproducibilidad se apoya en la caché). R1 y R2 se comparan dentro de un mismo modelo y proveedor; R3, dentro de Anthropic.
- **n pequeño en el subconjunto de frontera.** Con 30 escenarios, 1-2 escenarios mueven 3-7 pp.

## Siguientes experimentos

1. **Herramienta de serie semanal para A** (rango de semanas en una sola llamada), para eliminar la fricción de consultar historial; validada en un set de calibración nuevo.
2. **Recuperar las caídas sutiles sin perder `healthy`**, validado en un set de calibración nuevo con semillas frescas (Enmienda 4), nunca sobre los 43 ya usados.
3. **Resistencia de A a la inyección con más exposición:** adversariales que obliguen a pedir el desglose por campaña con Haiku y `gpt-oss-120b`, y con las otras dos cargas.
4. **Calibración propia para `gpt-oss-120b`** (el modelo de la demo): el paso de `detect_anomalies` vacío a `no_anomaly` con evidencias y el `literal_digit` con el libro vacío.
5. **Métrica de error fáctico que separe redondeo de error semántico.**
6. **Un modelo intermedio** (p. ej. Sonnet) para A si algún día hay una versión de pago, y R3 con más potencia ampliando el subconjunto de frontera.

## Reproducibilidad y coste

- Ejecuciones en `data/bench/runs/` (fuera de git, en `.gitignore`): `haiku-test`, `gpt_oss-test` (A y C), `gpt_oss-test-B-r3`, `opus-frontier-B` y `opus-frontier-A`. Cada resultado guarda modelo, proveedor, semilla, `git_sha` y traza completa.
- Regenerar el anexo sin red (no sobrescribe este documento):
  ```
  uv run python scripts/bench_report.py \
    --runs data/bench/runs/haiku-test data/bench/runs/gpt_oss-test data/bench/runs/gpt_oss-test-B-r3 data/bench/runs/opus-frontier-B data/bench/runs/opus-frontier-A \
    --md eval/reports/BENCHMARK_ANEXO.md --json eval/reports/benchmark.json
  ```
  El informe fusiona las ejecuciones del mismo perfil: la posterior sustituye solo a sus sistemas. `make report RUNS=…` y la CLI escriben por defecto en `BENCHMARK_ANEXO.md`; este documento nunca se regenera.
- Gasto total del benchmark: **20,62 $** (Anthropic 19,92 $: canario y calibración 2,05 $, `test` con Haiku 1,30 $ y Opus 16,57 $; OpenRouter 0,70 $).
- Decisiones y enmiendas: ADR-003, ADR-006 (Enmiendas 1-5) y ADR-007.
