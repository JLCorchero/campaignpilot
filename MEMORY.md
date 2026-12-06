# MEMORY.md — Estado vivo de CampaignPilot

> **Regla de higiene:** solo edita el Orquestador (Opus 5.5), al cerrar una fase, tras una auditoría o al final del día. Se **sobrescribe** con el estado actual; nunca es un log. Menos de 150 líneas.

---

## 1. Foto actual
- **Última actualización:** 2026-12-05
- **Fase activa:** Fase 1 (datos sintéticos) en la rama `fase-1-datos`.
  - T1.1 (mundo base) y T1.2 (anomalías) cerradas; 55 tests en verde.
  - T1.3 (DuckDB) y T1.4 (verdad etiquetada y escenarios) pendientes.
- **Plan:** `docs/superpowers/plans/2026-12-05-fase-1-datos-sinteticos.md` (dos rondas de Neon; aprobado por el usuario).
- **Remoto:** `github.com/JLCorchero/CPilot` (privado), con `main` y `fase-0-esqueleto` subidas.
- **Bloqueantes (P0):** ninguno.
- **Siguiente acción:** lanzar la Etapa 1 de T1.3 con un Haiku nuevo (skill python-testing-patterns). Después T1.4 con Luna (verificar antes su id en OpenCode) o Haiku.

## 2. Reglas acordadas con el usuario
- Todo en español salvo los identificadores.
- Informes al usuario mínimos: solo lo que influye en una decisión.
- Consultar antes de cualquier decisión crítica (§5 de AGENTS.md).
- Neon pre-revisa todos los planes y ADR antes de llevarlos al usuario. Se lanza como agente de Antigravity en Orca (`orca agent launch --agent antigravity --model gemini-4-neon-medium`), igual que en FinRAG, y escribe su informe en `docs/phases/audits/`.
- El Orquestador hace los commits de los tickets sin preguntar; push, repo remoto y merge, sí.
- Workflow SDD + TDD v2.1, con la plantilla de Obsidian (`Workflow/Workflow SDD + TDD multi-agente (plantilla).md`).
- El diario técnico vive en Obsidian (`Diarios de Proyectos/CampaignPilot — Diario técnico.md`), sigue `Estructura Diarios.md` y se actualiza tras cada bloque. Sin mini-retos.

## 3. Invariantes activos
- **Coste:** 0 € en el producto. La excepción de pago es solo para la evaluación y está pendiente de aprobar (modelo, estimación y tope; ADR-001).
- **Agente A:** herramientas tipadas, libro de evidencias, marcadores `{ev_N}`, renderizador y verificador deterministas, sin aritmética en el LLM.
- **Benchmark:** A frente a B (text-to-SQL) y C (pipeline fijo). Se espera que C empate o gane en los casos canónicos.
- **Datos:** 4 canales y 26 semanas; datos horarios solo en las 4 últimas; segunda fuente `shop_orders_daily`.
- **Evaluación:** ~100 escenarios (≈ 30 de calibración y ≈ 70 de test, con ≥ 8 adversariales); métricas deterministas; un modelo por ejecución.

## 4. Decisiones del usuario (2026-12-05)
- Enfoque A como producto; B y C como rivales del benchmark.
- Excepción de coste solo para evaluar.
- Horizonte de 6 semanas, con el MVP desplegado en la semana 3.
- UI y despliegue como en FinRAG, más posibles skills de diseño.

## 5. Fases
| Fase | Estado |
|---|---|
| 0 | Cerrada y fusionada |
| 1 | En curso (T1.1-T1.2 hechas) |
| 2-6 | Pendientes |

## 6. Hallazgos abiertos
- GPT-6 Luna: `github-copilot/gpt-6-luna` en OpenCode (elegido por el usuario el 2026-12-06).

## 7. Comandos
- `make install` · `make check` · `make smoke` (disponibles desde T0.1)
