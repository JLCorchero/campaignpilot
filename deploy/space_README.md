---
title: CampaignPilot API
emoji: 📊
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
short_description: API de la demo de CampaignPilot (agente analista de campañas)
---

# CampaignPilot · API de la demo

Backend de la demo de CampaignPilot: un agente analista de campañas de marketing de pago que
consulta datos **sintéticos** con herramientas tipadas. Cada cifra sale de una herramienta y la
comprueba un verificador determinista; el agente solo recomienda (toda acción requiere
aprobación humana).

- `GET /api/health`, `GET /api/scenarios`, `POST /api/ask` (modo precalculado o en vivo con
  límite diario).
- Código fuente, decisiones (ADR) y evaluación en el repositorio del proyecto en GitHub.
- Sin datos personales: todos los datos se generan por semilla.
