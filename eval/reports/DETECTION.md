# Detección baseline y calibración

Escenarios de calibración evaluados: **30**.

## Regla y umbral seleccionado

Se maximiza el F1 medio por escenario anómalo, sujeto a una media de falsos positivos por escenario sano ≤ 0,5. En empate se elige el τ más alto. Si ningún τ cumple, se minimizan los falsos positivos sanos y después se maximiza F1 y τ.

**τ seleccionado: 3.5.**

## Rejilla de calibración

| τ | Precisión micro | Recall micro | F1 micro | F1 medio/escenario | FP sanos/escenario |
|---:|---:|---:|---:|---:|---:|
| 2 | 0.627 | 0.870 | 0.729 | 0.672 | 1.667 |
| 2.25 | 0.807 | 0.852 | 0.829 | 0.680 | 0.167 |
| 2.5 | 0.920 | 0.852 | 0.885 | 0.722 | 0.000 |
| 2.75 | 0.939 | 0.852 | 0.893 | 0.722 | 0.000 |
| 3 | 0.979 | 0.852 | 0.911 | 0.742 | 0.000 |
| 3.25 | 1.000 | 0.852 | 0.920 | 0.750 | 0.000 |
| 3.5 | 1.000 | 0.852 | 0.920 | 0.750 | 0.000 |
| 3.75 | 1.000 | 0.759 | 0.863 | 0.688 | 0.000 |
| 4 | 1.000 | 0.741 | 0.851 | 0.674 | 0.000 |
| 4.25 | 1.000 | 0.593 | 0.744 | 0.528 | 0.000 |
| 4.5 | 1.000 | 0.500 | 0.667 | 0.486 | 0.000 |
| 4.75 | 1.000 | 0.481 | 0.650 | 0.482 | 0.000 |
| 5 | 1.000 | 0.481 | 0.650 | 0.482 | 0.000 |

## Métricas por estrato

| Estrato | P / R / F1 micro |
|---|---:|
| confounded | 1.000 / 0.893 / 0.943 |
| healthy | 0.000 / 0.000 / 0.000 |
| simple | 1.000 / 0.808 / 0.894 |

## Recall por causa (entidades propias)

Cada causa se puntúa solo con las campañas afectadas por sus propias anomalías. No se reporta precisión por causa porque los falsos positivos no se atribuyen.

| Causa | TP/total | Recall |
|---|---:|---:|
| budget_cap | 5/5 | 1.000 |
| cpc_increase | 9/9 | 1.000 |
| creative_fatigue | 3/6 | 0.500 |
| cvr_drop | 0/5 | 0.000 |
| tracking_loss | 29/29 | 1.000 |

## `tracking_loss` sutil

Recall de entidades afectadas: **0.000** (0/0); escenarios sutiles: 0. Se considera sutil el rango de magnitud entre 0,10 y 0,20.

## Cobertura

Cobertura parcial: solo se evalúan estratos diagnosticables (`confounded`, `healthy`, `simple`). Se excluyen 0 escenarios no aplicables de estos estratos: ninguno. Los estratos `open` e `insufficient_or_out_of_scope` se incorporarán en la Fase 5.

## Pipeline C · diagnóstico (calibración)

Evaluación determinista de C con el τ seleccionado; cada escenario pesa lo mismo dentro de su estrato. La causa principal se compara con el orden de impacto de la verdad materializada; el F1 de causas vale 1 si ambos conjuntos están vacíos.

| Estrato | Acierto causa principal | F1 de causas | Acierto de estado |
|---|---:|---:|---:|
| confounded | 0.875 | 0.875 | 1.000 |
| healthy | 1.000 | 1.000 | 1.000 |
| simple | 0.625 | 0.625 | 0.625 |
