# Pre-revisión del pre-plan — UI con más vida (gráficos y narrativa)

- **Documento revisado:** `docs/superpowers/plans/2026-12-12-ui-vida-preplan.md`
- **Auditor:** Gemini 4 Neon (high)
- **Fecha:** 2026-12-12
- **Veredicto:** **APROBADO CON CONDICIONES** para la dirección **A + C** (sin tocar la API ni añadir dependencias), supeditado a resolver los dos `P0` de diseño/contrato y a decidir con el usuario el momento de ejecución (cierre limpio de Fase 4 vs inclusión inmediata). **Opción B descartada para la Fase 4** (y condicionada a un ADR propio si se retoma en la Fase 6).

---

## 1. Valoración comparativa de las 3 opciones

| Criterio | Opción A — Evidencias visuales | Opción B — Panel con tendencia diaria | Opción C — Recorrido animado del agente |
|---|---|---|---|
| **Ninguna cifra sin herramienta** (`AGENTS.md` §2.3, ADR-002) | **Cumple solo con reglas estrictas.** Tal como está redactada, tiene riesgo alto de infracción accidental (reconstruir `W47 = W48 - delta`, barra residual «otros» en *waterfall*, ejes con *ticks* sintetizados o reformateo divergente en JS). | **En tensión directa con el invariante.** Mezcla 14 puntos diarios no citados por el agente con cifras verificadas; marcar «el día de la anomalía» exige o leer la verdad del escenario (prohibido) o crear un detector diario inexistente. | **Cumple en cifras, pero hoy falsearía la atribución** si anima chips `ev_N` llenándose por herramienta (`AskResponse.trace` no mapea qué paso generó cada `ev_N`, y `evidences` solo contiene las citadas). |
| **Coste 0 €** (§2.1) | **Cumple** (0 €; cálculo de dibujo en cliente). | **Cumple en demo**, pero añade coste de desarrollo (2-3 tickets + migración de contratos y precalculados) y latencia/tamaño de payload. | **Cumple** (0 €). |
| **Stack y dependencias** (§2.6, §5) | **Cumple** si usa HTML/CSS + SVG propio. Con Recharts exige ADR y añade riesgo de compatibilidad con `react@19.3.1` y `vite@8.4.0`. | **Rompe contratos actuales**: exige tocar `contracts.py`, `agent/tools.py`, `render.py`, `verifier.py`, `api/app.py` (rutas protegidas), `SPEC.md` y ADR. | **Cumple** (HTML/CSS + SVG propio, 0 dependencias). |
| **Accesibilidad AA y solo recomendación** (§2.7) | **Riesgo medio** si se hace con `<svg>` plano + tooltips solo por *hover*; **alto cumplimiento** si usa barras HTML/CSS semánticas con texto accesible y sin perder la insignia `requiere aprobación humana`. | **Riesgo alto** (series temporales de 14 puntos en columna de ~520 px y móvil requieren tabla alternativa, navegación por teclado punto a punto y foco claro). | **Riesgo medio**: debe respetar `prefers-reduced-motion` (hoy ausente en `App.css`), no imponer esperas artificiales en `precomputed` y corregir contrastes/tamaños `< 11 px`. |
| **Alcance (Fase 4 vs Fase 6)** | Mejor tras fusionar la Fase 4 o en la Fase 6; no bloquea el MVP (hito 4B ya desplegado). | **Claramente fuera de Fase 4** (y dudosa incluso en Fase 6 frente a la vista de Benchmark). | Encaja mejor en la Fase 6 junto al rediseño final, o en una rama corta post-merge de Fase 4. |
| **Valor para un portfolio de AI Engineer** | **Alto si cubre todos los escenarios**, bajo si el 75 % se queda vacío (estado actual de `eval/precomputed/`). Hace tangible «cada cifra = una evidencia». | **Medio-bajo como diferenciador de AI Engineer.** Se parece a un dashboard BI genérico y distrae de lo que hace único al proyecto (verificador determinista y benchmark A/B/C). | **Muy alto.** Es el mejor escaparate del diferencial real: bucle propio sin frameworks, herramientas tipadas, libro de evidencias, reintento y sello determinista del verificador. |

---

## 2. Hallazgos

### P0 — Bloqueantes

- **P0-1 [`escalar`] · Cobertura real de `eval/precomputed/` y riesgo de aritmética en el cliente en la Opción A.**
  La revisión de los 8 escenarios precalculados reales (`eval/precomputed/sc_001.json` a `sc_008.json`) muestra que **solo 2 de 8** tienen un par `semana_referencia → semana_analizada` en `evidences`:
  - `sc_002`: `cpa` (`W48` y `W47`), `cpa.delta_abs`, `cpa.contrib_cvr` — **falta `cpa.contrib_cpc`** (`ev_4` no se citó).
  - `sc_003`: `tracking_ratio` (`W48` y `W47`), `tracking_ratio.delta_pct` (`ev_9`, citada solo en `actions` y ausente en `segments`), más el par comparable `conversions` (90) vs `shop_orders` (224).
  - `sc_001` y `sc_006` (3 métricas): citan `W48` + `delta_abs`/`delta_pct`, **sin `W47`**.
  - `sc_007`: solo deltas porcentuales (`conversions.delta_pct`, `tracking_ratio.delta_pct`), **sin valores base**.
  - `sc_008`: `conversions` y `conversions.share` de un único corte (`meta|weekday=fri`).
  - `sc_004` y `sc_005`: `status="insufficient_data"`, `evidences=[]`.

  Con la regla actual del pre-plan (*«solo hay gráfico si el agente citó ambos lados del par»*), **el 75 % de la demo se queda sin gráfico**, y el *waterfall* de `sc_002` queda degenerado a una sola contribución. Más grave aún: ante `sc_001`/`sc_006` (con `W48` y `delta_abs`) o un *waterfall* parcial, existe el riesgo directo de que la implementación calcule `W47 = W48 - delta_abs`, un residuo «otros = delta - contrib» o marcas numéricas (*ticks*) en ejes SVG, **violando «ninguna cifra sin herramienta»** (`AGENTS.md` §2.3, ADR-002).

  *Condición:* fijar explícitamente en el ticket que el cliente **jamás** reconstruye valores ausentes, residuos de *waterfall* ni *ticks* numéricos de eje (solo etiquetas literales salidas de `evidences`), y ampliar la Opción A a los 4 patrones reales de evidencias (ver §4) para dar cobertura a los 6 escenarios `answered`.

- **P0-2 [`escalar`] · Desajuste de contrato en la Opción C respecto a `AskResponse.trace` y a las latencias precalculadas.**
  El pre-plan propone animar `herramienta → chips ev_N que se van llenando → verificador`, mostrando latencias reales. Contrastado con `src/campaignpilot/api/app.py` (`response_from_run`) y los JSON de `eval/precomputed/`:
  1. `TraceStep` **no relaciona herramientas con `evidence_id`**, y `AskResponse.evidences` **no es el libro completo**, sino solo las evidencias citadas (`_cited_evidence_ids`). Por eso faltan IDs intermedios (`ev_2`, `ev_3` en `sc_001`; `ev_4` en `sc_002`) y en `sc_004`/`sc_005` llega `evidences=[]` tras llamar a `detect_anomalies`. Animar chips llenándose paso a paso por herramienta sería inventar una procedencia que la API no entrega.
  2. Las trazas precalculadas guardan **latencias de caché de ~1 ms** (`MEMORY.md` §1; p. ej. `0.75–1.85 ms` en `sc_001`–`sc_008`). Destacarlas en una línea de tiempo sin aclarar que provienen de caché (o fingir pausas de ejecución en modo `precomputed`) resta credibilidad ante un revisor técnico.
  3. Hay múltiples pasos `kind="synthesis"` cuando el verificador dispara el reintento (`sc_004`: `no_verificado` → `sin_evidencias`; `sc_005`: `no_verificado` → `verificado` con `status="insufficient_data"` y `degraded_reason=null`). Un sello simplista basado solo en el último `verdict` ocultaría el reintento o mostraría «verificado» en una abstención sin contexto.

  *Condición:* en la Opción C, mostrar el bloque de chips `ev_N` como **«Evidencias citadas y verificadas»** tras la fase de herramientas (sin atribuirlos falsamente a cada tool call), representar explícitamente los reintentos de síntesis y los 4 `AnswerStatus`, y etiquetar en modo `precomputed` que la traza es precalculada/caché (sin mostrar «1 ms» como si fuera latencia del LLM).

### P1 — Importantes

- **P1-1 [`escalar`] · Alcance y disciplina de roadmap (Fase 4 vs Fase 6 · YAGNI).**
  La Fase 4 ya cumplió el hito 4B (MVP desplegado en HF Spaces + Vercel) y su siguiente paso en `MEMORY.md` §1 es el cierre (5A–5D) y merge a `main`. Tanto `AGENTS.md` §3 como el plan aprobado de la Fase 4 (`docs/superpowers/plans/2026-12-07-fase-4-agente-mvp.md`, línea 142) reservan la «UI completa» para la **Fase 6**, tras el benchmark A/B/C de la Fase 5 (que es el núcleo técnico del proyecto). Meter trabajo de UI ahora en `fase-4-agente-mvp` dilata el cierre de la Fase 4 y mezcla cambios no planificados en su auditoría.
  *Recomendación:* cerrar primero la Fase 4 tal como está (entregable, auditoría `medium`, merge a `main`) y solo después decidir con el usuario si A + C entra en la Fase 6 (recomendado por YAGNI) o en una rama corta independiente post-merge de Fase 4.

- **P1-2 [`escalar`] · Opción B incompatible con los contratos vigentes y con el enfoque de Fase 4.**
  La serie diaria de 14 días no existe en `agent/tools.py`, `contracts.py` ni `api/app.py`. Incorporarla al libro dispara la complejidad del verificador y de los prompts; incorporarla fuera del libro rompe la promesa visual de que toda cifra está verificada. Además, señalar «el día de la anomalía» exige datos que el detector semanal (ADR-004) no produce y que `api/app.py` tiene prohibido leer del `GroundTruth` (T4.3 CA-3). Debe quedar fuera de este ciclo.

- **P1-3 [`aplicable-directo`] · Lógica no trivial en el cliente sin suite de tests ni `make check-ui`.**
  `web/package.json` solo ejecuta `tsc -b`, `oxlint` y `vite build`, y `Makefile` todavía no define `make check-ui`. Mientras la UI era solo presentación, la exención de TDD en maquetación era asumible; pero A (emparejamiento de evidencias por métrica/entidad/periodo, manejo de negativos, ceros y cortes `entity|dim=val`) y C (reconstrucción de pasos, reintentos, errores y degradaciones) introducen lógica determinista propensa a bugs silenciosos.
  *Acción:* separar la transformación de datos en funciones TS puras en `web/src/lib/` con tests offline contra los 8 JSON reales de `eval/precomputed/` (con `node --test` nativo sin dependencias nuevas o con `vitest` aprobado como `devDependency` en `MEMORY.md`) y cablear `make check-ui` en `Makefile`.

- **P1-4 [`aplicable-directo`] · Accesibilidad AA y diseño responsivo en columna estrecha.**
  En `web/src/App.css` hoy no existe `@media (prefers-reduced-motion: reduce)` (`.spin` y `.loader-icon` animan siempre) y varias etiquetas secundarias usan `8–9 px` o contraste insuficiente (`#75867b` sobre blanco ≈ 3,7:1, por debajo de 4,5:1 AA). Además, `.workspace-grid` asigna ~520 px a la columna de respuesta en escritorio y `< 360 px` en móvil.
  *Acción:* exigir en el ticket (a) `@media (prefers-reduced-motion: reduce)` + estado final instantáneo en `precomputed` con botón «Reproducir» opcional, (b) texto legible `≥ 11–12 px` con contraste ≥ 4,5:1 (≥ 3:1 para barras/conectores), (c) barras con markup HTML/CSS navegable por teclado (no solo `<rect>` SVG con hover) y alternativa textual para lectores de pantalla, y (d) layout adaptado a 520 px y 360 px.

### P2 — Mejoras y mantenimiento

- **P2-1 [`aplicable-directo`] · Evitar Recharts ahora; elegir HTML/CSS + SVG propio.**
  Recharts implicaría un ADR de dependencia de producción, ~150–200 KB extra en el bundle, riesgo de incompatibilidad con `react@19.3.1` y accesibilidad de teclado limitada. Para 2–4 barras proporcionales, KPIs y un diagrama de 5 nodos, HTML/CSS + SVG propio es más ligero, más accesible y garantiza cero ejes/ticks sintetizados. Recharts (con ADR) solo merece reconsiderarse en la Fase 6 si la vista de Benchmark A/B/C incluye gráficos multi-serie (p. ej. frontera de Pareto con IC95).

- **P2-2 [`aplicable-directo`] · Única fuente de verdad en el formato es-ES de etiquetas.**
  `src/campaignpilot/agent/render.py` formatea cifras con `Decimal` (`ROUND_HALF_UP`), signo menos `U+2212`, `pp` para `ctr`/`cvr` derivados y `hh:00` para horas. En `sc_003.json`, `ev_9` (`tracking_ratio.delta_pct`) está en `evidences` pero no en `segments`. Si la UI formatea `Evidence.value` en JavaScript sin paridad exacta, aparecerán incoherencias (`-62.02%` frente a `−62,0 %`).
  *Acción:* a coste 0 de API, priorizar el texto ya renderizado de `segments` por `evidence_id` y, solo para evidencias sin segmento (citadas en `actions`), usar un formateador espejo en `web/src/lib/format.ts` con tests que verifiquen paridad exacta con `render.py`. Como mejora limpia para Fase 6, añadir `formatted_value` en `AskResponse.evidences` desde `render.format_value`.

- **P2-3 [`aplicable-directo`] · Cohesión de portfolio mediante resaltado cruzado entre texto, A y C.**
  Presentar texto + gráficos + línea de tiempo como tres cajas independientes fragmenta la lectura. Con el mismo contrato actual (todas comparten `evidence_id`), se puede enlazar *hover*/foco/clic entre cada cifra `.evidence-highlight` del texto, su barra/tarjeta en A y su chip `ev_N` en C, reforzando de golpe la narrativa «cada cifra es trazable al libro».

---

## 3. Respuesta directa a las 3 preguntas del pre-plan

1. **¿A y C cumplen «ninguna cifra sin herramienta» tal como están descritas?**
   - **A: parcialmente, con riesgo `P0-1`.** El escalado geométrico (ancho/alto de barras proporcional a `value`) sí cumple, siempre que **no** se pinten *ticks* numéricos inventados en ejes, **no** se reconstruya la semana de referencia cuando falta (`sc_001`, `sc_006`), **no** se calcule una barra «otros» en un *waterfall* incompleto (`sc_002`) y las etiquetas salgan de los valores formateados del libro.
   - **C: cumple en cifras, pero falla en veracidad estructural (`P0-2`)** si atribuye chips `ev_N` a cada herramienta sin que `trace` traiga esa relación, o si muestra latencias de caché (~1 ms) como tiempos reales.
2. **¿SVG propio o Recharts con ADR? Riesgo de mantenimiento y a11y.**
   - **HTML/CSS semántico + SVG ligero propio** (sin Recharts ni ADR). Menor riesgo de mantenimiento con React 19 + Vite 8, control total sobre la regla «cero ticks sintetizados» y mejor accesibilidad AA (elementos focalizables nativos, tooltips de Radix ya integrados, sin luchar contra el DOM interno de Recharts). Recharts solo si la Fase 6 necesita gráficos estadísticos complejos para el Benchmark.
3. **¿Encaja antes del cierre de la Fase 4 o debe esperar a la Fase 6 (YAGNI)?**
   - **No debe meterse antes de cerrar la Fase 4.** Primero cerrar y fusionar `fase-4-agente-mvp` a `main` (el MVP público ya está operativo). Después, por YAGNI lo más limpio es llevar **A + C a la Fase 6** junto a la pestaña de Benchmark; si el usuario necesita una demo más vistosa ya para enseñar antes de terminar la Fase 5, la alternativa aceptable es una **rama corta independiente post-merge de Fase 4** con 1 solo ticket acotado para A + C y tests TS.

---

## 4. Mejoras concretas por opción

### Opción A — Evidencias visuales (HTML/CSS + SVG propio, sin cambios de API)
1. **Cubrir los 4 patrones reales de `evidences`** (en lugar de exigir siempre par `ref → actual`):
   - *Par temporal* (`metric` + `entity` en `ref` y `actual`, p. ej. `sc_002`, `sc_003`): 2 barras horizontales proporcionales con la etiqueta literal de cada evidencia y el chip `delta_abs`/`delta_pct` si existe en el libro.
   - *Par comparable de conteos* (`conversions` vs `shop_orders` en misma entidad y periodo, p. ej. `sc_003`): 2 barras horizontales bajo escala compartida.
   - *Tarjeta KPI con variación o cuota* (`actual` + `delta_*` o `share` sin `ref`, p. ej. `sc_001`, `sc_006`, `sc_008`): valor principal + insignia de delta/participación, con una barra de proporción `0–100 %` únicamente para métricas `share`/`ratio` acotadas si procede, sin inventar el valor de referencia.
   - *Barra divergente de deltas* (solo `*.delta_pct` sin base, p. ej. `sc_007`): barras horizontales a izquierda/derecha del origen `0` proporcionales a la magnitud del delta.
2. **Regla explícita para el *waterfall*:** solo renderizarlo si existen `ref`, `actual` y al menos 2 contribuciones, o bien si hay 1 contribución etiquetarlo claramente como *«contribución citada»* sin barra residual calculada.
3. **Cero ejes con *ticks* sintetizados:** toda cifra visible en la tarjeta debe pertenecer a `evidences`, con tooltip/popover accesible por teclado (`evidence_id`, `metric`, `entity`, `period`) y resaltado cruzado con el texto.
4. **Degradación explícita:** en `insufficient_data`, `out_of_scope` o `evidences=[]` (`sc_004`, `sc_005`), no mostrar una tarjeta vacía sino un estado breve coherente con la abstención.

### Opción B — Panel con tendencia diaria (descartada en Fase 4; solo como referencia futura para Fase 6)
1. **Separar estrictamente «Contexto exploratorio» de «Evidencia verificada»:** si alguna vez entra en la Fase 6, viviría en una pestaña o panel secundario rotulado como *«Contexto histórico de la campaña (fuera del diagnóstico verificado)»*, con un endpoint de solo lectura dedicado (`/api/scenarios/{id}/series`) y un ADR explícito que delimite que esa vista no alimenta ni contradice al verificador.
2. **Nunca leer `GroundTruth` para anotar el gráfico:** si se sombrea algo en la serie de 14 días, solo la ventana de la semana analizada (`2026-W48`, dato público de `SPEC.md`), jamás el día exacto de inyección de la anomalía.
3. **Evaluar su coste/oportunidad frente al Benchmark:** en la Fase 6, la pestaña de **Benchmark A/B/C** tiene mucho más peso para un portfolio de AI Engineer que una serie diaria decorativa.

### Opción C — Recorrido del agente (sin cambios de API)
1. **Diagrama de flujo honesto con el contrato real:**
   `Pregunta` → `Herramientas (pasos 1..k)` → `Evidencias citadas (chips ev_N)` → `Verificador (incluye reintento si hubo >1 síntesis)` → `Respuesta y acciones (requiere aprobación humana)`.
   No asignar `ev_N` a herramientas concretas mientras `TraceStep` no incluya esa relación.
2. **Animación útil y no molesta:**
   - En `precomputed`, renderizar el recorrido completo de inmediato (sin demora forzada al explorar escenarios) con un botón opcional **«Reproducir recorrido»** para demos en vídeo o entrevistas; ocultar o anotar la latencia de caché (~1 ms) como *«Precalculado (caché)»*.
   - En `live`, mostrar estado en curso durante la petición y, al llegar la respuesta, desplegar el recorrido con las latencias reales de cada paso y el proveedor/modelo usado.
   - Respetar `@media (prefers-reduced-motion: reduce)` en toda la app (incluidos los spinners existentes).
3. **Conservar el detalle auditable:** añadir un conmutador **«Recorrido / Tabla técnica»** (o acordeón por paso en el recorrido) donde se puedan leer los argumentos JSON completos sin truncarlos a `150 px`, los tokens de entrada/salida y el veredicto de cada intento de síntesis (poniendo en valor casos como `sc_004` y `sc_005`).

---

## 5. Preguntas de desafío

1. **Momento de ejecución:** ¿cerramos y fusionamos primero `fase-4-agente-mvp` a `main` tal como marca `MEMORY.md` y llevamos A + C a la Fase 6 (junto al Benchmark), o el usuario necesita enseñar la demo mejorada antes de empezar la Fase 5 (en cuyo caso conviene una rama corta independiente post-merge)?
2. **Formato único en `evidences`:** dado que en `sc_003.json` existe `ev_9` citada solo en `actions` (fuera de `segments`), ¿preferimos mantener la API intacta y duplicar con tests de paridad el formateador es-ES en TypeScript, o aceptar un micro-cambio retrocompatible en `AskResponse.evidences` (`formatted_value`) para que `render.py` siga siendo la única fuente de verdad?
3. **Estrategia de tests de UI:** al introducir lógica real de transformación en `web/src/lib/` (emparejamiento de evidencias y reconstrucción de traza), ¿usamos `node --test` nativo (0 dependencias nuevas) o aprobamos `vitest` como dependencia de desarrollo en `web/` y cerramos el target `make check-ui` pendiente en `Makefile`?
