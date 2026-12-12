# CampaignPilot · interfaz web

Interfaz de demostración en español para consultar el agente analista de campañas. Las respuestas muestran las evidencias citadas, las recomendaciones sujetas a aprobación humana y la traza de herramientas.

## Desarrollo local

```bash
npm install
npm run dev
```

La interfaz consulta por defecto `http://localhost:7860`. Para apuntar a otra API, crea `web/.env.local` con:

```dotenv
VITE_API_URL=http://localhost:7860
```

Comprueba los artefactos con:

```bash
npm run typecheck
npm run lint
npm run build
```

El backend actual expone `create_app(config, provider_factory)` en `src/campaignpilot/api/app.py`, pero todavía no declara un objeto ASGI de módulo ni una fábrica sin argumentos; por eso no hay aún un `uv run uvicorn modulo:app` listo para arrancar desde esta UI. La API debe estar escuchando en el puerto 7860 para probar la conexión completa. La UI no arranca ni modifica el backend.

## Organización

- `src/lib/types.ts`: tipos espejo del contrato HTTP.
- `src/lib/api.ts`: cliente HTTP, errores y comprobación con reintentos de `/api/health`.
- `src/lib/format.ts`: etiquetas de estado y búsqueda de evidencias.
- `src/components/ui/`: componentes shadcn/ui usados por la página.
- `src/App.tsx` y `src/App.css`: pantalla responsive de la demo.

## Stack instalado

Vite 8.4.2, React 19.3.1, TypeScript 7.0.2, Tailwind CSS 4.3.5, shadcn 4.24.1, Radix UI 1.8.4 y oxlint 1.97.0. Geist se sirve desde el paquete local `@fontsource-variable/geist`; no se descarga una fuente desde un tercero al abrir la página.
