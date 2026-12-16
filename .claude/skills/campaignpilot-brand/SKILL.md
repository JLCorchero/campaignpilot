---
name: campaignpilot-brand
description: Identidad visual de CampaignPilot (colores, tipografía, logo {∿} y tono). Úsala al diseñar vídeos, imágenes, diapositivas o piezas visuales de CampaignPilot que deban reconocerse como del proyecto. No aplica la marca de Anthropic.
---

# Marca CampaignPilot

Fuente de verdad: `web/src/index.css`, `web/public/favicon.svg` y la UI desplegada. Si discrepan, manda el código de la web.
`references/plantilla-anthropic-brand-guidelines.md` es solo una **plantilla de estructura** (licencia en `references/LICENSE-plantilla.txt`): nunca uses sus colores ni fuentes en piezas de CampaignPilot.

## Color

| Rol | Oscuro (principal en vídeo) | Claro |
|---|---|---|
| Fondo | `#11100F` (obsidiana) | `#FFFDF9` |
| Superficie | `#181614` / elevada `#211E1B` | `#FBF7F0` |
| Texto | `#F4EFE6` (hueso) | `#11100F` |
| Texto secundario | `#A69D91` | `#5D554B` |
| Acento | `#FF5A1F` (bermellón) | `#C93B0B` |

- Un solo acento. El bermellón marca lo importante (la cifra clave, la palabra que importa), nunca decoración repetida.
- Colores de estado reservados con icono y texto: verde `#22C55E` (verificado ✓), ámbar `#EAB308` (aviso !). En gráficos, el sistema B usa azul `#3A8FD0`.
- Sin degradados arcoíris, sin neón, sin rejillas de puntos de fondo.

## Tipografía

- **Display:** Instrument Serif 400, interletrado −0,02 a −0,03 em (titulares, wordmark).
- **Texto:** Geist (variable).
- **Datos, marcadores y rótulos:** monoespaciada (`ui-monospace`, Menlo), cifras tabulares; rótulos en versalitas con interletrado 0,1-0,14 em.
- Ficheros: `video/campaignpilot/assets/fonts/` (`instrument-serif.woff2`, `geist.woff2`).

## Logo

- Marca `{∿}`: llaves en hueso `#F4EFE6` y pulso en bermellón `#FF5A1F` (trazos en `web/public/favicon.svg`, viewBox 48).
- Wordmark: «Campaign» en hueso + «Pilot» en bermellón, en Instrument Serif.
- URL pública: tal como figure en el despliegue vigente; compruébala antes de usarla.

## Tono y contenido

- Español, sobrio y preciso. La idea central: **ninguna cifra sale del LLM**; todas vienen de herramientas y las comprueba un verificador.
- Solo cifras reales del proyecto (`benchmark.json`, `BENCHMARK.md`, precalculados). Nunca inventar ni redondear distinto de la fuente.
- El agente **solo recomienda**: toda acción requiere decisión humana.
