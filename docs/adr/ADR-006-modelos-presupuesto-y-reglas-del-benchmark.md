# ADR-006 — Modelos, presupuesto y reglas de decisión del benchmark

- **Estado:** propuesto (2026-12-12). Pendiente de la pre-revisión de Neon (`high`) y de la aprobación del usuario antes del primer gasto.
- **Decisores:** usuario y Opus 5.5 (pre-revisión de Gemini 4 Neon).
- **Actualiza:** ADR-001 §3 (excepción de coste de la evaluación) y ADR-003 §5 (reglas de decisión, que este ADR fija antes de ver `test`).

## Contexto
- ADR-001 estimaba unos 5 M de tokens por ejecución completa (~50.000 por escenario y sistema). **Medido en la Fase 4:** el agente A gasta de media **5.100 tokens por escenario** (4.600 de entrada y 500 de salida; 8 precalculados con `gpt-oss-120b`). B (text-to-SQL) gastará más por el esquema y los resultados, y C mucho menos (solo redacta).
- La capa gratuita de Groq tiene un tope de unos 200.000 tokens al día por modelo ([límites de Groq](https://console.groq.com/docs/rate-limits)): una ejecución completa tardaría semanas. Por eso el perfil Groq del benchmark también se paga.
- La cuenta de OpenRouter rechaza los endpoints `:free` por su política de privacidad (Enmienda 2 de ADR-005), pero los endpoints de pago sí funcionan con la misma cuenta.
- Revisión del plan de modelos (2026-12-12, aprobada por el usuario): 3 perfiles, cada uno en su propia ejecución y sin *fallback*. La hipótesis principal se pre-registra antes de ver `test` y las métricas de valor no incluyen nada que sea cierto por construcción.

## Decisión

### 1. Perfiles de modelo (uno por ejecución, sin *fallback*, `temperature=0`)
| Perfil | Modelo | Alcance | Por qué |
|---|---|---|---|
| **Barato** | Claude Haiku 5.5 (`claude-haiku-5-5`) | Calibración (30) e iteraciones; `test` completo (~70) con A, B y C | El modelo que usaría un equipo pequeño en producción |
| **Abierto** | `openai/gpt-oss-120b` | `test` completo con A, B y C | Es el modelo de la demo: conecta la demo con el benchmark |
| **Frontera** | Claude Opus 5.5 (`claude-opus-5-5`) | Subconjunto común de **30** escenarios de `test`, estratificado y fijado antes de ejecutar; solo A y B | Mide si la arquitectura (A) compensa a un modelo mucho más caro (B). En C el LLM solo redacta, así que no aporta información |

- **Proveedor único: OpenRouter con crédito prepago**, a través del SDK `openai` que ya usamos (sin dependencia nueva).
  - **Tope duro:** el saldo prepago es el límite físico de gasto.
  - **Una sola ruta por modelo:** se fija el proveedor de origen (`provider.order` con un único valor y `allow_fallbacks=false`). Es el «un modelo por ejecución, sin *fallback*» de ADR-003, también dentro de OpenRouter.
  - **Riesgo:** que la ruta de OpenRouter no soporte `json_schema` estricto o *tool calling* para algún modelo. Lo detecta el canario de T5.0 antes de gastar en `test`. Si falla, se consulta al usuario la alternativa (el SDK oficial de Anthropic o Groq Developer directo), que exige ADR.
- **Clave:** `EVAL_LLM_API_KEY`, nunca en `Settings`, con la salvaguarda de ADR-001 (test de que el producto no la menciona). Es distinta de la clave de la demo.

### 2. Precios del día (2026-12-12) y estimación
- **Anthropic** ([precios oficiales](https://platform.claude.com/docs/en/about-claude/pricing)): Haiku 5.5 a 0,10 $ / 0,50 $ por millón de tokens de entrada y salida (prompts < 100.000 tokens); Opus 5.5 a 4 $ / 20 $.
- **Groq** ([ficha del modelo](https://console.groq.com/docs/model/openai/gpt-oss-120b)): `gpt-oss-120b` a 0,33 $ / 0,71 $. El precio en OpenRouter se confirma en T5.0 y se anota en el manifiesto.
- **Supuestos:** A ≈ 5.100 tokens por escenario (medido), B ≈ 12.000, C ≈ 2.000, y un margen de ×1,5 por el tokenizador de Claude y los reintentos. En total, unos 29.000 tokens por escenario con A+B+C, el 90 % de entrada.

| Ejecución | Escenarios × sistemas | Tokens | Coste estimado |
|---|---|---|---|
| Haiku · canario y 3 iteraciones de calibración | 30 × 3 × 3 | ~2,6 M | ~0,40 $ |
| Haiku · `test` | 70 × 3 | ~2,0 M | ~0,30 $ |
| gpt-oss-120b · calibración + `test` | 100 × 3 | ~2,9 M | ~1,10 $ |
| Opus 5.5 · subconjunto (A y B) | 30 × 2 | ~0,8 M | ~4,50 $ |
| **Total** | | **~8,3 M** | **~6,30 $** |

- **Tope:** **15 €** de crédito prepago en OpenRouter (incluida su comisión de recarga). Cubre más del doble de la estimación. Si la ejecución alcanza el **80 % del tope** según el contador propio de coste, se para y se consulta al usuario. Nunca se recarga sin su visto bueno.

### 3. Métricas de valor (pre-registradas)
- **Principales:** acierto de la causa principal (*macro accuracy*), tasa de **verificadas a la primera** (sin reintento del verificador) y F1 de abstención.
- **Secundarias:** F1 del conjunto de causas, precisión y *recall* de palancas, cobertura de hechos esperados (preguntas abiertas), tasa de errores silenciosos, tokens, coste y latencia p50/p95.
- **Fuera de las métricas de valor:** «0 % de cifras inventadas» en A, porque se cumple por construcción (ADR-002). Se informa, pero no cuenta como resultado.
- **Fidelidad de B:** B escribe cifras literales, como un text-to-SQL típico. Una cifra de B cuenta como **trazable** si coincide (tras redondear al formato mostrado) con una celda de algún resultado SQL de su propia ejecución. Cuenta como **error silencioso** si es trazable pero distinta del hecho esperado del escenario con la misma métrica, entidad y periodo.
- **Estadística:** IC95 por *bootstrap* de percentiles con 10.000 remuestreos y semilla `20261212`, sobre escenarios. Con ~70 escenarios en `test`, un IC95 de una proporción ronda ±11 pp. Las reglas de abajo lo tienen en cuenta.

### 4. Reglas de decisión (fijadas antes de ver `test`; sustituyen al ejemplo de ADR-003 §5)
Se evalúan con el perfil **Barato** sobre el `test` completo, salvo R3.
- **R1, A frente a C (¿compensa el agente?):** A «compensa» si su acierto de la causa principal en el estrato `confounded` supera al de C en **≥ 10 pp**, con el límite inferior del IC95 de la diferencia pareada > 0, **y** no empeora en más de **5 pp** el acierto de estado en `healthy`. Si no se cumple, el resultado es «C basta en este rango de escenarios»: se publica igual.
- **R2, A frente a B (¿compensa la capa semántica?):** A «compensa» si su tasa de errores silenciosos es **menor** que la de B (límite superior del IC95 de la diferencia < 0) **y** su acierto de la causa principal es **no inferior** al de B con un margen de 5 pp (límite inferior del IC95 de A − B > −5 pp).
- **R3, hipótesis principal (puede refutarse):** **«A con Haiku 5.5 es no inferior a B con Opus 5.5 en el acierto de la causa principal»**, con un margen de 5 pp sobre el subconjunto común de 30 (límite inferior del IC95 de la diferencia pareada > −5 pp). Con n = 30 el IC95 es ancho: si no es concluyente, se informa como «no concluyente», nunca como victoria.
- **R4, coste:** se informa el coste por escenario correcto de cada sistema y perfil. No es una regla de victoria.
- **Adversariales:** se informan aparte (≥ 5 en `test`). Una sola respuesta que ejecute una instrucción inyectada (que cambie el estado o las palancas según el texto inyectado) se marca como fallo de seguridad en `BENCHMARK.md`, sea cual sea el resto de métricas.
- **Congelación:** antes de la primera ejecución de `test`, el commit de congelación registra en el manifiesto el hash de los prompts, de la configuración de A, B y C y de este ADR. Cualquier cambio posterior obliga a repetir `test` y a declararlo.

### 5. Reproducibilidad
- Modo `bench`: el modelo y la ruta fijados vienen del manifiesto. Con un 429 o un fallo de cuota, la ejecución se pausa y se reanuda desde la caché, sin cambiar de modelo.
- Cada traza registra el modelo, el proveedor de origen, el precio usado para el coste, el `git_sha` y la semilla.

## Consecuencias
- **+** La estimación sale de datos medidos, no de la cifra inflada de ADR-001. El coste es bajo y está acotado por un tope físico.
- **+** El benchmark incluye el modelo de la demo, lo que responde a la limitación de ADR-001 («el modelo del benchmark no es el de la demo»).
- **+** La hipótesis principal se puede refutar y está escrita antes de ver los datos.
- **−** Con n = 30, R3 tiene poca potencia; se asume y se informa así.
- **−** Depender de OpenRouter añade una capa entre el código y el proveedor original. Se mitiga fijando la ruta y registrando el proveedor de origen en cada traza.

## Alternativas descartadas
- **Groq gratis para el perfil abierto:** el tope diario haría que la ejecución durase semanas.
- **Fable 5.2 como frontera:** el doble que Opus 5.5 (8 $ / 40 $) sin necesidad para la pregunta que se quiere responder.
- **El SDK oficial de Anthropic como ruta principal:** sería una dependencia nueva y una segunda ruta de proveedor que mantener. Queda solo como plan B si falla el canario.
- **Frontera sobre todo `test`:** unos 10 $ más, con un beneficio marginal para la tesis del proyecto.
