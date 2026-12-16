# ADR-002 — Arquitectura del agente (enfoque A) y rivales B y C

- **Estado:** aceptado (2026-12-05, visto bueno del usuario)
- **Decisores:** usuario y el orquestador (pre-revisión de un auditor independiente, dos rondas)

## Contexto
El agente debe diagnosticar el rendimiento de campañas sin inventar cifras. Muchos portfolios de «chat con tus datos» usan text-to-SQL, y ahí una cifra puede estar «respaldada» por un SQL erróneo sin que nada lo detecte. Además, el proyecto tiene que demostrar cuándo un agente aporta algo frente a un pipeline fijo.

## Decisión

### Enfoque A (producto)
1. **Herramientas de dominio tipadas** (entrada y salida en Pydantic, nunca SQL libre):
   - `get_metrics`
   - `compare_periods` (incluye `delta_abs` y `delta_pct`)
   - `aggregate`, que agrupa por día de la semana, hora, canal, campaña o dispositivo
   - `decompose_metric`, que reparte la variación del CPA y del ROAS por factores
   - `budget_pacing`
   - `check_tracking`, que compara las conversiones de plataforma con los pedidos de la tienda
   - `detect_anomalies`, el detector del baseline
2. **Libro de evidencias.** Cada número que devuelve una herramienta se registra como `Evidence(evidence_id, metric, entity, period, value, unit)`.
3. **Sin aritmética en el LLM.** Las herramientas devuelven ya calculados todos los derivados que puede necesitar una respuesta.
4. **Contrato de salida** `AgentAnswer` (ver `SPEC.md`). Los claims usan `text_template` con marcadores `{ev_N}` y no llevan cifras literales.
   - La semana sana **no** es una `RootCause`: se expresa con `status="no_anomaly"` y `root_causes=[]`.
   - **No existe la palanca `no_action`:** «no hacer nada» es `actions=[]`.
   - `Action.requires_human` es `Literal[True]`, obligatorio y sin valor por defecto, para que aparezca en `required` del esquema estricto.
   - Ambas decisiones se tomaron tras la pre-revisión del auditor del plan de la Fase 0.
5. **Renderizador determinista.** Sustituye cada marcador por el valor del libro, con su unidad y escala.
6. **Verificador determinista.** Comprueba cuatro cosas:
   - que cada referencia exista y coincida en métrica, entidad y periodo;
   - que no haya dígitos literales fuera de los marcadores, salvo una lista cerrada de excepciones (identificadores de entidad del esquema y etiquetas de periodo);
   - que cada acción cite alguna evidencia;
   - que la palanca sea coherente con la causa, según una tabla fija.

   Si falla, hace 1 reintento con el error explicado. Si vuelve a fallar, elimina los claims no verificados o se abstiene.
7. **Bucle.**
   - `max_steps` y presupuesto de tokens y tiempo por pregunta.
   - Un turno de herramientas separado del turno final de síntesis estructurada.
   - Política de degradación explícita.
   - Las salidas de herramientas se tratan como datos, nunca como instrucciones.
8. **Trazas** en JSONL por paso: herramienta, argumentos, latencia, tokens, veredicto del verificador, modelo y proveedor.

### Rivales del benchmark
- **B, text-to-SQL:** el mismo bucle y el mismo contrato, pero con una única herramienta `run_sql(query, period)` sobre DuckDB, de solo lectura y con tiempo límite.
  - **Libro de evidencias para B:** cada celda numérica del resultado se registra como `Evidence`, con estos campos:
    - `metric`: el alias de la columna, que debe ser un nombre de métrica del esquema; si no lo es, la celda no se registra;
    - `entity`: los valores de las columnas de dimensión de esa fila, unidos;
    - `period`: el periodo declarado en la llamada.
  - Se aplican **las mismas reglas del verificador** que a A. Así B no falla por formato, y sus errores de SQL aparecen como **errores silenciosos** (cifras verificadas pero distintas del hecho esperado), que es justo lo que se quiere medir.
- **C, pipeline fijo:** detector y reglas deterministas que eligen estado, causas y palancas. Después, llamadas fijas a las herramientas de A según la causa (`check_tracking`, `budget_pacing` o `compare_periods`; en semana sana, `compare_periods` sobre `all`), que pueblan un libro de evidencias real. El LLM solo redacta los claims con `{ev_N}`: no ve la pregunta, no puede cambiar el diagnóstico, tiene como máximo 2 intentos y, si fallan, se usa una plantilla determinista.
  - *Enmienda (T5.3, 2026-12-13):* **C ignora la pregunta** (ADR-004). Ante preguntas abiertas o fuera de alcance no devuelve `out_of_scope`: responde con su diagnóstico de la semana o con `no_anomaly`. Es una limitación conocida que el benchmark mide en los estratos `open` e `insufficient_or_out_of_scope` (ADR-006, guarda de R1).

## Consecuencias
- **+** Una superficie de error pequeña y comprobable. Toda cifra mostrada es trazable hasta una consulta.
- **+** Una historia de entrevista clara: por qué no text-to-SQL, cómo funciona el verificador y cuándo no hace falta un agente.
- **−** Es menos flexible ante preguntas no previstas. Se mitiga en A con `aggregate` y con la abstención `out_of_scope`; C no se abstiene (ver la enmienda de T5.3).
- **−** Las herramientas tienen que anticipar los derivados, así que hay más superficie de código en la Fase 3.
- **Resultado esperado y aceptado de antemano:** C puede empatar o ganar en los casos canónicos, y con menos coste. El valor de A se mide en los escenarios confundidos, *ad hoc* y de dos causas (ADR-003).

## Alternativas descartadas
- **B como producto:** la verificación es débil (el SQL puede ser correcto en sintaxis y erróneo en semántica), hay riesgo de inyección y es el patrón más visto.
- **C como producto:** no hay decisión del agente, así que no sirve para un perfil de AI Engineer.
- **SQL libre como válvula de escape dentro de A:** reintroduce los problemas de B. Queda solo en B.
- **Verificar cifras escritas por el LLM con regex sobre texto libre:** da falsos rechazos con fechas, identificadores y escalas. Lo sustituyen los marcadores.

## Limitaciones aceptadas del verificador (Fase 3, 2026-12-06)
El verificador no entiende la prosa. Valida referencias, dígitos, numerales escritos con letra, acciones y palancas, pero **no** detecta:
- un marcador citado con otro sentido («el CVR fue {ev_ctr}»);
- una dirección invertida («subió» junto a un delta negativo).

Lo mitigan la métrica declarada en cada ref y el renderizador, que pone signo explícito a todo `delta_pct`, `delta_abs` y `contrib_*`. La Fase 5 lo mide como «error silencioso».
