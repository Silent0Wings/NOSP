# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=cap_holdout; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\predictions\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-1.01459` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.01077` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.989389` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.856907` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-6.05195` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `0` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `88.6667%` | `--` | INFO |
| **Mean Cost Reduction** | `-1.06218%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `135 / 150 (90%)` | `<= 5.0%` | FAIL |
| **Negative Headroom Count (C_SAH < C_opt)** | `5 / 150` | `0` | WARN |

> **Verdict:** Fails M2 Headroom Exit Gate (etaPooled >= 0.85 && costRatio < 1.0). Hyperparameter retuning required.


---

## Provenance (dataset-fingerprint-chain)

| Field | SHA-256 |
|---|---|
| evaluated dataset (computed) | `fbe884a277be4c1741f69482ddd7090918d90b1e807a111edc86acb80e2d995e` |
| checkpoint training dataset (CSV) | `fbe884a277be4c1741f69482ddd7090918d90b1e807a111edc86acb80e2d995e` |
| exporter evaluation dataset (CSV) | `fbe884a277be4c1741f69482ddd7090918d90b1e807a111edc86acb80e2d995e` |
| **fingerprint** | **MATCH** |

## Run Parameters

| Parameter | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\dataset.nospds` |
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\predictions\m2_predictions_cap_holdout.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\m2_gate_cap_holdout.md` |
| split name | cap_holdout |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 1000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 150 |
| unique matched held-out views | 150 |
| prediction rows evaluated (population a) | 150 |
| population b views | 78 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 150 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 78 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **1.01062** | 150 |
| oracle (per-view best cell) | 0.98896 | 150 |
| best constant cell (X, t=0.36) | 0.99241 | 150 |
| random finite cell (seed 1337) | 1.02949 | 150 |
| SAH | 1.00000 | 150 |

**Model vs best constant cell:** WORSE by 1.8214 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 5 | 0.000 | 0.00 | n/a | n/a | 1.02001 | 1.00265 |
| 0 < headroom <= 0.5 % | 34 | -8.614 | -34.55 | -4.6514 | 0.2783 | 1.01264 | 0.99924 |
| 0.5 < headroom <= 1 % | 33 | -1.789 | -5.02 | -1.6834 | 0.5681 | 1.01266 | 0.99573 |
| 1 < headroom <= 5 % | 78 | -0.559 | -2.08 | -0.4931 | 0.7360 | 1.00828 | 0.98764 |
| headroom > 5 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| all views | 150 | -2.637 | -34.55 | -1.0146 | 0.6740 | 1.01077 | 0.99285 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 5 / 150 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 861, 865, 866, 869, 895.

## Population (a) - ALL matched held-out views, no exclusion (n = 150)

| Metric | Value |
|---|---:|
| totalViews | 150 |
| etaPooled | -1.0146 |
| costRatio | 1.01077 |
| oracleCostRatio | 0.98939 |
| meanEta | -2.6365 |
| medianEta | -0.8569 |
| p10Eta | -6.0519 |
| p90Eta | 0.0000 |
| fractionNegativeEta | 88.67 % |
| regressionCount | 135 |
| regressionPct | 90.00 % |
| meanCostReductionPct | -1.0622 % |
| negativeHeadroomCount | 5 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 78)

| Metric | Value |
|---|---:|
| totalViews | 78 |
| etaPooled | -0.4931 |
| costRatio | 1.00828 |
| oracleCostRatio | 0.98320 |
| meanEta | -0.5586 |
| medianEta | -0.4234 |
| p10Eta | -1.5831 |
| p90Eta | 0.0394 |
| fractionNegativeEta | 87.18 % |
| regressionCount | 66 |
| regressionPct | 84.62 % |
| meanCostReductionPct | -0.8322 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 906 | 38376.3984 | 38346.0000 | 39426.8008 | 30.398438 | -34.55 |
| 859 | 41590.0000 | 41544.8008 | 42914.8008 | 45.199219 | -29.31 |
| 887 | 39138.3984 | 39120.0000 | 39672.0000 | 18.398438 | -29.00 |
| 885 | 37572.0000 | 37561.1992 | 37850.0000 | 10.800781 | -25.74 |
| 854 | 43031.6016 | 43014.0000 | 43453.6016 | 17.601562 | -23.98 |
| 856 | 38392.0000 | 38368.0000 | 38865.6016 | 24.000000 | -19.73 |
| 877 | 37204.0000 | 37166.8008 | 37843.6016 | 37.199219 | -17.19 |
| 890 | 37976.3984 | 37891.1992 | 39048.0000 | 85.199219 | -12.58 |
| 861 | 41392.8008 | 41493.6016 | 42880.8008 | -100.800781 | 0.00 |
| 865 | 41234.8008 | 41252.0000 | 41328.0000 | -17.199219 | 0.00 |

## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 150 |
| min | -0.2435 |
| P10 | 0.1413 |
| median | 1.0685 |
| mean | 1.1041 |
| P90 | 2.0469 |
| max | 3.1464 |
| count with headroom > 0 | 145 / 150 |
| count with headroom >= 1% | 78 / 150 |

## Notes and caveats

1. Gate metric: Pooled efficiency ratio etaPooled = sum(C_SAH - C_pred) / sum(C_SAH - C_opt) and costRatio = sum(C_pred) / sum(C_SAH) < 1.0. This aggregates total work across views, avoiding Cauchy-like distortion from thin denominators in per-view ratios.
2. Diagnostic per-view eta: Evaluated on population (b) (headroom >= 1.000%). Reported as median and P10 worst-decile rather than unclamped arithmetic mean.
3. Degenerate views: Views where C_SAH - C_opt <= 1e-6 have virtually zero headroom; a tiny prediction offset can create extreme per-view ratios (e.g. -84,000). The outlier table above logs these cases.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes costRatio = +inf. This run: 0 / 150 rows in population (a), 0 / 78 in population (b).
5. Negative headroom: 5 views have C_SAH < C_opt in the raw dataset.

