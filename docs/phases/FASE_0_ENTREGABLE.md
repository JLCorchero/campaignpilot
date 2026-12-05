# Fase 0 — Entregable: esqueleto, gobierno y contratos

- **Rama:** `fase-0-esqueleto` (8 commits sobre `main`)
- **Plan:** `docs/superpowers/plans/2026-12-05-fase-0-esqueleto.md`
- **Estado:** implementada, pendiente de la auditoría de cierre

## Qué se entrega
| Tarea | Resultado | Commits |
|---|---|---|
| D0 | `AGENTS.md`, `MEMORY.md`, `SPEC.md`, ADR-001 (stack y coste), ADR-002 (arquitectura del agente), ADR-003 (protocolo de evaluación) | `1150e5b` |
| T0.1 | Paquete `campaignpilot` (layout src, uv, hatchling), `Settings` (pydantic-settings, claves `SecretStr` opcionales, `llm_temperature=0.0`) con `get_settings()` cacheado, Makefile (`install`, `lint`, `test`, `check`, `smoke`), `.env.example` | `da9d473` (rojo) → `52e0566` (verde) |
| T0.2 | `contracts.py`: enums `Channel`, `RootCause`, `Lever`, `AnswerStatus`; modelos `Evidence`, `EvidenceRef`, `Claim`, `Action`, `AgentAnswer` inmutables, `extra="forbid"`, sin cadenas vacías; reglas de coherencia estado ↔ causas/acciones/claims | `0755cda` (rojo) → `370ed36` (verde) |
| Otros | El diario técnico pasa a Obsidian; se eliminan los mini-retos; las skills `pydantic` y `python-testing-patterns` se cargan en los workers | `8c0ff44`, `dcfc2fd`, `c4a6210` |

## Verificación
- `make check`: ruff check y ruff format sin avisos; **23 tests en verde** (3 de configuración y 20 de contratos).
- `make smoke`: `import campaignpilot` sale con código 0.
- Hay dos commits por ticket. Los tests no se han tocado entre `test` y `feat`: `git diff 0755cda 370ed36 -- tests/` y `git diff da9d473 52e0566 -- tests/` salen vacíos.

## Foco de revisión del plan, cubierto
1. Secretos en logs → `test_secret_not_exposed`.
2. Arranque sin `.env` → `test_settings_without_env_file`.
3. Respuesta incoherente → `test_answered_requires_claims`, `test_abstention_rejects_*`.
4. Causas duplicadas o más de dos → `test_root_causes_*`.
5. Acción sin evidencia o con `requires_human=False` → `test_action_*`.

## Desviaciones
- En la Etapa 1 de T0.2, el stub mantuvo `AnswerStatus` completo, para que el fallo fuera por aserción y no por error de colección. Aceptada.
- T0.1 aísla el entorno en los tres tests, no solo en el primero. Aceptada.

## Pendiente fuera de la fase
- La compatibilidad del esquema JSON con el modo estricto de Groq y Gemini se aplaza a la Fase 4 (adaptador de esquema).
- Crear el repo privado en GitHub y hacer push requiere la confirmación del usuario.
