# SPEC — Reel CampaignPilot (48 s)

1920×1080, 30 fps, 1440 frames. Cortes cada 1,5-2,5 s, sin pausas muertas ni fundidos a negro.

- **Fondo (bg, 0-48 s):** obsidiana `#11100f`, luz radial bermellón `#ff5a1f` ≤ 10 % y luz hueso ≤ 5 % que se cruzan, filetes horizontales ≤ 3 % y viñeta. Sin rejilla de puntos.
- **Cámara 3D continua:** cada acto vive en un contenedor con perspectiva 1600 px que deriva en `rotationX/Y`; las salidas vuelan hacia cámara (`z`) y las entradas llegan desde el fondo.
- **Transiciones:** barridos de luz (fx) en 7 s y 29 s; *match cuts* del 60,24 € (a2 → nodo final de a3) y del anillo 77,1 % (a4 → cierre).
- **Prohibido:** Ken Burns lento sobre captura, fundido a negro, `blur` en bucle.

| Acto | Tiempo | Contenido |
|---|---|---|
| a1 | 0-7 s | Pregunta tecleada «¿Por qué subió el CPA en Meta?» → corte → «Ninguna cifra sale del LLM» (máscaras `expo.out`) + stack |
| a2 | 7-19 s | UI real con inclinación 3D (perspectiva 1600 px) → cursor clic en sc_007 → hover sobre 60,24 € → trazo a la evidencia ev_1 (contador) → mancuerna 22,70 € → 60,24 € → −166 conv., −1,10 pp |
| a3 | 19-29 s | Diagrama DuckDB → compare_periods → {ev_1} → Verificador (sello ✓) → 60,24 €, con pulsos; luego acción real y sello «Solo recomienda · Requiere decisión humana» |
| a4 | 29-41 s | Anillo 0 → 77,1 % (A · Haiku 5.5, n = 70); carrera A 77,1 / B 75,7 / C 47,1 con referencia C y +30,0 pp IC95 [+17,1; +42,9]; error fáctico A 0,0 %, B 6,6 %, B con Opus 8,5 %; coste A 0,0076 $ |
| a5 | 41-48 s | El anillo se cierra; las cifras y marcadores `{ev_N}` del vídeo flotan en 3D y convergen en un destello; el logo `{∿}` se dibuja, wordmark, stack y `campaingpilot.vercel.app` |

Cifras: `benchmark.json` (main haiku y frontera opus) y precalculado `sc_007`.
