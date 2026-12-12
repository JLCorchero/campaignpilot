# Pre-plan: dar más vida a la UI de la demo (gráficos y narrativa)

- **Estado:** pre-plan para pre-revisión de Neon (`gemini-4-neon-high`) y elección del usuario.
- **Contexto:** MVP público (Fase 4, hito 4B). La UI actual muestra texto con cifras resaltadas, acciones y la traza en tabla. El roadmap deja la «UI completa» para la Fase 6; este pre-plan decide qué entra antes (o si espera).
- **Restricciones (AGENTS.md):** ninguna cifra sin herramienta (todo número visible sale de `evidences` de la respuesta, nunca se calcula en el cliente salvo posiciones de dibujo); coste 0 €; stack React + TS + Tailwind + shadcn; una dependencia nueva de producción exige ADR; accesibilidad AA; solo recomendación.
- **Datos disponibles hoy sin tocar la API** (ejemplos reales de `eval/precomputed/`): pares semana analizada/referencia (`cpa` cmp_07: 41,20 € vs 16,58 €), deltas (`tracking_ratio.delta_pct` −62,0 %), contribuciones de la descomposición (`cpa.contrib_cvr` +24,61 €), conteos comparables (90 conversiones de Meta vs 224 pedidos de la tienda) y la traza (pasos, herramientas, latencia, tokens, veredicto).

## Opción A — «Evidencias visuales» (sin cambios de API)
- Bajo el diagnóstico, una tarjeta por métrica citada: barras emparejadas semana de referencia → semana analizada, con el delta como etiqueta; si hay contribuciones (`contrib_cpc`/`contrib_cvr`), una barra en cascada (*waterfall*) que reparte el cambio del CPA/ROAS.
- Cada barra y etiqueta es una evidencia: tooltip con `evidence_id`, métrica, entidad y periodo (igual que el texto).
- SVG propio (sin librería) o Recharts (dependencia nueva → ADR). Coste: ~1 ticket de UI.
- **Riesgo:** solo hay gráfico si el agente citó ambos lados del par; si no, se muestra solo el texto (degradación explícita).

## Opción B — «Panel del diagnóstico» con tendencia diaria (cambia la API)
- KPI en tarjetas (valor + delta) y una serie diaria de 14 días de la métrica afectada con la semana analizada sombreada y el día de la anomalía marcado.
- La serie **no existe hoy en la respuesta**: requiere una herramienta tipada nueva o ampliar `get_metrics` con granularidad diaria, registrar cada punto en el libro (o una evidencia de tipo serie) y ampliar el verificador/renderizador → cambio de contrato y SPEC, carril completo, ADR.
- Es lo más «dashboard», pero mezcla datos que el agente no citó (la serie) con su diagnóstico: hay que decidir si la serie es contexto (sin verificar) o evidencia.
- Coste: 2-3 tickets (backend + UI) y riesgo de invariante.

## Opción C — «Recorrido del agente» animado (sin cambios de API)
- Sustituye la tabla de traza por una línea de tiempo animada: pregunta → cada herramienta (con sus argumentos) → libro de evidencias (chips `ev_N` que se van llenando) → verificador (sello «verificado» o motivo de poda/abstención) → respuesta.
- Un diagrama de flujo compacto arriba (5 nodos) resume el método y el modo (precalculado o en vivo con latencias reales).
- Refuerza el diferencial del proyecto (cifras verificadas, agente propio) más que la analítica; no añade números nuevos. CSS/SVG propio, `prefers-reduced-motion` respetado.
- Coste: ~1 ticket de UI.

## Recomendación preliminar del Orquestador
A + C en un ticket de UI ahora (sin tocar API ni invariantes), y B a la Fase 6 si el benchmark o la UI completa lo justifican.

## Preguntas para la pre-revisión
1. ¿A y C cumplen «ninguna cifra sin herramienta» tal como están descritas (el cliente solo escala y posiciona)?
2. ¿SVG propio o Recharts con ADR? ¿Qué riesgo de mantenimiento/a11y tiene cada uno?
3. ¿Encaja hacerlo antes del cierre de la Fase 4 o debe esperar a la Fase 6 por alcance (YAGNI)?
