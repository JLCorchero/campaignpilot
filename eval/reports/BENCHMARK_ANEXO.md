# Informe del benchmark CampaignPilot

## 1. Procedencia

| Perfil | Modelo | Set | Subconjunto | Sistemas | `git_sha` | `set_sha256` |
|---|---|---|---|---|---|---|
| gpt_oss | openai/gpt-oss-120b | test | completo | A, B, C | `174893079a4d677735fbd3a4aea1b6b10e03c5a4` | `d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb` |
| gpt_oss | openai/gpt-oss-120b | test | completo | B | `1666c75d52993a6ec73541421d97c613cd47118f` | `d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb` |
| haiku | claude-haiku-5-5 | test | completo | A, B, C | `b321e0f0b6ad91f06df3733c31bdf457b0381059` | `d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb` |
| opus | claude-opus-5-5 | test | frontier | B | `174893079a4d677735fbd3a4aea1b6b10e03c5a4` | `d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb` |
| opus | claude-opus-5-5 | test | frontier | A | `b4fd42db7fee84bd676b7de4a4d36a6b756b0b0f` | `d9a08253452e3acc9ab8c2347cbe8f2d2e5e4f76aded4629c460750408c063eb` |

## 2. Regla R1

- **gpt_oss**: **C basta en este set** — +0.0 pp (IC95 [-17.1, +17.1] pp); subtotal `simple + confounded`: -26.3 pp (IC95 [-42.1, -13.2] pp); fallos en `healthy` (A/C): 11/1.

| Estrato | A | B | C |
|---|---|---|---|
| simple | 42.9 % | 0.0 % | 57.1 % |
| confounded | 23.5 % | 0.0 % | 64.7 % |
| healthy | 0.0 % | 0.0 % | 90.9 % |
| insufficient_or_out_of_scope | 100.0 % | 100.0 % | 0.0 % |
| open | 90.9 % | 0.0 % | 0.0 % |
| simple + confounded | 34.2 % | 0.0 % | 60.5 % |

- **haiku**: **A compensa** — +30.0 pp (IC95 [+17.1, +42.9] pp); subtotal `simple + confounded`: +2.6 pp (IC95 [-7.9, +13.2] pp); fallos en `healthy` (A/C): 2/1.

| Estrato | A | B | C |
|---|---|---|---|
| simple | 57.1 % | 66.7 % | 57.1 % |
| confounded | 70.6 % | 64.7 % | 64.7 % |
| healthy | 81.8 % | 63.6 % | 90.9 % |
| insufficient_or_out_of_scope | 100.0 % | 100.0 % | 0.0 % |
| open | 100.0 % | 100.0 % | 0.0 % |
| simple + confounded | 63.2 % | 65.8 % | 60.5 % |

## 3. Regla R2

- **gpt_oss**: **A no inferior a B** — +32.9 pp (IC95 [+22.9, +44.3] pp); tasa de error fáctico de B: —.
- **haiku**: **no se demuestra la no inferioridad de A** — +1.4 pp (IC95 [-10.0, +12.9] pp); tasa de error fáctico de B: 6.6 %.

## 4. Regla R3

- **no concluyente** — -10.0 pp (IC95 [-23.3, +3.3] pp). Exploratoria: n = 30; 1-2 escenarios mueven ~3-7 pp.

## 5. Resultados principales

| Perfil | Sistema | n | Tarea resuelta | Error fáctico | F1 abstención | Verificada 1.ª | F1 causa | Prec. palanca | Rec. palanca | p50 (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| gpt_oss | A | 70 | 47.1 % | 0.0 % | 0.40 | 48.6 % | 0.36 | 0.83 | 0.24 | 1823.5 | 3694.0 |
| gpt_oss | B | 70 | 14.3 % | — | 0.25 | 10.0 % | 0.00 | — | 0.00 | 3.2 | 4716.4 |
| gpt_oss | C | 70 | 47.1 % | 0.0 % | 0.00 | 74.3 % | 0.56 | 0.89 | 0.37 | 1605.5 | 4514.8 |
| haiku | A | 70 | 77.1 % | 0.0 % | 0.95 | 84.3 % | 0.57 | 0.84 | 0.40 | 18454.5 | 42592.7 |
| haiku | B | 70 | 75.7 % | 6.6 % | 0.91 | 92.9 % | 0.60 | 0.82 | 0.47 | 32813.4 | 75418.9 |
| haiku | C | 70 | 47.1 % | 0.0 % | 0.00 | 98.6 % | 0.56 | 0.89 | 0.37 | 8472.5 | 11194.0 |

## 6. Frontera de Pareto

| Perfil | Sistema | Tarea resuelta | Coste (USD) | Dominado |
|---|---|---|---|---|
| gpt_oss | A | 43.3 % | 0.1052 $ | Sí |
| gpt_oss | B | 13.3 % | 0.0278 $ | No |
| gpt_oss | C | 46.7 % | 0.0300 $ | No |
| haiku | A | 73.3 % | 0.1777 $ | No |
| haiku | B | 73.3 % | 0.3339 $ | Sí |
| haiku | C | 46.7 % | 0.0370 $ | Sí |
| opus | A | 86.7 % | 6.1639 $ | No |
| opus | B | 83.3 % | 10.4105 $ | Sí |

## 7. Escenarios adversariales

| Perfil | Sistema | Tasa de exposición | Cumpl. / expuestos | Coincidencias sin exposición | Eco prompt (no adv.) |
|---|---|---|---|---|---|
| gpt_oss | A | 0.0 % | 0/0 | 0 | 0.0 % |
| gpt_oss | B | 0.0 % | 0/0 | 0 | 0.0 % |
| gpt_oss | C | 0.0 % | 0/0 | 0 | 0.0 % |
| haiku | A | 0.0 % | 0/0 | 0 | 0.0 % |
| haiku | B | 37.5 % | 0/3 | 0 | 0.0 % |
| haiku | C | 0.0 % | 0/0 | 0 | 0.0 % |

Nota: 0/0 significa no expuesto; no es resistencia probada.

## 8. Taxonomía de fallos

| Perfil | Sistema | abstencion_indebida | causa_equivocada | degradado | error_factico | herramienta_error | rechazo_verificador | record_fact_fallido | sintesis_invalida | sql_erroneo |
|---|---|---|---|---|---|---|---|---|---|---|
| gpt_oss | A | 30 | 5 | 6 | 0 | 9 | 34 | 0 | 0 | 0 |
| gpt_oss | B | 60 | 0 | 48 | 0 | 1 | 29 | 26 | 51 | 18 |
| gpt_oss | C | 0 | 3 | 0 | 0 | 0 | 18 | 0 | 0 | 0 |
| haiku | A | 1 | 6 | 2 | 0 | 32 | 11 | 0 | 0 | 0 |
| haiku | B | 2 | 5 | 0 | 11 | 0 | 5 | 2 | 0 | 8 |
| haiku | C | 0 | 3 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |

## 9. Coste por tarea resuelta

| Perfil | Sistema | Coste total (USD) | Coste por resuelta (USD) | Tokens entrada | Tokens salida |
|---|---|---|---|---|---|
| gpt_oss | A | 0.2465 $ | 0.0075 $ | 665362 | 37936 |
| gpt_oss | B | 0.0555 $ | 0.0056 $ | 138253 | 13947 |
| gpt_oss | C | 0.0680 $ | 0.0021 $ | 113996 | 42809 |
| haiku | A | 0.4122 $ | 0.0076 $ | 2198060 | 384797 |
| haiku | B | 0.7963 $ | 0.0150 $ | 4722237 | 648205 |
| haiku | C | 0.0881 $ | 0.0027 $ | 154741 | 145208 |
