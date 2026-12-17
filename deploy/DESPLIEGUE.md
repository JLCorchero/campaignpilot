# Despliegue de la demo (Fase 4, coste 0 €)

Backend en un Space Docker de Hugging Face (`cpu-basic`, gratis) y frontend en Vercel (Hobby).
Respaldo opcional: `openai/gpt-oss-120b` por la bolsa prepago de OpenRouter (Enmienda 4 de ADR-005).

## 1. Backend (Hugging Face Spaces)
1. Crear el Space: SDK **Docker**, plantilla en blanco, hardware **CPU basic** (gratis), público.
2. *Settings → Variables and secrets* del Space:
   - Secret `GROQ_API_KEY` (activa el modo en vivo; sin ella solo hay modo precalculado).
   - Secret `OPENROUTER_API_KEY` (opcional, de la bolsa prepago con límite de crédito propio: activa el respaldo inmediato ante 429 de Groq; sin ella, Groq espera a que se libere el minuto).
   - Variable `ALLOWED_ORIGIN` = URL de producción de Vercel (un único origen, sin `/` final).
   - Variable `TRUSTED_PROXIES` = redes del proxy de HF (ver paso 4).
3. Subir el paquete: `make space` y después
   `hf upload <usuario>/<space> build/space . --repo-type space`.
4. En los *logs* del Space, cada petición muestra la IP con la que llega el proxy
   (`INFO: <ip>:<puerto> - "POST /api/ask"`). `TRUSTED_PROXIES` debe cubrir esa red; si no,
   todas las visitas comparten el cupo por IP.

## 2. Frontend (Vercel)
1. *Add New → Project* e importar el repositorio de GitHub.
2. *Root Directory* `web`, *Framework* Vite (detectado), comando `npm run build`, salida `dist`.
3. Variable `VITE_API_URL` = `https://<usuario>-<space>.hf.space` (se incrusta en el build).
4. Mientras la Fase 4 no esté fusionada, *Settings → Git → Production Branch* apunta a la rama
   de la fase; al fusionar, vuelve a `main`.

### Alternativa por CLI (la usada en la Fase 4)
Desde la raíz del repo, con `npx vercel login` hecho por el usuario: `npx vercel link --project <proyecto>`
y `npx vercel deploy --prod`. El `.vercelignore` de la raíz solo deja subir `web/` (nunca `.env`).

## 3. Comprobación
- `GET https://<usuario>-<space>.hf.space/api/health` → `{"status":"ok"}` (el primer arranque
  tarda 30-60 s).
- En la web: una pregunta precalculada y una en vivo.

## Estado actual (2026-12-12)
- API: `https://jlcorchero-campaignpilot-api.hf.space` (`TRUSTED_PROXIES=10.0.0.0/8`, el proxy de HF llega desde 10.20.x.x).
- Web: `https://campaingpilot.vercel.app` (`ALLOWED_ORIGIN` del Space).
- 2026-12-15 (T6.7): API actualizada (commit del Space `3979941`): candidato calibrado, 8 precalculados nuevos, 15 preguntas en vivo al día y 429 cuando Groq agota su cupo (comprobado en producción). La web sigue con la versión de `main` hasta el merge de la Fase 6.
