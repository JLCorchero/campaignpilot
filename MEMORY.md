# MEMORY.md — Estado vivo de CampaignPilot

> **Regla de higiene:** solo edita el Orquestador (Opus 5.5), al cerrar una fase, tras una auditoría o al final del día. Se **sobrescribe** con el estado actual; nunca es un log. Menos de 150 líneas.

---

## 1. Foto actual
- **Última actualización:** 2026-12-05
- **Fase activa:** Fase 0 **cerrada en rama** (`fase-0-esqueleto`), pendiente del merge a `main` con el visto bueno del usuario.
  - D0, T0.1, T0.2 y T0.3 (correcciones de la auditoría) hechas; 28 tests en verde.
  - Auditoría de Neon: APROBADO CON CONDICIONES (0 P0), todo resuelto o aplazado con motivo (`docs/phases/FASE_0_ENTREGABLE.md`).
- **Plan:** `docs/superpowers/plans/2026-12-05-fase-0-esqueleto.md` (pre-revisado por Neon y aprobado por el usuario).
- **Remoto:** ninguno todavía. Crear el repo privado en GitHub requiere la confirmación del usuario (al cerrar la Fase 0).
- **Bloqueantes (P0):** ninguno.
- **Siguiente acción:** merge a `main` y crear el repo privado en GitHub (ambos con confirmación del usuario); después, plan de la Fase 1 con pre-revisión de Neon.

## 2. Reglas acordadas con el usuario
- Todo en español salvo los identificadores.
- Informes al usuario mínimos: solo lo que influye en una decisión.
- Consultar antes de cualquier decisión crítica (§5 de AGENTS.md).
- Neon pre-revisa todos los planes y ADR antes de llevarlos al usuario. Se lanza en un terminal de Orca visible («NEON · Auditor») y su informe se guarda en `docs/phases/audits/`.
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
| 0 | Cerrada (pendiente de merge) |
| 1-6 | Pendientes |

## 6. Hallazgos abiertos
- GPT-6 Luna: verificar el id exacto del modelo en OpenCode antes de su primer ticket.

## 7. Comandos
- `make install` · `make check` · `make smoke` (disponibles desde T0.1)
