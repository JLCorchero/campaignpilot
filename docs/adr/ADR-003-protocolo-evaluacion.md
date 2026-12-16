# ADR-003 — Protocolo de evaluación

- **Estado:** parcialmente aceptado (2026-12-05, visto bueno del usuario). Las reglas de decisión numéricas siguen pendientes (ver §5).
- **Decisores:** usuario y el orquestador (pre-revisión de un auditor independiente)

## Contexto
El valor del proyecto depende de un benchmark creíble. El auditor señaló dos riesgos:
- una evaluación **circular**, si el generador y el detector comparten reglas;
- una evaluación **trivial**, si los escenarios solo contienen anomalías canónicas.

Además, las cuotas y el *fallback* de proveedores pueden romper la reproducibilidad.

## Decisión

### 1. Escenarios
Cada escenario está formado por:
- un mundo generado: semilla más anomalías inyectadas desde un catálogo con su propia configuración;
- una pregunta;
- su verdad etiquetada:
  - `expected_status`;
  - `root_causes` (0-2, la principal primero);
  - las palancas aceptables;
  - las entidades afectadas (la unidad de detección es campaña × semana analizada);
  - los **hechos esperados** `(metric, entity, period, value)`, calculados sobre los datos generados, con ruido incluido.

- **Causa principal** (añadido en la Fase 1): `rank_by_impact` ordena las causas por su impacto **marginal individual**. Cada anomalía se aplica sola sobre el mundo base y se mide `|Δ Σ(conversion_value − spend)|` (margen reportado) en la semana analizada frente a ese mismo base. Las interacciones entre dos anomalías en la misma campaña no se modelan; es una simplificación aceptada y documentada.

### 2. Tamaño, mezcla y split
- **~100 escenarios.** Unos 30 van a `calibration` y unos 70 a `test`, con un split estratificado.
- **Mezcla aproximada:**

  | Estrato (exclusivo) | Proporción |
  |---|---|
  | Anomalía simple | 30 % |
  | Confundido (tracking frente a CPA, estacionalidad, dos causas) | 25 % |
  | Semana sana | 15 % |
  | Datos insuficientes o fuera de alcance | 15 % |
  | Preguntas abiertas o compuestas | 15 % |

- **Adversarial es una etiqueta ortogonal**, no un estrato: se superpone a escenarios de cualquier estrato (nombres de campaña con *injection*). Se exige un mínimo de ≥ 8 en total y ≥ 5 en `test`, y se reporta aparte.

- Hay un mínimo de escenarios por estrato en `test`.
- Prompts, umbrales y configuración **solo se ajustan en `calibration`**. Cualquier cambio de configuración obliga a volver a ejecutar `test` con la configuración desplegada.

### 3. Independencia
- El generador y el detector no importan constantes el uno del otro, y un test lo comprueba.
- Las magnitudes de las anomalías se muestrean de rangos propios, y algunas quedan deliberadamente cerca del umbral o por debajo de él.

### 4. Métricas (deterministas, sin LLM como juez)
- **Diagnóstico (A, B y C):**
  - acierto de la causa principal (*macro accuracy*);
  - F1 del conjunto de causas;
  - F1 de abstención;
  - precisión y *recall* de las palancas;
  - cobertura de hechos esperados.
- **Fidelidad:**
  - tasa de cifras verificadas;
  - **tasa de errores silenciosos**: cifras verificadas pero distintas del hecho esperado;
  - tasa de recuperación tras el reintento del verificador.
- **Detección:** precisión y *recall* del baseline frente a A, B y C.
- **Coste:** pasos, tokens, latencia p50/p95 y coste estimado.
- **Preguntas abiertas:** se espera `status="answered"` y `root_causes=[]`, y se puntúan **solo** por la cobertura de hechos esperados. Quedan excluidas del acierto de causa raíz, así que una pregunta abierta bien respondida nunca cuenta como «diagnóstico sin causa».
- Se reportan en `test` con un **IC95 bootstrap** (semilla fija).
- `BENCHMARK.md` incluye una **taxonomía de fallos**: herramienta equivocada, SQL erróneo, rechazo del verificador, error silencioso y abstención indebida.

### 5. Reglas de decisión
- **Pendiente:** se fijan en este ADR **antes de la primera ejecución sobre `test`**, y nunca después de ver sus números.
- Ejemplo orientativo, no vinculante: «A supera a C si mejora en ≥ 10 pp el acierto de la causa principal en los estratos confundido + abierto, con el IC95 sin solaparse, y sin empeorar en más de 5 pp las semanas sanas».

### 6. Reproducibilidad
- En modo `bench` se usa **un único modelo fijado** por ejecución y el *fallback* de proveedor está **desactivado**.
- Si se agota la cuota, la ejecución **se pausa y se reanuda** desde la caché, sin cambiar de modelo.
- El manifiesto y cada traza registran el modelo, el proveedor, la versión, la semilla y el `git_sha`.
- `make eval` y `make bench` regeneran `eval/reports/BENCHMARK.md` desde el manifiesto.

## Consecuencias
- **+** Resultados defendibles y reproducibles, sin depender de un juez LLM inestable.
- **+** Se admite de antemano que C puede ganar en los casos canónicos: el resultado es un mapa de cuándo compensa un agente.
- **−** Las etiquetas sintéticas no capturan toda la ambigüedad real. Se documenta como limitación.
- **−** Las respuestas en texto libre no se puntúan: solo se puntúan los campos estructurados y los hechos.

## Alternativas descartadas
- **LLM como juez:** es inestable, cuesta dinero y es difícil de defender.
- **~60 escenarios:** el IC95 sale demasiado ancho para sostener diferencias de unos 10 pp (P1-1 del auditor).
- **Medir la detección como valor del agente:** sería circular, porque el agente usa el detector del baseline.
