# ADR-001 — Stack y coste

- **Estado:** aceptado (2026-12-05, visto bueno del usuario)
- **Decisores:** usuario y el orquestador (pre-revisión de un auditor independiente)

## Contexto
CampaignPilot es un proyecto de portfolio: tiene que costar 0 € de forma sostenida y poder enseñarse públicamente. La evaluación, en cambio, exige unos 5 millones de tokens por ejecución completa del benchmark (~100 escenarios × sistemas A, B y C). Con la capa gratuita de Groq visto en FinRAG (200.000 tokens al día por modelo), una sola ejecución tardaría semanas.

## Decisión
1. **Backend:** Python 3.12, uv, Pydantic v2, pydantic-settings, DuckDB (embebido), FastAPI, pytest y ruff.
2. **LLM del producto y de la demo, a 0 €:**
   - Groq es el principal; Google AI Studio (Gemini Flash) y OpenRouter `:free` son los *fallback*. *(Modificado por ADR-005: el respaldo de la demo es solo OpenRouter.)*
   - Siempre con `temperature=0`, salida estructurada, los SDK oficiales y sin reintentos ocultos.
   - Hay caché local de respuestas.
   - El modelo concreto de cada proveedor se elige y se consulta con el usuario en la Fase 4.
3. **Excepción de coste solo para la evaluación:**
   - El benchmark usa **un modelo de pago, barato y fijo**.
   - Antes del primer gasto, Opus presenta tres cosas en un ADR: el modelo, una estimación con los precios vigentes y un **tope de gasto** configurado en la consola del proveedor.
   - El usuario lo aprueba. Hasta entonces no se hace ningún gasto.
   - El producto y la demo nunca usan esa clave. **Salvaguarda técnica:**
     - la clave vive en una variable propia (`EVAL_LLM_API_KEY`) que solo lee el módulo de evaluación y que no forma parte de `Settings`;
     - la imagen Docker no copia `.env`;
     - en la Fase 4 hay un test que falla si `Settings` o la configuración de despliegue mencionan esa variable.
4. **Sin frameworks de agentes** (LangChain, LangGraph u otros): el bucle es propio y se puede explicar línea a línea.
5. **UI:** React (Vite) + TypeScript + Tailwind + shadcn/ui, sin Streamlit. Las skills de diseño se valorarán en las Fases 4 y 6.
6. **Despliegue a 0 €:** el backend en Hugging Face Spaces (Docker), con los datos generados por semilla en el build; el frontend en Vercel o Cloudflare Pages.
   - Azure, preferido por la skill de portfolio, queda descartado porque exige tarjeta.
   - Reabrir esta decisión exige consultar al usuario.
7. **Demo pública:**
   - Un modo precalculado, que reproduce respuestas y trazas cacheadas.
   - Un modo en vivo, con límite de peticiones por IP y una clave separada de la de evaluación.

## Consecuencias
- **+** Coste recurrente nulo y una historia de entrevista coherente con FinRAG.
- **+** El benchmark se puede completar en horas y no en semanas, y su resultado es reproducible.
- **−** El modelo del benchmark (de pago) no es el mismo que el de la demo (gratuito). Se documenta en el README, junto con una ejecución reducida del modelo gratuito para comparar.
- **−** Las cuotas de la capa gratuita limitan el modo en vivo; el modo precalculado garantiza que la demo siempre responde.

## Alternativas descartadas
- **0 € también en la evaluación, con ejecuciones de días:** poco poder estadístico (habría que bajar a ~60 escenarios) y un ciclo de iteración inviable.
- **Modelo local con Ollama:** el Mac es Intel, así que sería muy lento, y los modelos pequeños fallan más en *tool calling*, lo que contaminaría la comparación A/B/C.

## Enmienda 1 (2026-12-12, aprobada por el usuario): fuente display de la web
- **Decisión:** se añade `@fontsource/instrument-serif` como dependencia de producción de `web/`, solo para la marca y los titulares (identidad propia frente a FinRAG y DemandCast, que usan Geist). La lectura sigue en Geist y los ids y trazas en `ui-monospace`.
- **Coste y privacidad:** 0 €, licencia OFL. Va autoalojada en el bundle de Vercel, así que no hace peticiones a terceros (Google Fonts enviaría la IP del visitante a Google) y la build funciona sin red una vez instalada.
- **Alternativa descartada:** IBM Plex Mono como tercera fuente; `ui-monospace` basta para ids y trazas.
