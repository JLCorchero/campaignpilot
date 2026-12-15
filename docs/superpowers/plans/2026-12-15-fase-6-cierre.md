# Fase 6 — Demo mejorada, vista del benchmark, README, RGPD y Reglamento de IA, guion del vídeo (plan, ronda 1)

- **Rama:** `fase-6-cierre`. **ADR:** `docs/adr/ADR-008-demo-tras-el-benchmark.md` (propuesto).
- **Terminado cuando:** proyecto cerrado.
  - La demo está desplegada con los ajustes validados (o se documenta por qué no).
  - La web tiene la vista del benchmark.
  - El README está completo, con RGPD y Reglamento de IA.
  - El guion del vídeo está entregado.
  - `make check`, `make check-ui` y `make smoke` están en verde.
- **Coste:** 0 €. Nada en esta fase llama a un proveedor de pago, y la calibración de la demo usa Groq gratuito.
- **Fuera de alcance (decisión del usuario):** hacer público el repo y el cierre público híbrido. El repo sigue privado; el vídeo lo graba el usuario.

## Tickets

### T6.0 — Congelación ligada a la etiqueta (carril rápido)
- `freeze_v1.json` gana `"valid_at": "bench-v1"`.
- Test nuevo: las huellas de `freeze_v1.json` coinciden con `git show bench-v1:<ruta>`. Si la etiqueta no existe (clon superficial), el test se salta con un motivo explícito.
- El test de `sql_agent` que fija la huella del prompt de sistema de A (`SYSTEM_PROMPT_SHA256`) pasa a comprobar que B no depende del prompt de A, no un valor fijo. Si no, cada cambio de la demo lo rompería sin motivo.
- **CA:**
  - mutar un byte de un fichero congelado en un árbol temporal construido desde la etiqueta hace fallar la comprobación;
  - `HEAD` distinto de la etiqueta no la hace fallar.

### T6.1 — Sets `calibration_demo_dev` y `calibration_demo_holdout`
- **Contenido:** 24 + 24 escenarios con semillas 3000-3999 y la mezcla de ADR-008 §5, generados con el constructor de la Fase 5, con preguntas de síntoma y validez semántica.
- **Ruta protegida autorizada por el ticket:** `eval/scenarios/`.
- **CA:**
  - semillas disjuntas de calibración, `test` y v0;
  - ninguna pregunta repetida respecto a sets anteriores;
  - mezcla exacta por estrato;
  - manifiesto con hashes;
  - el carril de `test` queda intacto byte a byte.

### T6.2 — Perfil `demo_groq` en el runner y línea base (0 €)
- El runner admite un perfil sin coste con el proveedor de la demo (Groq `gpt-oss-120b`).
  - **Reutiliza** el `RateLimitedProvider` de `precompute`, la caché por escenario y los metadatos estrictos.
  - **No aplica** el contador de coste.
  - **Solo** acepta el sistema A y los sets `calibration_demo_*`; usarlo con `test` da error.
- **Línea base:** A en `bench-v1` sobre `dev` y `holdout`. Se ejecuta desde un `worktree` de la etiqueta, o con `main` antes de T6.3, que tiene el mismo código del agente. El resultado se registra en `eval/reports/DEMO_CALIBRATION.md`.
- **CA (offline, con doble):**
  - el perfil rechaza `test` y los sistemas B y C;
  - no lee claves de evaluación;
  - la reanudación no repite llamadas.

### T6.3 — Herramienta `get_weekly_series` (carril completo; contrato)
- **Implementación:** en `agent/tools.py`, más `TOOL_REGISTRY`, el catálogo y la línea del prompt de A, con validación en `evaluation/oracle.py` (validación cruzada) y la lista de herramientas de SPEC.
- **CA:**
  - rango de 2 a 8 semanas: 1 semana, 9 semanas o un rango invertido dan `ToolError`;
  - un rango fuera de los datos da error-dato;
  - como mucho 4 métricas;
  - una evidencia por métrica y semana, con el periodo `YYYY-Www`;
  - los cortes de entidad funcionan como en `get_metrics`;
  - el oráculo coincide en los 24 escenarios de `dev`;
  - el test de contrato de SPEC se actualiza (8 herramientas).

### T6.4 — Periodos literales en el verificador (carril completo; `verifier.py` crítico)
- **CA** (frontera negativa de ADR-008 §3):
  - se acepta la semana analizada y los periodos del libro;
  - se rechazan otros periodos, porcentajes, `W48` suelto y fechas fuera del libro;
  - la propiedad de cierre de `prune_unverified` se mantiene;
  - test de propiedades: un texto con dígitos generados al azar que no son periodos permitidos siempre da `literal_digit`.

### T6.5 — Prompt de A para semanas sanas y rondas en `dev` (≤ 3)
- El prompt de A pide recoger y citar los KPI principales cuando `detect_anomalies` venga vacío. Sin reglas deterministas.
- **Ronda N:** ejecutar `dev` (0 €), leer las trazas y ajustar.
  - Antes de cada ronda, el auditor pre-revisa las hipótesis, como en la Fase 5.
  - Cada ronda se registra en `DEMO_CALIBRATION.md`.
- **CA (offline):**
  - el doble guionado de `sc_006` sigue dando `no_anomaly` citando KPI;
  - las abiertas no se rompen;
  - las huellas de los prompts nuevos se registran.

### T6.6 — Validación única en `holdout` y decisión
- Una sola ejecución sobre `holdout` y la regla de ADR-008 §5.
- Si la regla no se cumple, se documenta y la demo conserva lo que no se haya validado.
- **Resultado:** la sección final de `DEMO_CALIBRATION.md` y una enmienda de ADR-008 con el veredicto.

### T6.7 — Precalculados y despliegue
- Se regeneran los 8 precalculados de la demo con el agente validado (Groq, 0 €). El Orquestador los revisa uno a uno.
- `make space`: se despliega el Space y se comprueba en producción (salud, precalculado y en vivo).
- **El despliegue requiere el visto bueno del usuario.**

### T6.8 — Vista del benchmark en la web (carril completo; UI)
- **Datos:** el objetivo `make web-bench` copia `eval/reports/benchmark.json` a `web/public/benchmark.json`. Los tipos TS se derivan de `BenchReport`, con un test que compara las claves del JSON con los tipos.
- **Página o pestaña «Benchmark»:**
  - tarea resuelta por perfil y sistema;
  - R1-R3 con su IC95;
  - error fáctico;
  - coste por tarea resuelta;
  - un aviso «describe `bench-v1`»;
  - un enlace a `BENCHMARK.md`.
- **Criterios de calidad:**
  - accesibilidad WCAG 2.2 AA;
  - identidad de TU.3 (tokens y validador de paleta);
  - una tabla accesible para cada gráfico;
  - la skill `dataviz` para cualquier gráfico.
- **CA:**
  - `make check-ui` en verde;
  - tests de componentes con un JSON de fixture;
  - el valor de cada celda sale del JSON (sin literales);
  - un JSON ausente o inválido muestra un estado de error sin romper la app.

### T6.9 — README, RGPD y Reglamento de IA (documentación; lo redacta el Orquestador)
- **Idioma:** español (AGENTS §4).
- **Secciones:**
  - qué es y la demo (enlaces);
  - arquitectura (A, «ninguna cifra sin herramienta», verificador);
  - resultados del benchmark con la tabla principal y enlaces a `BENCHMARK.md` y ADR-007;
  - `bench-v1` frente a la demo;
  - cómo reproducir;
  - stack y coste;
  - **RGPD:** datos sintéticos sin datos personales; qué cambiaría con datos reales (base jurídica, minimización, encargado del tratamiento, transferencias internacionales a proveedores de LLM);
  - **Reglamento de IA:** riesgo limitado o mínimo, fuera del Anexo III; transparencia del art. 50 (aviso de IA en la UI, acciones con `requires_human`); limitaciones;
  - limitaciones y siguientes pasos.
- Se comprueba que la UI muestra el aviso de IA del art. 50. Si falta, se añade en T6.8.

### T6.10 — Guion del vídeo (2 min)
- `docs/video/GUION.md`:
  - guion con tiempos;
  - lista de planos (demo en vivo, una cifra con su evidencia, una acción con aprobación humana, la vista del benchmark, el cierre);
  - el texto en pantalla.
- Lo graba el usuario.

### Cierre (5A-5D)
- **5A:**
  - test de contrato (herramientas de A: 8; perfil `demo_groq`);
  - `FASE_6_ENTREGABLE.md`;
  - `make check`, `make check-ui` y `make smoke` tras el último commit;
  - `MEMORY.md` con el proyecto cerrado.
- **5B:** auditoría del auditor (`medium`) en un worker nuevo.
- **5C:** YAGNI y poda de `MEMORY.md`.
- **5D:** merge y push con el visto bueno del usuario, y notas de Obsidian. Sin publicar el repo.

## Orden y dependencias
1. T6.0, T6.1 y T6.2 (incluida la línea base).
2. T6.3 y T6.4, que pueden ir en paralelo porque tocan ficheros distintos.
3. T6.5 → T6.6 → T6.7.
4. T6.8, T6.9 y T6.10 pueden avanzar en paralelo desde el principio. T6.9 cierra las cifras de la demo después de T6.6.

## Riesgos
- **Límite gratuito de Groq** (429 y cuota diaria): se trabaja con caché, ritmo y reanudación; la calibración puede llevar varios días.
- **Sobreajuste a `dev`:** como mucho 3 rondas, `holdout` una sola vez y la regla fijada antes.
- **Que la nueva herramienta empeore algo:** se mide en `holdout` contra la línea base. Si empeora, entra la regla de ADR-008 §5.
