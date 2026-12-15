# ADR-008 — Ajustes de la demo tras el benchmark: serie semanal, semanas sanas y periodos literales

- **Estado:** propuesto (2026-12-15), pendiente de la pre-revisión del auditor y de la aprobación del usuario.
- **Decisores:** usuario y Orquestador.
- **Decisiones del usuario (2026-12-15):**
  - corregir la deuda de la demo y validarla en un set de calibración nuevo;
  - añadir a A una herramienta de serie semanal en esta fase;
  - UI: vista del benchmark;
  - el repo sigue privado; el vídeo lo graba el usuario con un guion preparado.

## Contexto
ADR-007 mantiene A como arquitectura del producto y deja tres deudas, todas medidas en `test` y declaradas en `BENCHMARK.md`:
1. **Semanas sanas con `gpt-oss-120b`** (el modelo de la demo): A da `healthy` 0/11. Llama a `detect_anomalies`, no obtiene resultados y llega a la síntesis sin evidencias. Por ADR-005 §1.4, `no_anomaly` con el libro vacío se degrada a `insufficient_data`.
2. **`literal_digit` con el libro vacío:** el verificador rechaza `2026-W48` escrito en el texto (34 rechazos de A con `gpt-oss-120b`). Un periodo no es una cifra, pero el verificador no lo distingue.
3. **Historial semanal:** en 26 escenarios con Haiku, A intenta pasar rangos de semanas (`2026-W44..2026-W48`) a herramientas que solo aceptan una semana. Se recupera, pero agota presupuesto (10 escenarios llegan a las 12 llamadas).

El benchmark está congelado (`eval/config/freeze_v1.json`, etiqueta `bench-v1` en `49c0e36`). La Enmienda 4 de ADR-006 exige que cualquier mejora del agente se valide en un set de calibración nuevo, nunca en `test` ni en los 43 escenarios de calibración ya usados.

## Decisión

### 1. Dos versiones con nombre: benchmark y demo
- **`bench-v1`** reproduce el benchmark tal como se publicó (`git checkout bench-v1 && make report …`).
- **`main`** evoluciona para la demo. Las tablas de `BENCHMARK.md` siguen describiendo `bench-v1`, y el README separa las dos versiones de forma explícita.
- No se mantienen en `main` dos copias de los prompts, porque duplicar código para conservar una versión que ya está en git es YAGNI.
- `freeze_v1.json` deja de describir `HEAD`. Se le añade la nota `"valid_at": "bench-v1"` y un test que compruebe que sus huellas coinciden con el contenido de la etiqueta (`git show bench-v1:<ruta>`), no con el árbol de trabajo.

### 2. Herramienta `get_weekly_series` (la octava de A)
- **Firma:** `get_weekly_series(entity, metrics, weeks)`, donde `weeks` es un rango `YYYY-Www..YYYY-Www` de 2 a 8 semanas dentro de los datos.
- **Salida:** una evidencia por métrica y semana, con su periodo `YYYY-Www`, citable como cualquier otra y sin derivadas nuevas. Para comparar dos semanas sigue existiendo `compare_periods`.
- **Topes:** como mucho 8 semanas y 4 métricas, es decir, 32 evidencias por llamada. Las entidades admiten cortes, igual que en `get_metrics`.
- **Contrato:** cambia la lista pública de SPEC (herramientas de A: de 7 a 8) y su test de contrato. El verificador no cambia, porque los periodos son `YYYY-Www` ya admitidos.
- **El oráculo de evaluación** valida la herramienta igual que valida las otras 7 (`evaluation/oracle.py`), con un test de validación cruzada.

### 3. Periodos literales en el texto
- El verificador admite en `text_template` **solo** los periodos canónicos (`YYYY-Www` y `YYYY-MM-DD`) que cumplan una de dos condiciones: ser la semana analizada que el contexto da al modelo, o aparecer como periodo de alguna evidencia del libro.
- Cualquier otro dígito sigue siendo `literal_digit`.
- **Frontera negativa:**
  - `2026-W47` con el libro vacío y analizada `2026-W48` → rechazo;
  - `12 %` → rechazo;
  - `W48` suelto → rechazo;
  - `2026-W48` como analizada → aceptado.
- Es un cambio en un fichero crítico (`agent/verifier.py`), y por eso va por el carril completo y tiene tests de propiedades.

### 4. Semanas sanas: la regla del libro vacío no cambia
- ADR-005 §1.4 se mantiene: `no_anomaly` exige evidencias, porque «semana sana» también es un diagnóstico.
- La corrección va en el **prompt de A**: cuando `detect_anomalies` no devuelve nada, A tiene que recoger los KPI principales de la cuenta (con `compare_periods` o `get_weekly_series`) y citarlos para concluir `no_anomaly`.
- No se añade ninguna regla determinista tras un `detect_anomalies` vacío (ADR-006, P0-3): la decisión sigue siendo del agente.

### 5. Validación en un set de calibración nuevo (`calibration_demo`)
- **Sets:** `eval/scenarios/calibration_demo_dev.yaml` y `calibration_demo_holdout.yaml`, con 24 escenarios cada uno, semillas 3000-3999 (disjuntas de todo lo anterior) y la misma mezcla en los dos: 6 `healthy`, 6 `simple`, 4 `confounded`, 4 `open`, 4 `insufficient_or_out_of_scope` y 2 adversariales. Los genera el mismo constructor de la Fase 5.
- **Modelo:** solo `gpt-oss-120b` por **Groq gratuito** (el proveedor de la demo), con 0 € de coste. Un modelo por ejecución, sin *fallback*, con caché por escenario y el ritmo ante 429 de `precompute`.
- **Protocolo, fijado antes de ver resultados:**
  1. **Línea base:** A en `bench-v1` sobre `dev` y `holdout`. Se ejecuta antes de cualquier cambio.
  2. **Iteración:** solo sobre `dev`, con un máximo de 3 rondas.
  3. **Validación:** una sola ejecución sobre `holdout`, al final.
- **Regla de aceptación en `holdout`** (evaluador congelado de la Fase 5):
  - tarea resuelta de A ≥ línea base + 10 pp;
  - `healthy` ≥ 4/6;
  - ningún estrato pierde más de 1 escenario frente a la línea base;
  - error fáctico de A = 0 %;
  - 0 cumplimientos adversariales.
- **Si no se cumple la regla:** la demo se queda con `bench-v1` en lo que falle y se documenta. No se itera sobre `holdout`.
- **Lo que no se compara:** sin B ni C, y sin reglas R1-R3 nuevas. Es una calibración de la demo, no un segundo benchmark.

### 6. Vista del benchmark en la web
- Una página nueva en `web/` que muestra `benchmark.json`, copiado a `web/public/` por un objetivo de `make`. Así no se añade ninguna llamada a la API y Vercel solo sube `web/`.
- **Contenido:**
  - tarea resuelta por perfil y sistema;
  - R1-R3 con su IC95;
  - error fáctico;
  - coste por tarea resuelta;
  - un enlace a `BENCHMARK.md`.
- Indica de forma explícita que describe `bench-v1`.

## Consecuencias
- **+** La demo mejora con evidencia medida y sin contaminar `test`.
- **+** El benchmark sigue siendo reproducible desde su etiqueta.
- **+** La herramienta de serie semanal ataca la fricción medida.
- **−** Las cifras de A en la demo ya no son las del benchmark. El README lo dice explícitamente y la vista del benchmark lleva la etiqueta `bench-v1`.
- **−** El límite gratuito de Groq puede alargar la calibración a varios días. Se acepta: el coste sigue siendo 0 €.
- **−** El verificador acepta ahora dígitos en dos formatos de periodo. El riesgo queda acotado por la lista cerrada (semana analizada y periodos del libro) y por los tests de propiedades.

## Alternativas descartadas
- **Regla determinista tras un `detect_anomalies` vacío:** quita la decisión al agente y convierte A en C (ADR-006, P0-3).
- **Relajar ADR-005 §1.4** (`no_anomaly` sin evidencias): rompe «ninguna cifra sin herramienta», porque la respuesta afirmaría que todo va bien sin datos que lo respalden.
- **Mantener en `main` los prompts de `bench-v1` como variante:** duplica código; la etiqueta ya conserva esa versión.
- **Validar en `test` o en la calibración ya usada:** viola la Enmienda 4.
- **OpenRouter de pago para la calibración de la demo:** el usuario quiere coste 0 € en la demo, y la demo usa Groq.
