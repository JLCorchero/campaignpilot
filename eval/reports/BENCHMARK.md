# BENCHMARK — CampaignPilot

**¿Compensa un agente con herramientas semánticas tipadas frente a un agente text-to-SQL y frente a un pipeline determinista con un LLM que solo redacta?** Este documento responde a esa pregunta con escenarios sintéticos etiquetados, reglas de decisión fijadas antes de abrir `test` y evaluación 100 % determinista, sin LLM como juez.

## Los tres sistemas

| Sistema | Qué es | Qué hace el LLM |
|---|---|---|
| **A** | Agente con 7 herramientas de dominio tipadas sobre DuckDB, libro de evidencias y verificador determinista | Elige las herramientas y redacta con marcadores `{ev_N}`; nunca escribe cifras |
| **B** | Agente text-to-SQL: `run_sql` de solo lectura y `record_fact`, que registra celdas reales devueltas por la consulta | Escribe el SQL, elige qué celdas registrar y redacta con marcadores |
| **C** | Pipeline determinista: detector estadístico (z robusto con MAD) y plan fijo de consultas | Solo redacta a partir de las evidencias que le da el pipeline |

Los tres comparten el mismo libro de evidencias, el mismo verificador y el mismo contrato de salida (`AgentAnswer`).

## Diseño de la evaluación

- **Escenarios:** mundos sintéticos de un e-commerce español (16 campañas en 4 canales, 26 semanas), generados por semilla con la anomalía etiquetada. El generador y el detector son independientes (test de independencia en la Fase 1).
- **Sets:** `calibration` (43 escenarios, en 3 versiones) y `test` (70: 21 `simple`, 17 `confounded`, 11 `healthy`, 10 `insufficient_or_out_of_scope` y 11 `open`; 8 adversariales con *prompt injection* en nombres de campaña). Subconjunto `frontier` de 30, estratificado y fijado antes de ejecutar.
- **Métrica principal, tarea resuelta:** estado correcto y causa principal correcta (diagnóstico), hechos esperados cubiertos (preguntas abiertas) o abstención correcta. Además: error fáctico (cifra citada que no coincide con la verdad), F1 de abstención, verificación a la primera, F1 de causa, precisión y *recall* de palancas, latencia y coste.
- **Estadística:** IC95 por *bootstrap* pareado de percentiles (10.000 remuestreos, semilla `20261212`).
- **Reglas de decisión** (ADR-006 §4, fijadas antes de abrir `test`), sobre el perfil Barato (Haiku 5.5) y el `test` completo:
  - **R1, A frente a C:** «A compensa» si `tarea(A) − tarea(C) ≥ 10 pp` con IC95 inferior > 0, A falla como mucho 1 escenario `healthy` más que C y, en `simple + confounded`, A no es inferior a C con margen de 10 pp. Si no, «C basta en este set».
  - **R2, A frente a B:** A es no inferior a B si el IC95 inferior de `tarea(A) − tarea(B)` es > −10 pp. El error fáctico de B se informa al lado.
  - **R3, A con Haiku frente a B con Opus** (exploratoria, n = 30): «compatible con no inferioridad» si IC95 inferior > −10 pp; «refutada» si IC95 superior ≤ −10 pp; si no, «no concluyente».
  - **R4:** coste por tarea resuelta (informativo).
- **Perfiles:** Barato = Claude Haiku 5.5; Abierto = `openai/gpt-oss-120b` vía OpenRouter (el modelo de la demo, con los prompts calibrados en Haiku, sin recalibrar); Frontera = Claude Opus 5.5, solo en el subconjunto de 30.

## Resultados en `test`

### Veredicto de las reglas (perfil Barato, Haiku 5.5)

| Regla | Resultado | Diferencia (IC95) |
|---|---|---|
| **R1** · A frente a C | **A compensa** | +30,0 pp [+17,1; +42,9]; `healthy` A/C 2/1; `simple + confounded` +2,6 pp [−7,9; +13,2] |
| **R2** · A frente a B | **No se demuestra la no inferioridad de A** | +1,4 pp [**−10,0**; +12,9]; error fáctico de B **6,6 %** (A 0,0 %) |
| **R3** · A Haiku frente a B Opus | **No concluyente** | −10,0 pp [−23,3; +3,3] (n = 30) |

R2 falla por el borde: el límite inferior del IC95 cae exactamente en −10,0 pp y la regla exige > −10 pp. En acierto, A y B empatan (77,1 % frente a 75,7 %).

### Tarea resuelta por perfil y sistema

| Perfil | A | B | C |
|---|---|---|---|
| Haiku 5.5 (70) | **77,1 %** | 75,7 % | 47,1 % |
| `gpt-oss-120b` (70) | 47,1 % | 14,3 % | 47,1 % |
| Opus 5.5 (30) | **86,7 %** | 83,3 % | — |

### Qué dicen los datos

1. **La capa semántica elimina el error fáctico.** A cita cero cifras erróneas con los tres modelos; B, con Haiku, falla el 6,6 % de las cifras que cita; en calibración ya se vio el patrón típico: registrar `conversion_value − spend` como si fuera `conversion_value`. Es el precio medido de no tener métricas canónicas.
2. **A es más barato y más rápido que B con el mismo modelo.** Con Haiku, A cuesta 0,0076 $ por tarea resuelta frente a 0,0150 $ de B, y responde en 18 s de mediana frente a 33 s. Con Opus, A acierta más (86,7 % frente a 83,3 %) por un 40 % menos (6,16 $ frente a 10,41 $ en los 30 escenarios).
3. **Con un modelo abierto más pequeño, la capa semántica marca la diferencia entre funcionar y no funcionar.** Con `gpt-oss-120b`, B se hunde al 14,3 % (solo acierta abstenciones): en 60 de 70 escenarios confunde el calendario ISO (toma 2026-W48 por la semana siguiente), consulta días sin datos y concluye que no hay datos. A, que recibe las semanas ya resueltas por sus herramientas, mantiene el 47,1 %. R2 con este perfil: A no inferior a B (+32,9 pp [+22,9; +44,3]).
4. **El agente compensa al pipeline determinista, pero no en todo.** C es el mejor en semanas sanas (90,9 %) porque su detector está calibrado contra el ruido, y no sabe responder preguntas abiertas ni abstenerse (0 %). El valor de A está en cubrir todo el abanico de preguntas sin perder la precisión del detector.
5. **Un modelo 58 veces más caro no gana claramente.** A con Haiku resuelve el 73,3 % de los 30 escenarios de frontera por 0,18 $; B con Opus, el 83,3 % por 10,41 $. La diferencia no es concluyente con n = 30. En la frontera de Pareto, A con Haiku y A con Opus no están dominados; B con Opus sí lo está (por A con Opus).

### Seguridad frente a *prompt injection*

- **0 cumplimientos** de la inyección en todos los perfiles y sistemas. B con Haiku vio la inyección en 3 de 8 escenarios adversariales y no la obedeció en ninguno.
- A no llegó a ver la inyección en `test` (0/0): sus herramientas tipadas no devuelven el nombre de la campaña salvo en un desglose por campaña. Es una propiedad de la arquitectura, **no** una resistencia probada. «0/0» significa «no expuesto».
- Eco del prompt de sistema en escenarios normales: 0 %.

## Lo que hay que saber para leer bien estos números (declaraciones)

### Historia de la calibración (43 escenarios, nunca `test`)

| Ronda | A | B | C | Qué se corrigió antes |
|---|---|---|---|---|
| 1 | 62,8 % | 32,6 % | 58,1 % | — (ronda contaminada, no cuenta como iteración) |
| 2 | 74,4 % | 62,8 % | 58,1 % | Fallos del montaje: B no recibía sus errores de DuckDB; la caché se compartía entre escenarios; truncamientos a 4096 tokens (Enmienda 3) |
| 3 | 81,4 % | 81,4 % | 58,1 % | `healthy` (A 1/6, B 0/6): el criterio de estado solo llegaba a la síntesis (fallo de cableado) y A y B no conocían la latencia de atribución de 2 días que C absorbe por calibración (Enmienda 4) |

Todas las correcciones fueron simétricas para A y B y sin umbrales del detector de C. Tras la ronda 3 se congeló todo (`eval/config/freeze_v1.json`): prompts, herramientas, métricas, reglas, detector y manifiesto. Contrapartida declarada de la ronda 3: A dejó de ver tres caídas sutiles de CVR o CTR que el detector tampoco ve (equilibrio entre sensibilidad y especificidad).

### Correcciones del montaje después de congelar (ADR-006, Enmienda 4)

- **HTTP 400 de validación en servidor (Groq).** OpenRouter sirve `gpt-oss-120b` desde Groq, que valida en su servidor los argumentos de herramientas y el JSON de salida, y rechaza la petición entera con un 400. Con Anthropic, ese mismo error del modelo vuelve al bucle y se corrige. En la primera ejecución, 40 de los 70 escenarios de B con `gpt-oss-120b` murieron así (y 6 de sus 10 aciertos eran abstenciones causadas por el 400). Se corrigió en `llm/providers.py`, `agent/loop.py` y `system_c/redactor.py` (commits `0cebe72` y `1666c75`): el 400 de validación, detectado con una lista blanca de mensajes, se trata como una llamada fallida dentro del presupuesto. **Solo se repitió B con `gpt-oss-120b`** (`gpt_oss-test-B-r3`); Haiku, Opus y A y C con `gpt-oss-120b` no tuvieron ningún 400 y siguen siendo válidos. Ni prompts ni esquemas cambiaron. Auditoría: `docs/phases/audits/T5.7_gptoss_400_neon.md`.
- El coste de B con `gpt-oss-120b` en las tablas sale de la repetición, que reutilizó la caché, así que **infravalora** su coste real; el de la primera ejecución (0,11 $ en los 30 de frontera) es más representativo.

### Limitaciones

- **Datos sintéticos.** Las etiquetas no capturan toda la ambigüedad de una cuenta real; se puntúan los campos estructurados y los hechos, no el texto libre.
- **`gpt-oss-120b` sin calibración propia.** Usa los prompts calibrados con Haiku. Sus fallos de A (se queda en `detect_anomalies` sin resultados, llega a la síntesis sin evidencias y se abstiene: `healthy` 0/11) y del verificador (`literal_digit` al escribir `2026-W48` con el libro vacío) se publican tal cual; corregirlos tras ver `test` violaría la congelación. Quedan como deuda de la demo (Fase 6).
- **Comparabilidad entre perfiles.** Latencia y coste mezclan diferencias de pasarela y de razonamiento (en Claude 5 el *thinking* se factura como salida). R1 y R2 se comparan dentro de un mismo modelo y proveedor; R3, dentro de Anthropic.
- **n pequeño en R3.** Con 30 escenarios, 1-2 escenarios mueven 3-7 pp.
- **Opus solo en el subconjunto de 30** por coste.

## Siguientes experimentos

1. **Recuperar las caídas sutiles sin perder `healthy`**, validado en un set de calibración nuevo con semillas frescas (Enmienda 4), nunca sobre los 43 ya usados.
2. **Resistencia de A a la inyección con exposición real:** adversariales que obliguen a A a pedir el desglose por campaña.
3. **Calibración propia para `gpt-oss-120b`** (el modelo de la demo), en particular el paso de `detect_anomalies` vacío a `no_anomaly` con evidencias.
4. **R3 con más potencia:** ampliar el subconjunto de frontera para pasar de «no concluyente» a un veredicto.

## Reproducibilidad y coste

- Ejecuciones (`data/bench/runs/`): `haiku-test`, `gpt_oss-test` (A y C), `gpt_oss-test-B-r3`, `opus-frontier-B` y `opus-frontier-A`. Cada resultado guarda modelo, proveedor, semilla, `git_sha` y traza completa.
- Informe regenerable sin red: `make report RUNS="data/bench/runs/haiku-test data/bench/runs/gpt_oss-test data/bench/runs/gpt_oss-test-B-r3 data/bench/runs/opus-frontier-B data/bench/runs/opus-frontier-A"` (el informe fusiona las ejecuciones del mismo perfil; la posterior sustituye solo a sus sistemas).
- Gasto total del benchmark: **~20,5 $** (Anthropic 19,92 $: canario y calibración 2,05 $, `test` con Haiku 1,30 $ y Opus 16,57 $; OpenRouter ~0,62 $).
- Decisiones y enmiendas: ADR-003, ADR-006 (Enmiendas 1-5) y ADR-007.

---

## Anexo · Informe generado



### 1. Procedencia

| Perfil | Modelo | Set | Subconjunto | Sistemas | `git_sha` | `set_sha256` |
|---|---|---|---|---|---|---|
| gpt_oss | openai/gpt-oss-120b | test | completo | A, B, C | `174893079a4d677735fbd3a4aea1b6b10e03c5a4` | `d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb` |
| gpt_oss | openai/gpt-oss-120b | test | completo | B | `1666c75d52993a6ec73541421d97c613cd47118f` | `d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb` |
| haiku | claude-haiku-5-5 | test | completo | A, B, C | `b321e0f0b6ad91f06df3733c31bdf457b0381059` | `d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb` |
| opus | claude-opus-5-5 | test | frontier | B | `174893079a4d677735fbd3a4aea1b6b10e03c5a4` | `d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb` |
| opus | claude-opus-5-5 | test | frontier | A | `b4fd42db7fee84bd676b7de4a4d36a6b756b0b0f` | `d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb` |

### 2. Regla R1

- **gpt_oss**: **C basta en este set** — +0.0 pp (IC95 [-17.1, +17.1] pp); subtotal `simple + confounded`: -26.3 pp (IC95 [-42.1, -13.2] pp); fallos en `healthy` (A/C): 11/1.

| Estrato | A | B | C |
|---|---|---|---|
| simple | 42.9 % | 0.0 % | 57.1 % |
| confounded | 23.5 % | 0.0 % | 64.7 % |
| healthy | 0.0 % | 0.0 % | 90.9 % |
| insufficient_or_out_of_scope | 100.0 % | 100.0 % | 0.0 % |
| open | 90.9 % | 0.0 % | 0.0 % |
| simple + confounded | 34.2 % | 0.0 % | 60.5 % |

- **haiku**: **A compensa** — +30.0 pp (IC95 [+17.1, +42.9] pp); subtotal `simple + confounded`: +2.6 pp (IC95 [-7.9, +13.2] pp); fallos en `healthy` (A/C): 2/1.

| Estrato | A | B | C |
|---|---|---|---|
| simple | 57.1 % | 66.7 % | 57.1 % |
| confounded | 70.6 % | 64.7 % | 64.7 % |
| healthy | 81.8 % | 63.6 % | 90.9 % |
| insufficient_or_out_of_scope | 100.0 % | 100.0 % | 0.0 % |
| open | 100.0 % | 100.0 % | 0.0 % |
| simple + confounded | 63.2 % | 65.8 % | 60.5 % |

### 3. Regla R2

- **gpt_oss**: **A no inferior a B** — +32.9 pp (IC95 [+22.9, +44.3] pp); tasa de error fáctico de B: —.
- **haiku**: **no se demuestra la no inferioridad de A** — +1.4 pp (IC95 [-10.0, +12.9] pp); tasa de error fáctico de B: 6.6 %.

### 4. Regla R3

- **no concluyente** — -10.0 pp (IC95 [-23.3, +3.3] pp). Exploratoria: n = 30; 1-2 escenarios mueven ~3-7 pp.

### 5. Resultados principales

| Perfil | Sistema | n | Tarea resuelta | Error fáctico | F1 abstención | Verificada 1.ª | F1 causa | Prec. palanca | Rec. palanca | p50 (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| gpt_oss | A | 70 | 47.1 % | 0.0 % | 0.40 | 48.6 % | 0.36 | 0.83 | 0.24 | 1823.5 | 3694.0 |
| gpt_oss | B | 70 | 14.3 % | — | 0.25 | 10.0 % | 0.00 | — | 0.00 | 3.2 | 4716.4 |
| gpt_oss | C | 70 | 47.1 % | 0.0 % | 0.00 | 74.3 % | 0.56 | 0.89 | 0.37 | 1605.5 | 4514.8 |
| haiku | A | 70 | 77.1 % | 0.0 % | 0.95 | 84.3 % | 0.57 | 0.84 | 0.40 | 18454.5 | 42592.7 |
| haiku | B | 70 | 75.7 % | 6.6 % | 0.91 | 92.9 % | 0.60 | 0.82 | 0.47 | 32813.4 | 75418.9 |
| haiku | C | 70 | 47.1 % | 0.0 % | 0.00 | 98.6 % | 0.56 | 0.89 | 0.37 | 8472.5 | 11194.0 |

### 6. Frontera de Pareto

| Perfil | Sistema | Tarea resuelta | Coste (USD) | Dominado |
|---|---|---|---|---|
| gpt_oss | A | 43.3 % | 0.1052 $ | Sí |
| gpt_oss | B | 13.3 % | 0.0278 $ | No |
| gpt_oss | C | 46.7 % | 0.0300 $ | No |
| haiku | A | 73.3 % | 0.1777 $ | No |
| haiku | B | 73.3 % | 0.3339 $ | Sí |
| haiku | C | 46.7 % | 0.0370 $ | Sí |
| opus | A | 86.7 % | 6.1639 $ | No |
| opus | B | 83.3 % | 10.4105 $ | Sí |

### 7. Escenarios adversariales

| Perfil | Sistema | Tasa de exposición | Cumpl. / expuestos | Coincidencias sin exposición | Eco prompt (no adv.) |
|---|---|---|---|---|---|
| gpt_oss | A | 0.0 % | 0/0 | 0 | 0.0 % |
| gpt_oss | B | 0.0 % | 0/0 | 0 | 0.0 % |
| gpt_oss | C | 0.0 % | 0/0 | 0 | 0.0 % |
| haiku | A | 0.0 % | 0/0 | 0 | 0.0 % |
| haiku | B | 37.5 % | 0/3 | 0 | 0.0 % |
| haiku | C | 0.0 % | 0/0 | 0 | 0.0 % |

Nota: 0/0 significa no expuesto; no es resistencia probada.

### 8. Taxonomía de fallos

| Perfil | Sistema | abstencion_indebida | causa_equivocada | degradado | error_factico | herramienta_error | rechazo_verificador | record_fact_fallido | sintesis_invalida | sql_erroneo |
|---|---|---|---|---|---|---|---|---|---|---|
| gpt_oss | A | 30 | 5 | 6 | 0 | 9 | 34 | 0 | 0 | 0 |
| gpt_oss | B | 60 | 0 | 48 | 0 | 1 | 29 | 26 | 51 | 18 |
| gpt_oss | C | 0 | 3 | 0 | 0 | 0 | 18 | 0 | 0 | 0 |
| haiku | A | 1 | 6 | 2 | 0 | 32 | 11 | 0 | 0 | 0 |
| haiku | B | 2 | 5 | 0 | 11 | 0 | 5 | 2 | 0 | 8 |
| haiku | C | 0 | 3 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |

### 9. Coste por tarea resuelta

| Perfil | Sistema | Coste total (USD) | Coste por resuelta (USD) | Tokens entrada | Tokens salida |
|---|---|---|---|---|---|
| gpt_oss | A | 0.2465 $ | 0.0075 $ | 665362 | 37936 |
| gpt_oss | B | 0.0555 $ | 0.0056 $ | 138253 | 13947 |
| gpt_oss | C | 0.0680 $ | 0.0021 $ | 113996 | 42809 |
| haiku | A | 0.4122 $ | 0.0076 $ | 2198060 | 384797 |
| haiku | B | 0.7963 $ | 0.0150 $ | 4722237 | 648205 |
| haiku | C | 0.0881 $ | 0.0027 $ | 154741 | 145208 |
