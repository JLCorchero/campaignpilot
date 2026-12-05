# Fase 0 — Esqueleto del proyecto: plan de implementación

> **Para agentes:** este plan se ejecuta con el protocolo SDD + TDD v2.1 de `AGENTS.md` (Opus orquesta; los workers implementan; dos commits por ticket: `test(T<N>)` en rojo → `feat(T<N>)`). Los pasos usan casillas (`- [ ]`).

**Objetivo:** dejar CampaignPilot con el marco de trabajo y el contrato de datos fijados, de modo que la Fase 1 arranque sin decisiones abiertas: documentos de gobierno (`AGENTS.md`, `MEMORY.md`, `SPEC.md`, ADR), esqueleto Python con `make check` en verde y los contratos Pydantic compartidos.

**Arquitectura:** paquete `campaignpilot` en `src/` (layout src), gestionado con uv. La Fase 0 solo crea la configuración (`config.py`) y los contratos (`contracts.py`); el resto de módulos llega en fases posteriores.

**Stack:** Python 3.12, uv, Pydantic v2, pydantic-settings, pytest, ruff, make.

**Spec:** `docs/superpowers/specs/2026-12-05-campaignpilot-design.md`

## Restricciones globales
- Idioma: español en docs, docstrings, comentarios, mensajes de error y commits; inglés en identificadores.
- Python `>=3.12`; `.python-version` = `3.12`.
- Coste 0 € en el producto; ninguna dependencia de pago. Excepción solo para evaluación (se decide por ADR en la Fase 5, no aquí).
- Sin LangChain/LangGraph ni frameworks de agentes.
- `make check` = `ruff check` + `ruff format --check` + `pytest`, excluyendo `.agents/`.
- Nunca leer ni imprimir `.env`; solo comprobar que una clave existe.
- `docs/DIARIO_TECNICO.md` en `.gitignore` (ya está).
- Rama de la fase: `fase-0-esqueleto` desde `main`.

## Foco de revisión
1. **Secretos en logs:** `repr()`/`str()` de `Settings` con claves cargadas no debe mostrar el valor → test en T0.1.
2. **Arranque sin `.env`:** `Settings()` debe funcionar sin fichero ni variables (las claves son opcionales hasta la Fase 4) → test en T0.1.
3. **Respuesta incoherente del LLM:** `status="no_anomaly"` con causas, o `answered` sin claims, debe fallar en validación, no llegar al verificador → tests en T0.2.
4. **Causas duplicadas o más de dos** en `root_causes` → error de validación → test en T0.2.
5. **Acción sin evidencia o con `requires_human=False`** → error de validación → test en T0.2.

---

### Tarea D0: documentos de gobierno (Orquestador; ruta protegida, sin worker)

**Ficheros:**
- Crear: `AGENTS.md`, `MEMORY.md`, `SPEC.md`
- Crear: `docs/adr/ADR-001-stack-y-coste.md`, `docs/adr/ADR-002-arquitectura-agente.md`, `docs/adr/ADR-003-protocolo-evaluacion.md`

- [ ] **Paso 1: `AGENTS.md`.** Visión e invariantes (§1-§3 del diseño), bloque «Protocolo SDD + TDD (v2.1)» de la plantilla de Obsidian con los placeholders rellenados:
  - `<IDIOMA>` = español; `<COMANDO_TESTS>` = `make check`; `<SMOKE_REAL>` = `make smoke` (en la Fase 0: `uv run python -c "import campaignpilot"`; se amplía en cada fase).
  - Rutas protegidas: `SPEC.md`, `AGENTS.md`, `MEMORY.md`, `docs/adr/`, `src/campaignpilot/contracts.py`, `pyproject.toml`, `uv.lock`, `eval/config/`, `eval/scenarios/` y, desde la Fase 4, `src/campaignpilot/api/`.
  - Tabla de agentes tal cual la plantilla (Opus 5.5, Haiku 5.5, GPT-6 Luna, Gemini 4 Neon medium).
  - Roadmap de fases 0-6 con la duración (6 semanas; MVP desplegado al final de la semana 3).
- [ ] **Paso 2: `MEMORY.md`** (< 150 líneas, se sobrescribe): foto actual, reglas acordadas (idioma, informes breves, consulta previa, Neon pre-revisa planes y ADR, diario local), invariantes, decisiones del usuario (§12 del diseño), hallazgos abiertos, comandos.
- [ ] **Paso 3: `SPEC.md`** (≤ 120 líneas): índice vivo que apunta al diseño, a los ADR y a `contracts.py`; contrato público (enums y `AgentAnswer`), SLO de la demo (a fijar en la Fase 4) y estado por fase. No duplica el diseño.
- [ ] **Paso 4: ADR.**
  - ADR-001: stack y coste 0 € del producto; proveedores LLM (Groq → Gemini → OpenRouter, `temperature=0`); excepción de coste solo para la evaluación, con modelo, estimación y tope a aprobar antes del primer gasto; React + shadcn + HF Spaces + Vercel/Cloudflare.
  - ADR-002: enfoque A (herramientas tipadas, libro de evidencias, marcadores `{ev_N}`, renderizador y verificador deterministas, sin aritmética en el LLM) y rivales B y C.
  - ADR-003: protocolo de evaluación (escenarios, split, métricas deterministas, un solo modelo por ejecución sin fallback, pausa y reanudación). **Las reglas de decisión numéricas quedan marcadas como «pendiente: se fijan antes de la primera ejecución sobre `test`»**.
- [ ] **Paso 5: pre-revisión de Neon de los ADR redactados** (el plan ya la tuvo) antes del commit de D0. Resolver los P0 antes de seguir.
- [ ] **Paso 6: commit** `docs(fase-0): AGENTS, MEMORY, SPEC y ADR iniciales`.

---

### Tarea T0.1: esqueleto Python, configuración y `make check` (Implementador A · Haiku 5.5)

**Ficheros:**
- Crear: `pyproject.toml`, `.python-version`, `Makefile`, `.env.example`
- Crear: `src/campaignpilot/__init__.py`, `src/campaignpilot/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produce: `campaignpilot.__version__: str = "0.1.0"`; `campaignpilot.config.Settings` (pydantic-settings, `env_file=".env"`, `extra="ignore"`) con `groq_api_key`, `google_api_key`, `openrouter_api_key`: `SecretStr | None = None`; `llm_temperature: float = 0.0`; `data_dir: Path = Path("data")`. Función `get_settings() -> Settings` con `functools.lru_cache`.

**Valores fijados:** dependencias `pydantic>=2.9`, `pydantic-settings>=2.6`; grupo `dev`: `pytest>=8`, `ruff>=0.6`. Ruff: `line-length = 100`, `target-version = "py312"`, `extend-exclude = [".agents"]`, `select = ["E","F","I","B","UP","N","SIM","RUF"]`. Pytest: `testpaths = ["tests"]`, `addopts = "-q --strict-markers"`. Makefile con objetivos `install` (`uv sync --all-groups`), `lint`, `test`, `check`, `smoke`, como en FinRAG. `.env.example` con las tres claves sin valor.

- [ ] **Paso 1: tests en rojo** en `tests/test_config.py`:
  - `test_settings_without_env_file(tmp_path, monkeypatch)`: `chdir(tmp_path)`, borrar las tres variables → `Settings()` tiene las tres claves en `None` y `llm_temperature == 0.0`.
  - `test_secret_not_exposed(monkeypatch)`: con `GROQ_API_KEY="sk-test-123"` → `"sk-test-123" not in repr(s)` y `not in str(s)`, y `s.groq_api_key.get_secret_value() == "sk-test-123"`.
  - `test_get_settings_is_cached()`: `get_settings() is get_settings()`; una fixture `autouse` llama a `get_settings.cache_clear()` antes y después de cada test.
  Stubs mínimos para que fallen por aserción, no por import.
- [ ] **Paso 2:** `uv run pytest tests/test_config.py -v` → FAIL por aserción. Entrega 1 con la salida.
- [ ] **Paso 3 (Opus):** revisión de tests → commit `test(T0.1): tests en rojo (Entrega 1)`.
- [ ] **Paso 4:** implementación mínima.
- [ ] **Paso 5:** `make check` → todo verde; `make smoke` → sale con 0.
- [ ] **Paso 6 (Opus):** `git diff --stat` sin rutas protegidas fuera del ticket (aquí `pyproject.toml` y `uv.lock` están autorizados) → commit `feat(T0.1): esqueleto Python, Settings y make check`.

---

### Tarea T0.2: contratos compartidos (Implementador A · Haiku 5.5)

**Ficheros:**
- Crear: `src/campaignpilot/contracts.py`
- Test: `tests/test_contracts.py`

**Autorización:** `src/campaignpilot/contracts.py` es ruta protegida; este ticket la autoriza expresamente al worker. Tras el commit vuelve a ser solo del Orquestador.

**Interfaces:**
- Consume: nada de T0.1 salvo el paquete.
- Produce (en `campaignpilot.contracts`, todos los modelos con `model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)`; todos los `str` de los modelos con `min_length=1`):
  - `EvidenceId = Annotated[str, Field(pattern=r"^ev_\d+$")]`, compartido.
  - `Channel(StrEnum)`: `google_search`, `meta`, `tiktok`, `email`.
  - `RootCause(StrEnum)`: `cpc_increase`, `cvr_drop`, `tracking_loss`, `budget_cap`, `creative_fatigue`. (La semana sana no es una causa: se expresa con `status="no_anomaly"` y `root_causes=[]`; decisión de Opus.)
  - `Lever(StrEnum)`: `raise_budget`, `shift_budget`, `adjust_bid`, `fix_tracking`, `refresh_creative`, `review_landing`. (Sin `no_action`: «no hacer nada» es `actions=[]`; decisión de Opus tras la pre-revisión de Neon.)
  - `AnswerStatus(StrEnum)`: `answered`, `no_anomaly`, `insufficient_data`, `out_of_scope`.
  - `Evidence`: `evidence_id: EvidenceId`, `metric: str`, `entity: str`, `period: str`, `value: float` (`allow_inf_nan=False`), `unit: str`.
  - `EvidenceRef`: `evidence_id: EvidenceId`, `metric`, `entity`, `period` (`str`).
  - `Claim`: `text_template: str`, `refs: list[EvidenceRef]` (puede ser vacía: así se explica una abstención sin cifras).
  - `Action`: `lever: Lever`, `target_entity: str`, `evidence_ids: list[EvidenceId]` (≥ 1, sin duplicados), `requires_human: Literal[True]` **sin valor por defecto** (debe aparecer en `required` del esquema para el modo estricto).
  - `AgentAnswer`: `status: AnswerStatus`, `root_causes: list[RootCause]` (0-2, sin duplicados), `claims: list[Claim]`, `actions: list[Action]`.
- Reglas de `AgentAnswer` (validador de modelo): `answered` ⇒ ≥ 1 claim; `no_anomaly`, `insufficient_data` y `out_of_scope` ⇒ `root_causes == []` y `actions == []`.
  - Estas reglas no comprueban marcadores ni cifras: eso es el verificador de la Fase 3.

- [ ] **Paso 1: tests en rojo** en `tests/test_contracts.py` (aserción sobre el campo o el error exacto, nunca sobre el texto completo):
  - `test_enum_values_match_spec`: los conjuntos de valores de `Channel`, `RootCause`, `Lever` y `AnswerStatus` son exactamente los listados arriba.
  - `test_valid_answer_roundtrip`: un `AgentAnswer` `answered` con una causa, un claim con un `EvidenceRef` y una acción → `AgentAnswer.model_validate_json(a.model_dump_json()) == a`.
  - `test_answered_requires_claims`: `answered` con `claims=[]` → `ValidationError`.
  - `test_abstention_rejects_causes` (parametrizado con `no_anomaly`, `insufficient_data`, `out_of_scope`): con `[RootCause.cpc_increase]` → `ValidationError`.
  - `test_abstention_rejects_actions` (mismo parametrizado): con una `Action` válida → `ValidationError`.
  - `test_abstention_with_explanation_claim`: `insufficient_data` con un claim de `refs=[]` → válido.
  - `test_root_causes_max_two` y `test_root_causes_no_duplicates` → `ValidationError`.
  - `test_action_requires_evidence`: `evidence_ids=[]` → `ValidationError`.
  - `test_action_requires_human_true`: `requires_human=False` u omitido → `ValidationError`.
  - `test_action_evidence_ids_unique_and_valid`: `["ev_1","ev_1"]` y `["x"]` → `ValidationError`.
  - `test_blank_strings_rejected`: `target_entity="   "` y `text_template=""` → `ValidationError`.
  - `test_evidence_value_finite`: `value=float("nan")` y `float("inf")` → `ValidationError`.
  - `test_evidence_id_pattern`: `"ev_12"` válido; `"12"`, `"ev_"`, `"EV_1"` → `ValidationError`.
  - `test_extra_fields_forbidden`: un campo `answer` adicional en el JSON → `ValidationError` (el LLM no puede colar texto libre).
  - `test_json_schema_exportable`: `AgentAnswer.model_json_schema()` contiene `"root_causes"` en `properties` con `maxItems == 2`, y en el esquema de `Action` `requires_human` está en `required`. (La compatibilidad con el modo estricto de Groq/Gemini —`$defs`, `pattern`, `const`— se resuelve con un adaptador de esquema en la Fase 4, no aquí.)
- [ ] **Paso 2:** `uv run pytest tests/test_contracts.py -v` → FAIL por aserción. Entrega 1.
- [ ] **Paso 3 (Opus):** revisión → commit `test(T0.2): tests en rojo (Entrega 1)`.
- [ ] **Paso 4:** implementación mínima.
- [ ] **Paso 5:** `make check` en verde.
- [ ] **Paso 6 (Opus):** diff limitado a los dos ficheros → commit `feat(T0.2): contratos Pydantic compartidos`.

---

### Cierre de la Fase 0 (Orquestador)

- [ ] Entregable `docs/phases/FASE_0_ENTREGABLE.md`.
- [ ] Auditoría de cierre de Neon (verificación TDD ticket a ticket) → filtro YAGNI.
- [ ] Actualizar `MEMORY.md` y `SPEC.md`.
- [ ] Ficha de entrevista por bloque en `docs/DIARIO_TECNICO.md` (local) y mini-reto para el usuario.
- [ ] Merge `fase-0-esqueleto` → `main` con el visto bueno del usuario.
- [ ] **Requiere confirmación del usuario:** crear el repositorio privado en GitHub y hacer push (acción hacia fuera).
