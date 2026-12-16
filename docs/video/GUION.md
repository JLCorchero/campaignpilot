# Guion del vídeo de CampaignPilot (2 minutos)

- **Duración objetivo:** 120 s, dentro del margen de 110 a 130 s.
- **Formato:** grabación de pantalla de la web desplegada, con voz en off. Sin música o con música muy baja.
- **Preparación:**
  - abre la web en modo precalculado con el escenario de Meta (`sc_003`, pérdida de tracking) ya seleccionado;
  - ten lista una segunda pestaña con la vista «Benchmark»;
  - ventana de 1440 × 900 y zoom del navegador al 110 %.
- **Regla:** cada cifra que se dice en voz alta tiene que verse en pantalla en ese momento.

| # | Tiempo | Plano (qué se ve) | Voz en off | Texto en pantalla |
|---|---|---|---|---|
| 1 | 0:00-0:15 | Portada de la app: la pregunta escrita y el aviso de IA visible | «Una responsable de marketing pregunta por qué ha subido el CPA en Meta. CampaignPilot es un agente que analiza sus campañas y responde con un diagnóstico, la causa raíz y acciones.» | **CampaignPilot** · agente analista de campañas |
| 2 | 0:15-0:45 | **Demo en vivo:** se lanza la pregunta, aparece el recorrido del agente (herramientas llamadas) y luego la respuesta | «El agente no escribe SQL ni inventa números: llama a herramientas tipadas sobre DuckDB, como comparar periodos o descomponer el CPA, y cada resultado queda en un libro de evidencias.» | Herramientas tipadas → libro de evidencias |
| 3 | 0:45-1:05 | **Una cifra con su evidencia:** cursor sobre una cifra resaltada; se abre el panel con la métrica, la entidad, el periodo y la herramienta de origen | «El modelo solo escribe marcadores. Un verificador determinista comprueba cada cifra contra el libro antes de mostrarla. Si no cuadra, no se muestra: ninguna cifra sin herramienta.» | Ninguna cifra sin herramienta |
| 4 | 1:05-1:20 | **Acción con aprobación humana:** la tarjeta de acción con «Requiere aprobación humana» | «El agente solo recomienda. Toda acción la aprueba una persona: no toca las campañas.» | Solo recomienda · aprobación humana |
| 5 | 1:20-1:50 | **Vista «Benchmark»:** tabla de tarea resuelta y error fáctico; un recorrido por R1 y la fila de Opus | «Lo comparé con un agente text-to-SQL y con un pipeline determinista, en 70 escenarios con la causa etiquetada y reglas fijadas antes de mirar los resultados. Frente al pipeline, el agente resuelve 30 puntos más. Frente a text-to-SQL empata en acierto, pero text-to-SQL comete errores semánticos en las cifras, incluso con Opus, y el agente ninguno.» | A 77 % · C 47 % · error fáctico de A: 0 % |
| 6 | 1:50-2:00 | **Cierre:** la portada con el stack | «Python, DuckDB, un bucle de agente propio y una demo a coste cero. Todo el código, los ADR y el benchmark están documentados.» | Python · DuckDB · bucle propio · 0 € |

## Comprobaciones antes de grabar
- [ ] Las cifras del plano 5 coinciden con la vista «Benchmark» desplegada:
  - A 77,1 %, B 75,7 % y C 47,1 % con Haiku;
  - R1 +30,0 pp;
  - error fáctico de A 0 %;
  - error fáctico semántico de B con Opus 6,1 %.
- [ ] La respuesta del plano 2 está verificada y es la de la demo desplegada (precalculada o en vivo).
- [ ] El aviso de IA (art. 50) se ve en el plano 1.
- [ ] La grabación no muestra datos personales, pestañas ajenas, claves, terminal ni nombres internos de agentes.
- [ ] Duración final entre 110 y 130 s.
