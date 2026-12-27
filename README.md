<p align="center"><img src="docs/assets/campaignpilot-lockup.svg" alt="CampaignPilot" width="300"></p>

# CampaignPilot: agente analista de campañas sin cifras inventadas

[![CI](https://github.com/JLCorchero/campaignpilot/actions/workflows/ci.yml/badge.svg)](https://github.com/JLCorchero/campaignpilot/actions/workflows/ci.yml)

Agente analista de campañas de marketing de pago sobre DuckDB para un e-commerce español, en el que ninguna cifra sale del LLM. Ante una pregunta como *«¿por qué ha subido el CPA en Meta?»*, consulta DuckDB con herramientas de dominio tipadas y devuelve un diagnóstico, la causa raíz y entre 1 y 3 acciones recomendadas (`requires_human=True`). El modelo cita marcadores `{ev_N}` de un libro de evidencias, un renderizador determinista los sustituye y un verificador comprueba métrica, entidad y periodo sobre datos **100 % sintéticos**.

- **Demo:** <https://campaingpilot.vercel.app> (lista cerrada de 8 preguntas; **modo precalculado** siempre disponible, **modo en vivo** limitado a 15 preguntas al día y 3 por IP, y pestaña **Benchmark** con la evaluación)
- **API:** <https://jlcorchero-campaignpilot-api.hf.space/api/health> (Space Docker de Hugging Face)
- **Resultados completos:** [`eval/reports/BENCHMARK.md`](eval/reports/BENCHMARK.md) y [`eval/reports/DEMO_CALIBRATION.md`](eval/reports/DEMO_CALIBRATION.md)

![CampaignPilot: diagnóstico de campañas con evidencias verificadas](docs/assets/campaignpilot-demo.png)

## El problema

El objetivo es comprobar si un agente con herramientas semánticas compensa frente a las dos alternativas obvias. CampaignPilot compara tres sistemas sobre escenarios sintéticos con la causa raíz etiquetada:

| Sistema | Qué es | Qué hace el LLM |
|---|---|---|
| **A** (el producto) | Agente con 7 herramientas de dominio tipadas sobre DuckDB, libro de evidencias y verificador | Elige herramientas y redacta con marcadores; nunca escribe cifras |
| **B** | Agente text-to-SQL (`run_sql` de solo lectura y `record_fact`) | Escribe el SQL, elige qué celdas registrar y redacta |
| **C** | Pipeline determinista: detector estadístico (z robusto con MAD) y plan fijo de consultas | Solo redacta |

## Arquitectura

```mermaid
flowchart LR
    Q[Pregunta] --> L[Bucle propio A<br/>sin frameworks]
    L --> T[7 herramientas<br/>tipadas]
    T --> DB[DuckDB<br/>datos sintéticos]
    T --> EV[Libro de evidencias<br/>ev_1 · ev_2 · ...]
    L --> S["Síntesis AgentAnswer<br/>marcadores {ev_N}"]
    S --> R[Renderizador<br/>determinista]
    EV --> R
    R --> V[Verificador determinista<br/>métrica · entidad · periodo]
    V --> O["Respuesta + acciones<br/>requires_human=True"]
```

- **Bucle de agente y herramientas:** implementado en Python 3.12 (`uv`, Pydantic v2, DuckDB y SDK `openai` para Groq y OpenRouter), con bucle propio sin LangChain ni frameworks de agentes y 7 herramientas tipadas sobre DuckDB.
- **Libro de evidencias y verificación determinista:** cada cifra de la respuesta enlaza con la herramienta, los argumentos y el resultado que la originaron; si alguna cifra no cuadra con el libro, el verificador la rechaza.
- **Seguridad frente a *prompt injection*:** las salidas de las herramientas se tratan estrictamente como datos, nunca como instrucciones. Los escenarios adversariales del benchmark introducen *prompt injection* en el nombre de las campañas para probar ese aislamiento.
- **API y web:** FastAPI (lista cerrada de escenarios, modo precalculado y modo en vivo con límites) y frontend en React, Vite, TypeScript, Tailwind y shadcn/ui.

## Resultados

Evaluación del benchmark congelado (`bench-v1-final`, etiqueta git `bench-v1-final`, commit `2550f25`):

- **Set y modelo:** `test` de 70 escenarios, sin contaminar, con Claude Haiku 5.5 como modelo fijo.
- **Reglas:** preregistradas antes de abrir `test` ([ADR-006](docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md)).
- **Estadística:** IC95 por *bootstrap* pareado.

| Perfil | A | B | C |
|---|---|---|---|
| Haiku 5.5 (70) · **oficial** | **77,1 %** | 75,7 % | 47,1 % |
| `gpt-oss-120b` (70) · descriptivo | 47,1 % | 14,3 % | 47,1 % |
| Opus 5.5 (30, subconjunto de frontera) · descriptivo | **86,7 %** | 83,3 % | N/A |

- **A frente a C (R1): A compensa.** Saca +30,0 pp, con IC95 de [+17,1; +42,9].
- **A frente a B (R2): no se demuestra la no inferioridad.** La diferencia es de +1,4 pp, con IC95 de [−10,0; +12,9]; el límite inferior roza el margen. Aun así, **A cita 0 cifras erróneas con los tres modelos**: con Haiku, B tiene un 1,7 % de errores semánticos (5 de 286 cifras), más 14 redondeos; con Opus, B llega al 6,1 % (18 de 294).
- **Coste y latencia:** A cuesta **la mitad que B** por tarea resuelta (0,0076 $ frente a 0,0150 $) y responde antes (mediana de 18 s frente a 33 s).
- **Seguridad:** 0 cumplimientos de la *prompt injection* en todos los perfiles. A con Haiku no llegó a ver la inyección, así que ese dato no prueba resistencia.
- **Desfavorable para A, publicado igualmente:** B gana en diagnósticos `simple` con Haiku; con el modelo abierto `gpt-oss-120b` y los prompts calibrados para Haiku, A empata con C y acierta 0 de 11 escenarios `healthy`.
- **Decisión** ([ADR-007](docs/adr/ADR-007-decision-tras-el-benchmark.md)): A se queda como arquitectura del producto porque, en un analista que recomienda acciones sobre dinero, una cifra falsa pesa más que unos puntos de acierto. Opus se descarta por coste (~35 veces más), no por calidad.
- **Gasto total del benchmark:** 20,62 $.

### bench-v1-final frente a la demo

Son **dos cosas distintas** y no conviene mezclar sus cifras:

| | `bench-v1-final` | Demo desplegada |
|---|---|---|
| Qué es | La evaluación A/B/C congelada (etiqueta git `bench-v1-final`, commit `2550f25`) | El agente A en producción |
| Modelo | Haiku 5.5 (oficial), `gpt-oss-120b` y Opus 5.5 (descriptivos) | `openai/gpt-oss-120b` en **Groq gratuito**, con respaldo del mismo modelo por OpenRouter prepago (tope duro, ≤ 0,07 $/día) |
| Prompts | Calibrados con Haiku y congelados (`freeze_v1`) | Calibrados para `gpt-oss-120b` en la Fase 6 |
| Cifras de referencia | Las de la sección anterior | `holdout` de la demo: **70,0 %** frente al 42,5 % de los prompts del benchmark |

En el benchmark, `gpt-oss-120b` era el punto débil de A (47,1 % y `healthy` 0/11). En la Fase 6 se calibró la demo para ese modelo **sin tocar `bench-v1-final`**, con un protocolo propio fijado antes de medir ([ADR-008](docs/adr/ADR-008-demo-tras-el-benchmark.md)):

- **Sets:** calibración en `dev` (24 escenarios) y validación en un `holdout` ciego de 40 escenarios nuevos.
- **Línea base:** los prompts del benchmark, ejecutados por la misma ruta y en la misma sesión.
- **Regla de aceptación:** todo o nada, con seis criterios fijados antes de abrir el `holdout`.
- **Resultado:** **70,0 % frente a 42,5 %** (+27,5 pp, IC95 de [+12,5; +42,5]); `healthy` **9/10** frente a 0/10; **0 errores fácticos** en 126 cifras; 0 cumplimientos adversariales.
- **Dónde mejora:** sobre todo en reconocer semanas sanas. Cuando hay un problema que diagnosticar, acierta 6 de 16 (3 de 9 simples y 3 de 7 con causas mezcladas), frente a 3 de 16 de la línea base. Es su principal margen de mejora.
- **Cambio que lo explica:** tras el detector, el agente sigue investigando con las demás herramientas en lugar de abstenerse.
- **Ablación descartada:** la herramienta de serie semanal prevista tras el benchmark se probó en una ablación y **no se incorporó**, porque no mejoró el acierto ni redujo los errores de herramienta, y el agente no llegó a usarla.
- **Ruta de la calibración:** la calibración (0,68 $ en total) se ejecutó por **OpenRouter hacia Groq**, con el mismo modelo y el mismo servidor que la demo, porque el cupo gratuito de Groq son 100 peticiones al día (solo cambia el intermediario). Los 8 precalculados también salieron por esa ruta al agotarse el cupo del día.

## Decisiones clave

| Referencia | Decisión |
|---|---|
| [ADR-001](docs/adr/ADR-001-stack-y-coste.md) | Stack y coste |
| [ADR-002](docs/adr/ADR-002-arquitectura-agente.md) | Arquitectura del agente (enfoque A) y rivales B y C |
| [ADR-003](docs/adr/ADR-003-protocolo-evaluacion.md) | Protocolo de evaluación |
| [ADR-004](docs/adr/ADR-004-detector-y-calibracion.md) | Detector baseline, calibración de τ y reglas del pipeline C |
| [ADR-005](docs/adr/ADR-005-bucle-proveedores-y-demo.md) | Bucle del agente A, proveedores LLM, caché y demo pública |
| [ADR-006](docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md) | Modelos, presupuesto y reglas de decisión del benchmark |
| [ADR-007](docs/adr/ADR-007-decision-tras-el-benchmark.md) | Decisión de arquitectura tras el benchmark A/B/C |
| [ADR-008](docs/adr/ADR-008-demo-tras-el-benchmark.md) | Ajustes de la demo tras el benchmark: serie semanal, semanas sanas y periodos literales |

## Coste y despliegue

| Concepto | Coste |
|---|---|
| Ejecución local offline (tests y smoke) | 0 € |
| API: Space Docker en Hugging Face (`cpu-basic`) | 0 €/mes |
| Web: Vercel (Hobby) | 0 €/mes |
| LLM de la demo: Groq (capa gratuita) | 0 €/mes |
| Respaldo de la demo: `gpt-oss-120b` por OpenRouter prepago (tope duro), solo cuando Groq se satura | ≤ 0,07 $/día |
| Evaluación: benchmark (20,62 $) + calibración de la demo (0,68 $), gasto único | 21,30 $ |

El despliegue tiene un **coste recurrente de unos 2 $ al mes como mucho**: la API corre en un Space Docker de Hugging Face, la web en Vercel y el modo en vivo usa Groq gratuito, con respaldo de pago por uso en OpenRouter prepago cuando Groq se satura, y límites de 15 preguntas al día y 3 por IP (sin almacenar la IP en claro ni las preguntas). Guía de despliegue en [`deploy/DESPLIEGUE.md`](deploy/DESPLIEGUE.md).

## Ejecución local

Requisitos: Python 3.12 con [`uv`](https://docs.astral.sh/uv/) y Node 26 para la web.

```bash
make install                          # dependencias (uv sync --all-groups)
cd web && npm install && npm run dev  # web en local contra la API desplegada o local (VITE_API_URL)
```

Verificación y pruebas offline (unos 1.270 tests de `pytest`, `ruff` y tests de propiedades del verificador):

```bash
make check       # ruff, formato y pytest; 100 % offline, sin llamadas a ningún LLM
make smoke       # bucles A y B, pipeline C y verificador sobre DuckDB en memoria, offline
make check-ui    # tipos, lint y tests de la web
```

La CI de GitHub Actions ejecuta estos mismos controles offline (más el build de la web) en cada push y PR a `main`.

**Comandos que llaman a un LLM** (necesitan claves en `.env`; el benchmark es de pago):

| Comando | Para qué |
|---|---|
| `make precompute` | Regenera los 8 precalculados de la demo con Groq gratuito (`GROQ_API_KEY`) |
| `make demo-calibrate SET=dev` | Calibración de la demo ([ADR-008](docs/adr/ADR-008-demo-tras-el-benchmark.md)) |
| `make eval` / `make bench` | Benchmark de pago ([ADR-006](docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md)) |

El anexo del benchmark se regenera sin red a partir de las ejecuciones guardadas (comando en la sección «Reproducibilidad y coste» de [`eval/reports/BENCHMARK.md`](eval/reports/BENCHMARK.md)).

## Limitaciones

- **Datos sintéticos:** las etiquetas no capturan toda la ambigüedad de una cuenta real.
- **Puntuación:** se evalúan los campos estructurados y los hechos, no la calidad del texto libre.
- **Potencia estadística:** el `holdout` de la demo (n = 40) y el subconjunto de frontera (n = 30) tienen intervalos amplios; 1 o 2 escenarios mueven varios puntos.
- **Error fáctico:** la métrica preregistrada no separa el redondeo del error semántico; el desglose se documenta a mano en [`eval/reports/BENCHMARK.md`](eval/reports/BENCHMARK.md).
- **Demo en vivo:** usa el cupo gratuito de Groq y, si se satura, el mismo `gpt-oss-120b` por la bolsa prepago de OpenRouter (tope duro). Si ambos fallan, la API responde 429 y la web ofrece el modo precalculado.
- **Siguientes pasos:** recuperar las caídas sutiles de CVR y CTR sin perder `healthy` con semillas nuevas; adversariales con más exposición a la inyección; una métrica de error fáctico que separe el redondeo; y un modelo intermedio para A si algún día hay una versión de pago.

### Privacidad y cumplimiento

- **RGPD (datos sintéticos e IP en modo en vivo):** los mundos analizados se generan por semilla sin datos personales. El único dato personal tratado es la dirección IP en modo en vivo, solo para aplicar el límite de 3 preguntas por IP y día bajo interés legítimo. No se guarda en claro: `data/live_counter.json` almacena un seudónimo HMAC-SHA256 de la fecha y la IP con una sal aleatoria efímera en memoria que cambia en cada arranque; el contador se vacía al cambiar de día y nunca se asocia a las preguntas (que la API no guarda).
- **Qué cambiaría con datos reales:** el análisis agregado por campaña se apoyaría en el interés legítimo (art. 6.1.f) con evaluación de ponderación (o revisión de base jurídica si entraran pedidos de clientes), minimización por agregados excluyendo identificadores antes de DuckDB, contrato de encargo (art. 28) con política de no retención ni entrenamiento con el proveedor LLM, garantías para transferencias fuera del EEE (Marco de Privacidad UE-EE. UU., cláusulas contractuales tipo con evaluación de impacto o modelo alojado en la UE), registro de actividades, plazos de conservación de trazas/caché y una EIPD si aplicara.
- **Reglamento de IA (UE 2024/1689):** lectura técnica, no dictamen jurídico. Un analista de campañas de marketing **no figura en el Anexo III** ni constituye una práctica prohibida, por lo que encaja como sistema de **riesgo limitado o mínimo**. Cumple transparencia (art. 50) con el aviso visible *«Interactúas con un sistema de IA: las cifras proceden de herramientas verificadas y toda acción sugerida requiere aprobación humana»*, supervisión humana por diseño (`requires_human=True` como `Literal[True]` y sin permisos para actuar sobre las campañas) y trazabilidad por evidencia; las obligaciones de GPAI recaen en sus proveedores.

## Estructura

```text
.github/workflows/    CI offline (ruff, pytest, smoke y controles de la web)
src/campaignpilot/
  generator/          Generador sintético de mundos por semilla: 16 campañas, 4 canales y 26 semanas, con catálogo de anomalías
  detector.py         Detector de anomalías, independiente del generador (comprobado por test)
  agent/              Bucle propio de A, 7 herramientas tipadas, libro de evidencias, renderizador, verificador y prompts
  llm/                Proveedores sobre el SDK openai, con caché local, ritmo, cupos y sin reintentos ocultos
  sql_agent/          Competidor B (agente text-to-SQL)
  system_c/           Competidor C (pipeline determinista)
  evaluation/         Evaluador determinista, oráculo, informes y calibración de la demo (sin LLM como juez)
  api/                FastAPI: lista cerrada de escenarios, modo precalculado y modo en vivo con límites
web/                  Interfaz en React, Vite, TypeScript, Tailwind y shadcn/ui
eval/                 Escenarios, configuración congelada (freeze_v1), precalculados e informes (BENCHMARK.md, DEMO_CALIBRATION.md)
docs/                 Decisiones de arquitectura (docs/adr/), fases y recursos visuales (docs/assets/)
deploy/               Dockerfile, README del Space y guía de despliegue (deploy/DESPLIEGUE.md)
```

## Licencia

Código de portfolio con datos 100 % sintéticos, publicado para revisión técnica y demostración.
