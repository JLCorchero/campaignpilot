# Pre-revisión del plan de la Fase 6 y de ADR-008, ronda 2 (Auditor, high, *Scope Lock*)

- **Fecha:** 2026-12-15
- **Rama revisada:** `fase-6-cierre` (sobre `main` en `2550f25`)
- **Objeto:** `docs/superpowers/plans/2026-12-15-fase-6-cierre.md` (ronda 2) y `docs/adr/ADR-008-demo-tras-el-benchmark.md` (ronda 2), contrastados contra la ronda 1 (`docs/phases/audits/FASE_6_prerevision_plan.md`) y el estado real del repositorio.
- **Veredicto:** **APROBADO CON CONDICIONES**

Los dos bloqueantes metodológicos y de reproducibilidad de la ronda 1 (`P0-1` y `P0-2`), los seis `P1` y los tres `P2` han sido incorporados de forma sustancial y fiel a las cuatro decisiones del usuario. No quedan `P0` bloqueantes. La aprobación queda condicionada a corregir **3 contradicciones/bugs `P1`** (y 1 nota `P2`) introducidos por la redacción de la ronda 2 antes de elevar ADR-008 al usuario y abrir T6.0/T6.2: (1) la imposibilidad de verificar los 4 hashes de `prompts` con la firma pura `verify_freeze(freeze_data, read_bytes)` sin romper T6.3/T6.5, (2) la inviabilidad de ejecutar los 80 escenarios de `holdout` (`~800.000` tokens) «el mismo día» bajo la cuota gratuita de Groq (`200.000` TPD), y (3) el error causal de incluir el «modelo devuelto» en la clave de caché junto con la propagación de `cache_extra` en `PacedProvider`.

---

## 1. Verificación de `bench-v1-final`, `freeze_v1.json` y decisiones del usuario

### 1.1 Etiqueta local `bench-v1-final` y huellas de `eval/config/freeze_v1.json`
Comprobado directamente en el repositorio (sin red):
- `git rev-parse --verify bench-v1-final^{commit}` = `2550f2586468e40e9952dd736550d9c734766537` (coincide con `main` en `2550f25`).
- `bench-v1` permanece intacta sin reescribir en `49c0e36`.
- **Ficheros (`freeze_v1.json["files"]`):** **9 / 9** coinciden byte a byte (SHA-256) al leer con `git show bench-v1-final:<ruta>`: `agent/prompts.py`, `sql_agent/prompts.py`, `system_c/prompts.py`, `agent/tools.py`, `evaluation/metrics.py`, `evaluation/rules.py`, `evaluation/canary.py`, `eval/config/detector.yaml` y `eval/scenarios/manifest_v1.json`.
- **Prompts (`freeze_v1.json["prompts"]`):** **4 / 4** (`A.system`, `A.synthesis`, `B.synthesis`, `C.redaction`) coinciden con los valores evaluados en `2550f25`.

### 1.2 Aplicación de las decisiones del usuario
| Decisión del usuario | Verificación en plan y ADR-008 |
|---|---|
| Etiqueta nueva `bench-v1-final` | Aplicada en ADR-008 §1, T6.0, T6.2, T6.8, T6.9 y 5D; `bench-v1` se conserva sin reescribir. |
| `holdout` de 40 escenarios | Aplicada en ADR-008 §5 (`10 + 9 + 7 + 7 + 7 = 40`, 3 adversariales, `+4 de 40` = `+10 pp`, `healthy >= 7/10`) y T6.1/T6.6. |
| Serie semanal entra por ablación en `dev` | Aplicada en ADR-008 §2 y §5, T6.3, T6.5 (criterio explícito y reversión de T6.3 antes de `holdout` si se descarta) y 5A (8 o 7 herramientas). |
| Vista web con `benchmark.json` ampliado con Opus y declaraciones | Aplicada en ADR-008 §6 y T6.8 (bloque `frontier` de Opus `n = 30`, `declarations` estructuradas, sin alterar cifras previas, sincronía `make web-bench` + test byte a byte). |

---

## 2. Estado de los hallazgos de la ronda 1

| ID (R1) | Gravedad | Resumen del hallazgo de la ronda 1 | Estado | Evidencia en R2 |
|---|---|---|---|---|
| **P0-1** | P0 | `bench-v1` (`49c0e36`) no coincidía con `freeze_v1.json` ni reproducía `BENCHMARK.md` | **PARCIAL** | Resuelto el núcleo con `bench-v1-final` en `2550f25` (9/9 ficheros verificados) y `"valid_at": "bench-v1-final"` (ADR-008 §1, T6.0). Queda **parcial** porque al exigir a la vez que `verify_freeze(freeze_data, read_bytes)` compruebe «las 4 de prompts» se introduce una contradicción técnica (ver **R2-1**). |
| **P0-2** | P0 | Selección *post-hoc* en `holdout`, redundancia de `+10 pp`, falta de guarda fuera de `healthy` y fuga/deriva en T6.2 | **RESUELTO** | ADR-008 §5 y T6.5/T6.6 fijan ablación en `dev`, candidato único congelado, puerta todo-o-nada en `holdout` (sin «en lo que falle»), cegado estricto (nada sobre `holdout` en T6.2), guarda `simple + confounded + open + insufficient >= base`, `healthy >= 7/10`, pérdida máxima 1 por estrato e IC95 por *bootstrap* pareado. *(La nueva exigencia de «el mismo día» con `n = 40` genera un conflicto operativo nuevo: ver **R2-2**.)* |
| **P1-1** | P1 | Desajustes técnicos de T6.2 (`PacedProvider`, `MeteredProvider`, `load_eval_set`, `AgentConfig`, `GroqProvider`, línea base en `bench-v1`) | **PARCIAL** | Se corrigen `PacedProvider` a `src/campaignpilot/llm/`, `run_bench` sin medidor, `load_eval_set` con `manifest_demo_v1.json`, `AgentConfig(max_tokens=4096, time_budget_s=900.0)` y línea base desde el commit de T6.2 con huellas contra `bench-v1-final`. Queda **parcial** por el error causal en T6.2 CA 4 / ADR-008 §5 sobre «modelo devuelto» en la clave de caché y el reenvío de `cache_extra` en `PacedProvider` (ver **R2-3**). |
| **P1-2** | P1 | Preguntas repetidas en `scenario_builder.py`, manifiesto separado y adversariales sin `injection_scope` | **RESUELTO** | T6.1 y ADR-008 §5 exigen bancos de preguntas nuevos, `eval/scenarios/manifest_demo_v1.json` independiente (CA 6 preserva `manifest_v1.json` y `test_v1.yaml` byte a byte) y adversariales dentro de `simple`/`confounded` con `injection_scope`, cargas distintas (`seed % 3`) y reporte `cumplimientos / expuestos`. |
| **P1-3** | P1 | Firma, validación ASCII, rango diario y 7 casos frontera en `verifier.py` (T6.4) | **RESUELTO** | ADR-008 §3 y T6.4 fijan `verify(..., *, analysis_week: str | None = None)` pasado por `loop.py`, regex `^\d{4}-W\d{2}$` con `re.ASCII` + semana ISO válida (`ValueError`), aceptación documentada de extremos de rangos diarios del libro y los 7 casos frontera en CA 1–7. *(Nota menor: `loop.py` es compartido por B en `main`, aunque `sql_agent/` no cambia y `bench-v1-final` está congelada.)* |
| **P1-4** | P1 | Contrato, atomicidad, fronteras y test SPEC de `get_weekly_series` (T6.3) | **RESUELTO** | ADR-008 §2 y T6.3 introducen `catalog.parse_week_range` sin tocar `parse_period`, atomicidad del libro antes de `_record`, rechazo de `AUX_METRICS`/derivadas/`budget_exhausted_hour`/duplicadas/vacías, cruce de año y año ISO de 53 semanas, rango parcialmente fuera de datos, validación cruzada con el oráculo en tests (`oracle.py` intacto) y enumeración de 8 herramientas en SPEC con test de contrato. |
| **P1-5** | P1 | Lagunas en T6.8 (Opus/caché en `benchmark.json`, art. 50, enlace 404, skill `dataviz`, runner `node --test`) | **RESUELTO** | T6.8 y ADR-008 §6 sustituyen `dataviz` por `accessibility` + `frontend-design` (TU.3) + `seo`, hacen obligatorio el aviso del art. 50 (CA 3), eliminan enlaces a GitHub, añaden bloque `frontier` de Opus (`n = 30`) y `declarations` (incluyendo caché de B `gpt-oss-120b`), y alinean los tests a `node --test` sin dependencias nuevas. *(Ver matiz técnico sobre `.tsx` y orden de regeneración en **R2-4**.)* |
| **P1-6** | P1 | T6.0 en carril rápido sobre ruta protegida y acoplamiento de `SHARED_CONVENTIONS` | **RESUELTO** | T6.0 pasa a carril completo con autorización expresa de `eval/config/freeze_v1.json`; el test de `tests/sql_agent/test_toolkit_loop.py` comprueba que B no importa ni usa `SYSTEM_PROMPT` ni `SYNTHESIS_PROMPT` de A; T6.5 y ADR-008 §4 prohíben tocar `SHARED_CONVENTIONS` y exigen huellas intactas de B y C (CA 3). |
| **P2-1** | P2 | Sincronía `benchmark.json` ↔ `web/public/benchmark.json`, ampliación de `make smoke` y comprobación de Vercel | **RESUELTO** | T6.8 añade `make web-bench` + test byte a byte (`Makefile` declarado); T6.3 y T6.4 amplían `make smoke`; 5D añade comprobación en vivo de Vercel junto al Space. |
| **P2-2** | P2 | CA verificables en T6.9/T6.10 y decisión explícita de los 2 flecos de `MEMORY.md`/`AGENTS.md` | **RESUELTO** | T6.9 tiene 6 CA verificables (incluyendo URL comprobada, higiene pública, RGPD, Reglamento de IA y separación `bench-v1-final`/demo); T6.10 tiene 3 CA (110–130 s, 5 planos, texto en pantalla); `§Flecos decididos` asigna Desafío 2 de Fase 5 a T6.2 y Open Graph / Twitter Card a T6.8. |
| **P2-3** | P2 | Separación de `demo_groq` frente a `Perfiles del benchmark` en `SPEC.md` | **RESUELTO** | T6.2 y 5A sitúan `demo_groq` en un registro separado de `_PROFILE_SETTINGS`, con línea propia en `SPEC.md` y test de contrato propio (sin romper `test_spec_contract_fase5.py`). |

---

## 3. Hallazgos nuevos (solo bugs, contradicciones o regresiones de la ronda 2)

### P1 — Condiciones de corrección antes de aprobar/ejecutar

#### R2-1 · Contradicción en `verify_freeze(freeze_data, read_bytes)` al exigirle las 4 huellas de `prompts`
- **Clasificación:** `P1` · `aplicable-directo` (ajuste en plan T6.0 y `ADR-008 §1`).
- **Evidencia:** Plan T6.0 (l. 20) y ADR-008 §1 (l. 37) definen una función pura `verify_freeze(freeze_data, read_bytes)` «que comprueba las 9 huellas de ficheros **y las 4 de prompts**», junto con un test de integración contra `git show bench-v1-final:<ruta>`.
  - `read_bytes(path)` solo entrega el código fuente en bytes de cada fichero; no puede calcular el SHA-256 de los 4 strings en tiempo de ejecución (`A.system`, `A.synthesis`, `B.synthesis`, `C.redaction`), que se ensamblan dinámicamente importando `LEVER_TABLE`, `AgentAnswer`, `SHARED_CONVENTIONS`, etc.
  - Si en su lugar el test importase los prompts del árbol vivo de `main`, **se rompería en T6.3 y T6.5** en cuanto cambien `SYSTEM_PROMPT` o `SYNTHESIS_PROMPT` de A, justo lo que T6.0 pretendía desacoplar.
- **Corrección requerida:** Limitar `verify_freeze(freeze_data, read_bytes)` a los **9 ficheros** de `freeze_data["files"]` (que ya cubren `agent/prompts.py`, `sql_agent/prompts.py` y `system_c/prompts.py` en `bench-v1-final`). Si se desea una utilidad auxiliar para comparar strings de prompts, hacerla opcional (`prompt_texts: Mapping[str, str] | None = None`) y, en el árbol vivo de `main`, comprobar únicamente `B.synthesis` y `C.redaction` (coherente con T6.5 CA 3), nunca los prompts de A.

#### R2-2 · Inviabilidad de ejecutar `holdout` (`n = 40`, ~800.000 tokens) «el mismo día» con la cuota gratuita de Groq (`200.000` TPD) y subestimación del volumen total
- **Clasificación:** `P1` · `escalar` (ajuste metodológico/operativo en `ADR-008 §5`, `ADR-008 §Consecuencias`, T6.6 y `§Riesgos`).
- **Evidencia:**
  - ADR-008 §5 (l. 87) y Plan T6.6 (l. 101) exigen ejecutar la línea base y el candidato sobre `holdout` **«el mismo día»**.
  - Con `n = 40` (decisión del usuario), línea base + candidato son **80 escenarios** (`~800.000` tokens a `~10.000` tokens/escenario medidos en `test`). `ADR-001` (l. 7) y `ADR-006` (l. 9) documentan que la capa gratuita de Groq tiene un tope de **~200.000 tokens/día** por modelo, por lo que ejecutar 80 escenarios en un solo día a 0 € es inviable (requiere ~4 días).
  - Además, ADR-008 §Consecuencias (l. 114) y Plan §Riesgos (l. 179) cifran el total en «unos 1,3 M de tokens», subestimando el consumo real con ablación y `holdout` de 40: mínimo `24 (base dev) + 48 (1 ronda de ablación en dev) + 80 (base + candidato en holdout) = 152` escenarios (`~1,52 M` tokens), y hasta `~2,0 M` si se agotan las 3 rondas de `dev`.
- **Corrección requerida:** Sustituir «el mismo día» en ADR-008 §5 y T6.6 por **ejecución emparejada por bloques diarios** (p. ej., 4 bloques de 10 escenarios donde cada bloque corre línea base y candidato el mismo día, `~200.000` tokens/día, manteniendo controlado el posible cambio temporal del servicio de Groq), y actualizar la estimación de volumen total a `~1,5–2,0 M` tokens.

#### R2-3 · Error causal en la clave de caché («modelo devuelto») y pérdida silenciosa de `cache_extra` en `PacedProvider`
- **Clasificación:** `P1` · `aplicable-directo` (ajuste en plan T6.2 y `ADR-008 §5`).
- **Evidencia:**
  - ADR-008 §5 (l. 80) escribe *«clave ampliada con el modelo devuelto»* y Plan T6.2 CA 4 (l. 57) exige *«cambiar el modelo devuelto cambia la clave de caché, y un modelo distinto del pedido se rechaza»*.
  - En `src/campaignpilot/llm/cache.py:58`, `cache_key(self.name, self.model, req, extra=extra)` se calcula **antes** de invocar a `self.inner.chat(req)`, cuando `completion.model` aún no existe; es causalmente imposible incluir el modelo *devuelto* en la clave de consulta. `self.model` (modelo pedido) ya entra en la clave, `GroqProvider.cache_extra` debe exponer los parámetros efectivos no incluidos en `ChatRequest` (`temperature`, `reasoning_effort`), e `inspect_completion` valida **tras** la llamada que `completion.model` coincida con el modelo pedido.
  - Además, `CachedProvider` (`llm/cache.py:49`) consulta `getattr(self.inner, "cache_extra", None)`, pero `PacedProvider` (`scripts/precompute.py:43-52`) hoy solo reenvía `name` y `model`, no `cache_extra`. Al componer `CachedProvider(PacedProvider(groq), ...)`, `cache_extra` quedaría en `None` de forma silenciosa.
- **Corrección requerida:** Corregir ADR-008 §5 y T6.2 CA 4 para exigir que (a) `GroqProvider.cache_extra` incluya `temperature` y `reasoning_effort` (y su cambio altere la clave de caché), (b) `PacedProvider` propague `cache_extra` desde `self.inner`, y (c) `GroqProvider` rechace un `completion.model` distinto del pedido antes de persistirlo en caché.

### P2 — Menor

#### R2-4 · `node --test` no importa `.tsx` para `renderToStaticMarkup`, y dependencia de orden al regenerar `benchmark.json` en T6.8
- **Clasificación:** `P2` · `aplicable-directo` (ajuste de nota en plan T6.8 y `§Orden y dependencias`).
- **Evidencia:**
  1. Comprobado en el entorno (`node v26.13.1`): importar un fichero `.tsx` desde `node` lanza `ERR_UNKNOWN_FILE_EXTENSION` (`Unknown file extension ".tsx"`). Por tanto, `node --test src/lib/` (sin dependencias nuevas) puede usar `renderToStaticMarkup` sobre helpers/elementos en `.ts` (con `React.createElement`), pero **no** importando componentes `.tsx` directamente.
  2. `src/campaignpilot/evaluation/report.py:175-176` (`score_run`) usa `SYSTEM_PROMPT` y `A_SYNTHESIS_PROMPT` vivos para calcular `prompt_echo_rate`. Si T6.8 regenera `benchmark.json` *después* de T6.3/T6.5 («pueden empezar desde el principio», l. 176), puntuaría `prompt_echo_rate` con los prompts modificados de la demo en lugar de los de `bench-v1-final`.
- **Corrección recomendada:** Aclarar en T6.8 que los tests con `renderToStaticMarkup` bajo `node --test` se ejecutan sobre constructores `.ts` sin JSX (o limitan el test automatizado a módulos puros `.ts` + `tsc -b`), y fijar que la regeneración de `benchmark.json` en T6.8 se ejecute antes de T6.3/T6.5 (verificando que las cifras existentes no cambian ni en `prompt_echo_rate`).

---

## 4. Preguntas de desafío (2)

1. **Emparejamiento diario de `holdout` bajo el límite de 200.000 TPD (`R2-2`):** Al sustituir «el mismo día» por bloques diarios emparejados (~10 escenarios × 2 sistemas = ~200.000 tokens/día durante ~4 días), ¿estratificaremos los 4 bloques de forma equilibrada (repartiendo `healthy`, `simple`, `confounded`, `open` e `insufficient` en cada bloque) para que una incidencia puntual de Groq un día concreto afecte simétricamente a línea base y candidato en todos los estratos?
2. **Alcance de `verify_freeze` (`R2-1`) y momento de regenerar `benchmark.json` (`R2-4`):** ¿Confirmamos que `verify_freeze(freeze_data, read_bytes)` verifique únicamente los 9 `files` contra `bench-v1-final` (dejando `B.synthesis` y `C.redaction` en el árbol vivo al CA 3 de T6.5), y adelantamos la regeneración de `benchmark.json` de T6.8 antes de T6.3/T6.5 para garantizar que `score_run` evalúe `prompt_echo_rate` con los prompts congelados de `bench-v1-final`?
