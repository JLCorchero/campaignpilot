# Fase 4 — Entregable: bucle del agente A, proveedores, API y MVP desplegado

- **Rama:** `fase-4-agente-mvp`
- **Plan:** plan de fase interno. El auditor lo pre-revisó en dos rondas, y ADR-005 también: aceptado en la ronda 2, con las Enmiendas 1 y 2 del 2026-12-12, ambas aprobadas por el usuario.
- **Auditoría de cierre:** auditor independiente en sesión limpia → APROBADO CON CONDICIONES: 0 P0, 4 P1 y 4 P2.
  - Corregidos en T4.8 (TIPO 1, Implementador) y T4.9a/b (TIPO 2, decididos por el usuario).
  - Desplegados en el Space y comprobados en producción.
- **Condición de terminado:** demo pública en modo precalculado y en vivo con límite → **cumplida**.
  - **Web:** `https://campaingpilot.vercel.app`.
  - **API:** `https://jlcorchero-campaignpilot-api.hf.space`.

## Qué se entrega
| Ticket | Resultado | Commits (rojo → verde) | Implementador |
|---|---|---|---|
| D4 | ADR-005: bucle (6 turnos, 12 llamadas, síntesis estricta, un reintento), proveedores, caché, límites y despliegue | `504d899` → `ddda5bd` | Orquestador |
| T4.1 | `llm/`: Groq y OpenRouter con el SDK oficial (`max_retries=0`), `ProviderError` sin mensaje crudo, caché sha256 con escritura atómica, `strict_schema` y cadena de demo o benchmark | `4912fd9` → `dfd6c41` | Implementador |
| T4.2 | `agent/loop.py`: turnos acotados, presupuesto de tiempo, síntesis con json_schema strict, verificación, reintento único, poda o abstención y traza JSONL | `30e03e1` → `9acb40d` | Implementador |
| T4.3 | `api/`: salud, escenarios de la lista cerrada, precalculado y en vivo (503 → límite → materializar), límite diario y por IP *best-effort*, XFF solo desde proxy de confianza y CORS a un único origen | `d340a1f` → `0bcc639` | Implementador |
| Smoke | `make smoke` recorre el bucle completo con `ScriptedProvider` | `fff5e73` | Orquestador |
| T4.4a | Contexto de dominio para el modelo real: semana analizada desde los datos, ids y canales sin nombres, gramática de referencias, ejemplo de claim y tabla causa→palanca generada desde el verificador | `3dce1e5`, `5847c2a` → `b94a5d1`, `8d70b67`, `bac27c8` | Orquestador |
| T4.4 | `make canary` / `make precompute` con ritmo explícito ante 429; Groq `gpt-oss-120b` por defecto (canario: 6/8 frente a 5/8 del 20b); precalculados `sc_001`–`sc_008` revisados | `df7c95b` → `8ae9695`, `ce21c9a`, `59e6a3d` | Orquestador |
| T4.5a | `render_segments` y `segments` en `AskResponse` (cifras resaltables con su `evidence_id`) | `71e4a12` → `3e39279`, `b3f0004` | Orquestador |
| T4.5 | UI en `web/` (Vite + React + TS + Tailwind + shadcn): escenario, modo, cifras con tooltip de evidencia, acciones con aprobación humana, traza plegable, arranque en frío y errores | `1178f70` (maquetación, sin rojo) | Implementador |
| T4.6a | `api/main.py` (`create_production_app` desde `Settings`), proxies de confianza por red CIDR, paquete del Space (`make space`) y `deploy/Dockerfile` (uid 1000, `--locked`, sin dev, sin cabeceras de proxy de uvicorn) | `667e870` → `80c9e21`, `589fcca` | Orquestador |
| T4.6 | Despliegue con el usuario: Space Docker de HF (CPU basic) con `GROQ_API_KEY`, `TRUSTED_PROXIES=10.0.0.0/8` y `ALLOWED_ORIGIN`; Vercel por CLI con un `.vercelignore` que solo sube `web/` | `abee55e`, `1a134b6` | Opus + usuario |
| T4.8 | Auditoría TIPO 1: timeout HTTP de 30 s en el SDK, `CachedProvider` exige identidad de modelo, JSON válido no objeto como error-dato, tabla vacía → `insufficient_data`, `.dockerignore`, dos tests tautológicos sustituidos | `8541c17` → `76f1e66` | Implementador |
| T4.9a | Enmienda 3 de ADR-005: la IP es la más a la derecha no fiable de `X-Forwarded-For` (el primer valor lo controla el cliente); preguntas recortadas; SLO aprobado en SPEC | `2c330d8` → `3d7445a` | Orquestador |
| T4.9b | `llm_temperature` conectada a los proveedores y validada a 0 (invariante 1); `google_api_key` retirada (YAGNI) | (rojo) → `13e378c` | Orquestador |
| T4.7 | Puerta 5A: SPEC con el contrato de la API (rutas, `AskRequest`, `AskResponse`, códigos de error), `Settings`, ADR-004/005 y latencias medidas; test de contrato que lee SPEC | `e4741a6` → `abf387a` | Orquestador |

## Verificación
- `make check`: **587 tests en verde y 1 `xfail` estricto** (`sc_005`, de la Fase 2).
- `make smoke`: bucle A con 3 pasos de traza (`compare_periods`, `decompose_metric`) y respuesta verificada.
- **Producción (2026-12-12):**
  - precalculado ≈ 0,19 s de mediana (máx. 0,42 s);
  - en vivo, 1,3-2,5 s por pregunta;
  - `sc_003` en vivo, verificado: «Revisar el tracking en meta (requiere aprobación humana)»;
  - CORS solo para el origen de Vercel;
  - la web probada en el navegador sin errores de consola.

## Desviaciones respecto al plan, todas decididas por el Orquestador o el usuario
- **Implementador:**
  - T4.4a, T4.5a, T4.6a y T4.7 los implementó el Orquestador, con rojo antes de verde.
  - Surgieron al probar contra el modelo real o el despliegue, y tocan rutas protegidas o ficheros críticos.
- **Modelo:** de `gpt-oss-20b` a `gpt-oss-120b` (Enmienda 1, decisión del usuario).
- **Respaldo:** sin OpenRouter en la demo (Enmienda 2), porque la política de privacidad de la cuenta rechaza los endpoints `:free`.
- **Tests escritos por el Orquestador:**
  - corregí 3 errores de mis propios tests antes del verde: un guion sin el turno sin herramientas, el atributo `chain` y tokens de SPEC en un paréntesis;
  - ninguna corrección relajó aserciones.
- **Datos por semilla en el build:** el plan los pedía, pero no hace falta. El modo en vivo materializa el escenario en memoria en cada petición, así que la imagen no lleva `data/`.
- **Incidente de seguridad:**
  - una clave de Groq quedó expuesta al pegarla en un comando con el flag equivocado, que yo había indicado;
  - el usuario la rotó al momento;
  - nunca estuvo en el repo.

## Diferido tras la auditoría (TIPO 2, filtro YAGNI)
- **A la Fase 5, antes de congelar el agente A para el benchmark:**
  - quitar `pending_tool_turn` de la síntesis, porque algunos proveedores de pago dan 400 con mensajes `tool` sin `tools`;
  - resolver la semana sana (`sc_006` → `no_anomaly`).
- **A la Fase 6:**
  - limitar la concurrencia del modo en vivo en `/api/ask`;
  - tests de `PacedProvider`.
- **Proceso:** `8d70b67` (T4.4a) entró como `feat` con su test, sin rojo previo. Queda anotado.

## Limitaciones aceptadas
- **Semana sana:** `sc_006` responde `answered` con evidencias de `all` en lugar de `no_anomaly`.
- **Latencias de la traza:** en los precalculados son las de la caché (~1 ms), no las de Groq.
- **Contador del modo en vivo:** *best-effort*. Se pierde al reiniciar el Space; el tope duro real es la cuota de Groq.
- **Prosa:** el verificador sigue sin entenderla (ADR-002; la Fase 5 lo medirá).
- **Nombre del proyecto de Vercel:** `campaingpilot`, con la errata; si se renombra, cambia `ALLOWED_ORIGIN`.
- **Tests de la UI:** no existen ni `make check-ui`. Entran con la siguiente lógica de UI, condición de la pre-revisión de la UI.

## Fuera de la fase
- `/api/eval/summary`, el agente B, el set completo y el benchmark A/B/C (Fase 5, con ADR-006).
- UI con más vida (A + C del pre-plan del 2026-12-12) en una rama corta después del merge; la UI completa, el README, RGPD y el Reglamento de IA, en la Fase 6.
