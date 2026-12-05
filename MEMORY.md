# MEMORY.md — Estado vivo de CampaignPilot

> **Regla de higiene:** solo edita el Orquestador (Opus 5.5), al cerrar una fase, tras una auditoría o al final del día. Se **sobrescribe** con el estado actual; nunca es un log. Menos de 150 líneas.

---

## 1. Foto actual
- **Última actualización:** 2026-12-05
- **Fase activa:** Fase 0 (gobierno, esqueleto y contratos) en la rama `fase-0-esqueleto`.
  - D0 (gobierno): cerrada (ADR aprobados por el usuario).
  - T0.1 (esqueleto y `make check`): en curso, Etapa 1 (rojo) con Haiku 5.5.
  - T0.2 (contratos): pendiente.
- **Plan:** `docs/superpowers/plans/2026-12-05-fase-0-esqueleto.md` (pre-revisado por Neon y aprobado por el usuario).
- **Remoto:** ninguno todavía. Crear el repo privado en GitHub requiere la confirmación del usuario (al cerrar la Fase 0).
- **Bloqueantes (P0):** ninguno.
- **Siguiente acción:** revisar la Entrega 1 de T0.1 y hacer el commit `test(T0.1)`.

## 2. Reglas acordadas con el usuario
- Todo en español salvo los identificadores.
- Informes al usuario mínimos: solo lo que influye en una decisión.
- Consultar antes de cualquier decisión crítica (§5 de AGENTS.md).
- Neon pre-revisa todos los planes y ADR antes de llevarlos al usuario.
- Workflow SDD + TDD v2.1, con la plantilla de Obsidian (`Workflow/Workflow SDD + TDD multi-agente (plantilla).md`).
- El el diario técnico vive en Obsidian (`Diarios de Proyectos/CampaignPilot — Diario técnico.md`) y sigue `Estructura Diarios.md`: se actualiza tras cada bloque, y se propone un mini-reto.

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
| 0 | En curso |
| 1-6 | Pendientes |

## 6. Hallazgos abiertos
- GPT-6 Luna: verificar el id exacto del modelo en OpenCode antes de su primer ticket.

## 7. Comandos
- `make install` · `make check` · `make smoke` (disponibles desde T0.1)
