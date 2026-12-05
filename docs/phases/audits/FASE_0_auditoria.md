## Veredicto: **APROBADO CON CONDICIONES**

### Verificación TDD y ejecución
- `make check` (ruff check, ruff format y 23 tests) y `make smoke` pasan en verde.
- **T0.1** (`da9d473` → `52e0566`) y **T0.2** (`0755cda` → `370ed36`) cumplen el flujo `test` → `feat` con `git diff -- tests/` vacío en ambos tickets, ≥1 test por criterio del plan y sin tautologías.
- [config.py](file:///Users/wesk/CampaignPilot/src/campaignpilot/config.py) y [contracts.py](file:///Users/wesk/CampaignPilot/src/campaignpilot/contracts.py) implementan las interfaces del plan y de [SPEC.md](file:///Users/wesk/CampaignPilot/SPEC.md).

---

### Hallazgos

#### P0 — Bloqueantes
Ninguno.

#### P1 — Corregir antes del merge
1. **Identificadores en español (incumple `AGENTS.md` §4):** [contracts.py](file:///Users/wesk/CampaignPilot/src/campaignpilot/contracts.py#L61-L143) usa `_ABSTENCIONES`, `_sin_duplicados`, `_evidencias_sin_duplicados`, `_causas_sin_duplicados`, `_coherencia_estado`, `valores` y `campo`; igualmente [test_contracts.py](file:///Users/wesk/CampaignPilot/tests/test_contracts.py#L22-L264) usa `ABSTENCIONES`, `_campos_con_error`, `_accion`, `estado`, `respuesta`, `esquema_*`.
   - **Enrutamiento:** escalar al Orquestador (`contracts.py` es ruta protegida; puede resolverlo o reautorizar al implementador).
2. **Estado desactualizado en los ADR:** [ADR-001-stack-y-coste.md](file:///Users/wesk/CampaignPilot/docs/adr/ADR-001-stack-y-coste.md#L3), [ADR-002-arquitectura-agente.md](file:///Users/wesk/CampaignPilot/docs/adr/ADR-002-arquitectura-agente.md#L3) y [ADR-003-protocolo-evaluacion.md](file:///Users/wesk/CampaignPilot/docs/adr/ADR-003-protocolo-evaluacion.md#L3) siguen marcados como «propuesto, pendiente del visto bueno del usuario», contradiciendo [MEMORY.md](file:///Users/wesk/CampaignPilot/MEMORY.md#L10) («ADR aprobados») y el criterio de cierre de Fase 0 en `AGENTS.md` §3.
   - **Enrutamiento:** escalar al Orquestador (ruta protegida `docs/adr/`).

#### P2 — Mejoras recomendadas
1. **Inmutabilidad sin test y `Settings` mutable cacheado:** [contracts.py](file:///Users/wesk/CampaignPilot/src/campaignpilot/contracts.py#L16) declara `frozen=True`, pero [test_contracts.py](file:///Users/wesk/CampaignPilot/tests/test_contracts.py#L1-L264) no lo comprueba. Además, [config.py](file:///Users/wesk/CampaignPilot/src/campaignpilot/config.py#L18-L30) cachea `Settings` con `lru_cache` sin `frozen=True`, lo que permite mutar la instancia compartida.
   - **Enrutamiento:** directo al implementador.
2. **Regex `\d` Unicode, tipado y docstrings residuales:** En [contracts.py](file:///Users/wesk/CampaignPilot/src/campaignpilot/contracts.py#L18), `^ev_\d+$` admite dígitos Unicode no ASCII (p. ej. `ev_١`); `^ev_[0-9]+$` es más estricto y portable a JSON Schema. Además, [contracts.py](file:///Users/wesk/CampaignPilot/src/campaignpilot/contracts.py#L66) usa `list` sin parámetro genérico, y [test_config.py](file:///Users/wesk/CampaignPilot/tests/test_config.py#L1) y [test_contracts.py](file:///Users/wesk/CampaignPilot/tests/test_contracts.py#L1) conservan «(Entrega 1, en rojo)».
   - **Enrutamiento:** directo al implementador (con autorización del Orquestador para `contracts.py`).

---

### Preguntas de desafío
1. `AGENTS.md` §1 habla de «1-3 acciones» y [SPEC.md](file:///Users/wesk/CampaignPilot/SPEC.md#L30) permite `actions=[]`, pero `AgentAnswer.actions` en [contracts.py](file:///Users/wesk/CampaignPilot/src/campaignpilot/contracts.py#L134) no tiene `max_length=3`. ¿Es deliberado dejarlo abierto o conviene acotarlo ahora para que el esquema estructurado frene listas largas del LLM?
2. `AGENTS.md` §2.1 y [ADR-001-stack-y-coste.md](file:///Users/wesk/CampaignPilot/docs/adr/ADR-001-stack-y-coste.md#L13) fijan como invariante `temperature=0`, pero `llm_temperature` en [config.py](file:///Users/wesk/CampaignPilot/src/campaignpilot/config.py#L23) acepta cualquier `float` por entorno sin validación. ¿Debería restringirse (`Literal[0.0]` o rango acotado) para evitar romper el invariante en despliegues?
3. [test_contracts.py](file:///Users/wesk/CampaignPilot/tests/test_contracts.py#L164) y [test_contracts.py](file:///Users/wesk/CampaignPilot/tests/test_contracts.py#L195) admiten tanto error en el campo como `<modelo>` para duplicados; cuando el reintento del verificador en Fase 4 reporte errores al LLM, ¿necesitamos garantizar ubicación exacta por campo o basta el error de modelo?
