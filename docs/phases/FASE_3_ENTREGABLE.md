# Fase 3 — Entregable: herramientas tipadas, libro de evidencias, renderizador y verificador

- **Rama:** `fase-3-herramientas`
- **Plan:** `docs/superpowers/plans/2026-12-06-fase-3-herramientas-verificador.md`. Neon lo pre-revisó en dos rondas: la primera, APROBADO CON CONDICIONES con 2 P0; la segunda, APROBADO con 1 P1 aplicado.
- **Auditoría de cierre:** Neon, APROBADO CON CONDICIONES (`audits/FASE_3_auditoria.md`): 1 P0 y 2 P1 TIPO 1, corregidos en T3.6 junto con 2 P2 baratos (dígitos Unicode y más numerales). Diferido a la Fase 5: diversificar los generadores de las propiedades (más métricas y entidades, poda parcial).
- **Condición de terminado:** verificador con tests de propiedades → cumplida (CA-1, CA-2 y CA-4 de T3.5).

## Qué se entrega
| Ticket | Resultado | Commits (rojo → verde) | Implementador |
|---|---|---|---|
| T3.1 | `agent/catalog.py` y `agent/evidence.py`: vocabulario propio igual al del generador sin importarlo, gramática de métrica, entidad y periodo, y libro determinista e idempotente | `1409501` → `1116112` | Haiku 5.5 |
| T3.2 | `get_metrics`, `compare_periods`, `aggregate` y `TOOL_REGISTRY`; **acuerdo con `compute_fact`** a 1e-9 en las 13 métricas base | `386c98d` → `9564630` | GPT-6 Luna |
| T3.3 | `decompose_metric` (LMDI: las contribuciones suman exactamente `delta_abs`), `budget_pacing`, `check_tracking` y `detect_anomalies` (sin números citables) | `154a9fe` → `0039b8f` | GPT-6 Luna |
| T3.4 | `agent/render.py`: formato es-ES, signo explícito en las derivadas, pp en las ratios y palancas en español | `b62bcae` → `7745c75` | Haiku 5.5 |
| T3.5 | `agent/verifier.py`: 13 códigos de error, excepciones de dígitos cerradas, `number_word`, coherencia de palancas y `prune_unverified` con propiedad de cierre | `3a87dd5` → `acb8516` | GPT-6 Luna |
| T3.6 | Correcciones de la auditoría: `TOOL_REGISTRY` con 7 herramientas; ROAS con 0 conversiones → `ToolError`; `MetricResult.metric` con el nombre completo del libro; cortes, fechas y `all` validados en el verificador; dígitos Unicode y numerales ampliados; independencia de `evaluation` y test de fuente | `a1cff99` → (este cierre) | GPT-6 Luna |
| Smoke | `make smoke` recorre en `sc_001` herramientas → libro → respuesta → verificador → renderizador | `387ee45`, `b2849e7` | Opus |

## Verificación
- `make check`: **389 tests en verde y 1 `xfail` estricto** (`sc_005`, de la Fase 2).
- `make smoke`: «El CPA de cmp_06 en 2026-W48 es 32,29 € (+31,7 % frente a 2026-W47); la subida del CPC aporta +11,44 €» y «Ajustar puja en cmp_06 (requiere aprobación humana)».

## Desviaciones respecto al plan, todas decididas por el Orquestador
- **T3.1:** `test_ca_3_6` tenía una aserción contradictoria (0 entradas después de registrar una válida). Se corrigió en un commit `test(T3.1)`.
- **T3.3:**
  - el Orquestador reforzó el test del factor sin cambio, que pasaba con el stub vacío;
  - después corrigió los datos del caso `roas-aov`, en el que el ROAS no variaba.
- **T3.4:** `delta_abs` y `contrib_*` llevan signo explícito, y en ctr y cvr se expresan en pp, en lugar de `2,15 %` como decía el plan. El plan y los tests quedan actualizados.
- **Lint:** el commit del smoke `387ee45` entró con el lint en rojo y se arregló en `b2849e7`.

## Limitaciones aceptadas
- El verificador no entiende la prosa: no detecta marcadores usados con otro sentido ni direcciones invertidas. Está en ADR-002 y la Fase 5 lo medirá como «error silencioso».

## Fuera de la fase
- El bucle del agente, los proveedores LLM, la caché y las trazas (Fase 4).
- `run_sql` del agente B (Fase 5).
