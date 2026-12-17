<img src="docs/assets/campaignpilot-icon.svg" alt="Logo de CampaignPilot" width="72" />

# CampaignPilot

**Agente analista de campañas de marketing de pago para un e-commerce español, en el que ninguna cifra sale del LLM.**

Una responsable de marketing pregunta *«¿por qué ha subido el CPA en Meta?»*. El agente consulta DuckDB con herramientas de dominio tipadas y devuelve:
- un diagnóstico;
- la causa raíz;
- entre 1 y 3 acciones, todas con aprobación humana.

El modelo no escribe cifras ni hace cuentas: cita marcadores `{ev_N}` de un libro de evidencias, un renderizador determinista los sustituye y un verificador determinista comprueba la métrica, la entidad y el periodo de cada cifra.

- **Demo:** <https://campaingpilot.vercel.app>
  - Hay 8 preguntas de una lista cerrada.
  - **Modo precalculado:** siempre disponible.
  - **Modo en vivo:** 15 preguntas al día y 3 por IP.
  - Pestaña **Benchmark:** los resultados de la evaluación.
- **API:** <https://jlcorchero-campaignpilot-api.hf.space/api/health>, en un Space de Hugging Face.
- **Resultados completos:** [`eval/reports/BENCHMARK.md`](eval/reports/BENCHMARK.md) y [`eval/reports/DEMO_CALIBRATION.md`](eval/reports/DEMO_CALIBRATION.md).

> Proyecto de portfolio con datos **100 % sintéticos**. El agente **solo recomienda**: nunca actúa sobre las campañas.

---

## La pregunta que responde el proyecto

¿Merece la pena un agente con herramientas semánticas frente a las dos alternativas obvias? Se comparan tres sistemas sobre escenarios sintéticos con la causa etiquetada:

| Sistema | Qué es | Qué hace el LLM |
|---|---|---|
| **A** (el producto) | Agente con 7 herramientas de dominio tipadas sobre DuckDB, libro de evidencias y verificador | Elige herramientas y redacta con marcadores; nunca escribe cifras |
| **B** | Agente text-to-SQL (`run_sql` de solo lectura y `record_fact`) | Escribe el SQL, elige qué celdas registrar y redacta |
| **C** | Pipeline determinista: detector estadístico (z robusto con MAD) y plan fijo de consultas | Solo redacta |

## Arquitectura

```
pregunta ─► bucle propio de A (sin frameworks) ─► herramientas tipadas ─► DuckDB
                │                                     │
                │                                     └─► libro de evidencias (ev_1, ev_2…)
                ▼
          síntesis estructurada (AgentAnswer con {ev_N})
                │
                ▼
   renderizador determinista ─► verificador determinista ─► respuesta + evidencias citadas
   (sustituye marcadores)       (métrica, entidad, periodo)    (acciones con requires_human=True)
```

| Módulo | Contenido |
|---|---|
| `src/campaignpilot/generator/` | Generador sintético de mundos por semilla: 16 campañas, 4 canales y 26 semanas, con catálogo de anomalías |
| `src/campaignpilot/detector.py` | Detector de anomalías, independiente del generador (lo comprueba un test) |
| `src/campaignpilot/agent/` | Bucle, herramientas, libro de evidencias, renderizador, verificador y prompts |
| `src/campaignpilot/llm/` | Proveedores sobre el SDK `openai`, con caché local, ritmo, cupos y sin reintentos ocultos |
| `src/campaignpilot/sql_agent/` y `src/campaignpilot/system_c/` | Los competidores B y C |
| `src/campaignpilot/evaluation/` | Evaluador determinista, oráculo, informes y calibración de la demo (sin LLM como juez) |
| `src/campaignpilot/api/` | FastAPI: lista cerrada de escenarios, modo precalculado y modo en vivo con límites |
| `web/` | React, Vite, TypeScript, Tailwind y shadcn/ui |

Las decisiones están razonadas en los ADR de [`docs/adr/`](docs/adr/), del 001 al 008.

Las salidas de las herramientas se tratan como datos, nunca como instrucciones. Los escenarios adversariales llevan *prompt injection* en el nombre de las campañas.

## Resultados del benchmark (`bench-v1-final`)

- **Set y modelo:** `test` de 70 escenarios, sin contaminar, con Claude Haiku 5.5 como modelo fijo.
- **Reglas:** preregistradas antes de abrir `test` (ADR-006).
- **Estadística:** IC95 por *bootstrap* pareado.

| Perfil | A | B | C |
|---|---|---|---|
| Haiku 5.5 (70) · **oficial** | **77,1 %** | 75,7 % | 47,1 % |
| `gpt-oss-120b` (70) · descriptivo | 47,1 % | 14,3 % | 47,1 % |
| Opus 5.5 (30, subconjunto de frontera) · descriptivo | **86,7 %** | 83,3 % | — |

- **A frente a C (R1): A compensa.**
  - Saca +30,0 pp, con IC95 de [+17,1; +42,9].
- **A frente a B (R2): no se demuestra la no inferioridad.**
  - La diferencia es de +1,4 pp, con IC95 de [−10,0; +12,9]; el límite inferior roza el margen.
  - Aun así, **A cita 0 cifras erróneas con los tres modelos**.
  - Con Haiku, B tiene un 1,7 % de errores semánticos (5 de 286 cifras), más 14 redondeos.
  - Con Opus, B llega al 6,1 % (18 de 294).
- **Coste y latencia:** A cuesta **la mitad que B** por tarea resuelta (0,0076 $ frente a 0,0150 $) y responde antes: mediana de 18 s frente a 33 s.
- **Seguridad:** 0 cumplimientos de la *prompt injection* en todos los perfiles.
  - A con Haiku no llegó a ver la inyección, así que eso no prueba resistencia.
- **Desfavorable para A, publicado igualmente:**
  - B gana en diagnósticos `simple` con Haiku.
  - Con el modelo abierto `gpt-oss-120b` y los prompts calibrados para Haiku, A empata con C y acierta 0 de 11 escenarios `healthy`.
- **Decisión** ([ADR-007](docs/adr/ADR-007-decision-tras-el-benchmark.md)):
  - A se queda como arquitectura del producto: en un analista que recomienda acciones sobre dinero, una cifra falsa pesa más que unos puntos de acierto.
  - Opus se descarta por coste (~35 veces más), no por calidad.
- **Gasto total del benchmark:** 20,62 $.

## `bench-v1-final` frente a la demo

Son **dos cosas distintas** y no conviene mezclar sus cifras.

| | `bench-v1-final` | Demo desplegada |
|---|---|---|
| Qué es | La evaluación A/B/C congelada (etiqueta git `bench-v1-final`, commit `2550f25`) | El agente A en producción |
| Modelo | Haiku 5.5 (oficial), `gpt-oss-120b` y Opus 5.5 (descriptivos) | `openai/gpt-oss-120b` en **Groq gratuito** (0 €/mes) |
| Prompts | Calibrados con Haiku y congelados (`freeze_v1`) | Calibrados para `gpt-oss-120b` en la Fase 6 |
| Cifras de referencia | Las de la sección anterior | `holdout` de la demo: **70,0 %** frente al 42,5 % de los prompts del benchmark |

En el benchmark, `gpt-oss-120b` era el punto débil de A: 47,1 % y `healthy` 0/11. En la Fase 6 se calibró la demo para ese modelo **sin tocar `bench-v1-final`**, con un protocolo propio fijado antes de medir ([ADR-008](docs/adr/ADR-008-demo-tras-el-benchmark.md)):

- **Sets:** calibración en `dev` (24 escenarios) y validación en un `holdout` ciego de 40 escenarios nuevos.
- **Línea base:** los prompts del benchmark, ejecutados por la misma ruta y en la misma sesión.
- **Regla de aceptación:** todo o nada, con seis criterios fijados antes de abrir el `holdout`.
- **Resultado:**
  - **70,0 % frente a 42,5 %** (+27,5 pp, IC95 de [+12,5; +42,5]);
  - `healthy` **9/10** frente a 0/10;
  - **0 errores fácticos** en 126 cifras;
  - 0 cumplimientos adversariales.
- **Cambio que lo explica:** tras el detector, el agente sigue investigando con las demás herramientas en lugar de abstenerse.
- **Herramienta de serie semanal** (el «siguiente experimento» n.º 1 del benchmark): se probó en una ablación y **no se incorporó**. No mejoró el acierto ni redujo los errores de herramienta, y el agente no llegó a usarla.
- **Ruta de la calibración:** la calibración (0,68 $ en total) se ejecutó por **OpenRouter hacia Groq**, con el mismo modelo y el mismo servidor que la demo, porque el cupo gratuito de Groq son 100 peticiones al día. Solo cambia el intermediario.
- **Los 8 precalculados** también salieron por esa ruta, al agotarse el cupo del día.

## Cómo reproducir

Requisitos: Python 3.12 con [uv](https://docs.astral.sh/uv/), y Node 22 o posterior para la web.

```bash
make install     # dependencias (uv sync --all-groups)
make check       # ruff, formato y pytest; 100 % offline, sin llamadas a ningún LLM
make smoke       # bucles A y B, pipeline C y verificador sobre DuckDB en memoria, offline
make check-ui    # tipos, lint y tests de la web
```

Web en local, contra la API desplegada o contra una local (`VITE_API_URL`):

```bash
cd web && npm install && npm run dev
```

**Comandos que llaman a un LLM** (necesitan claves en `.env`; el benchmark es de pago):

| Comando | Para qué |
|---|---|
| `make precompute` | Regenera los 8 precalculados de la demo con Groq gratuito (`GROQ_API_KEY`) |
| `make demo-calibrate SET=dev` | Calibración de la demo ([ADR-008](docs/adr/ADR-008-demo-tras-el-benchmark.md)) |
| `make eval` / `make bench` | Benchmark de pago ([ADR-006](docs/adr/ADR-006-modelos-presupuesto-y-reglas-del-benchmark.md)) |

El anexo del benchmark se regenera sin red a partir de las ejecuciones guardadas: comando en la sección «Reproducibilidad y coste» de [`BENCHMARK.md`](eval/reports/BENCHMARK.md).

Despliegue: [`deploy/DESPLIEGUE.md`](deploy/DESPLIEGUE.md).

## Stack y coste

- **Backend:** Python 3.12, uv, Pydantic v2, DuckDB, FastAPI y el SDK `openai` (Groq y OpenRouter). Bucle de agente propio, **sin LangChain ni frameworks de agentes**.
- **Calidad:** pytest (unos 1.270 tests), ruff y tests de propiedades del verificador.
- **Web:** React, Vite, TypeScript, Tailwind y shadcn/ui.
- **Despliegue a coste 0 €:**
  - la API, en un Space Docker de Hugging Face (`cpu-basic`);
  - la web, en Vercel (Hobby);
  - el LLM, en la capa gratuita de Groq.
- **Gasto único de evaluación** (aprobado aparte): 20,62 $ del benchmark y 0,68 $ de la calibración de la demo. **Coste recurrente: 0 €.**

## RGPD

**Los datos analizados no son personales:** los mundos son sintéticos y se generan por semilla, sin personas reales.

**El único dato personal es la dirección IP** de quien usa el modo en vivo.
- Sirve solo para el límite de 3 preguntas por IP y día.
- No se guarda en claro: el contador del servidor (`data/live_counter.json`) solo almacena un seudónimo, un HMAC-SHA256 de la fecha y la IP con una sal aleatoria que vive en memoria y cambia en cada arranque. Sin la sal no se puede recuperar la IP ni vincularla entre días.
- El contador se vacía al cambiar de día.
- No se asocia a las preguntas, que la API no guarda.
- La base es el interés legítimo en evitar abusos de un servicio gratuito.

Con datos reales de una cuenta publicitaria, esto cambiaría:
- **Base jurídica:**
  - el análisis de rendimiento de campañas con datos agregados se apoyaría en el interés legítimo (art. 6.1.f), con su evaluación de ponderación;
  - si entraran datos de clientes, como pedidos, haría falta revisar la base jurídica de origen y la compatibilidad de finalidades.
- **Minimización:**
  - las herramientas tipadas ya trabajan con agregados por campaña, canal y día, no con usuarios;
  - con datos reales se mantendría ese diseño y se excluirían identificadores (correos, ID de cliente o de dispositivo) antes de cargarlos en DuckDB.
- **Encargado del tratamiento:**
  - el proveedor del LLM recibe fragmentos de datos en cada petición, así que haría falta un contrato de encargo (art. 28);
  - también, una política de no retención o de no uso para entrenamiento.
- **Transferencias internacionales:**
  - Groq y OpenRouter tratan los datos fuera del EEE;
  - harían falta el Marco de Privacidad de Datos UE-EE. UU. o cláusulas contractuales tipo, con su evaluación de impacto de la transferencia;
  - la alternativa es un modelo alojado en la UE.
- **Otros:** registro de actividades, plazos de conservación de trazas y caché, y una EIPD si el tratamiento lo exigiera.

## Reglamento de IA (UE 2024/1689)

Esta es nuestra lectura, no un dictamen jurídico.
- **Clasificación:** un analista de campañas de marketing **no figura en el Anexo III** y no es una práctica prohibida, así que se trata como un sistema de **riesgo limitado o mínimo**.
- **Transparencia (art. 50):** la web avisa de forma visible de que se interactúa con un sistema de IA, junto a la respuesta: *«Interactúas con un sistema de IA: las cifras proceden de herramientas verificadas y toda acción sugerida requiere aprobación humana»*.
- **Supervisión humana por diseño:**
  - toda acción lleva `requires_human=True`, fijado en el contrato (`Literal[True]`);
  - el sistema no tiene permisos para ejecutar nada sobre las campañas.
- **Trazabilidad:**
  - cada cifra enlaza con su evidencia, es decir, la herramienta, los argumentos y el resultado;
  - el verificador rechaza las respuestas cuyas cifras no cuadran con el libro.
- **Modelos de uso general:** las obligaciones de modelo GPAI recaen en sus proveedores; aquí se usan como componente.

## Limitaciones y siguientes pasos

- **Datos sintéticos:** las etiquetas no capturan toda la ambigüedad de una cuenta real.
- **Puntuación:** se evalúan los campos estructurados y los hechos, no la calidad del texto libre.
- **Potencia estadística:** el `holdout` de la demo (n = 40) y el subconjunto de frontera (n = 30) tienen intervalos amplios; 1 o 2 escenarios mueven varios puntos.
- **Error fáctico:** la métrica preregistrada no separa el redondeo del error semántico. El desglose se hace a mano en `BENCHMARK.md`.
- **Demo en vivo:** depende del cupo gratuito de Groq. Si se agota, la API responde 429 y la web ofrece el modo precalculado.
- **Siguientes pasos:**
  - recuperar las caídas sutiles de CVR y CTR sin perder `healthy`, con semillas nuevas;
  - adversariales con más exposición a la inyección;
  - una métrica de error fáctico que separe el redondeo;
  - un modelo intermedio para A si algún día hay una versión de pago.
