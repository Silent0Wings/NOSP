# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\predictions\m2_predictions_interleaved.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-1.74605` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.01111` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.993637` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.955389` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-10.7222` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `0.0768642` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `73%` | `--` | INFO |
| **Mean Cost Reduction** | `-1.11978%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `83 / 100 (83%)` | `<= 5.0%` | FAIL |
| **Negative Headroom Count (C_SAH < C_opt)** | `13 / 100` | `0` | WARN |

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
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\predictions\m2_predictions_interleaved.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\m2_gate_interleaved.md` |
| split name | interleaved |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 1000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 100 |
| unique matched held-out views | 100 |
| prediction rows evaluated (population a) | 100 |
| population b views | 27 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 100 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 27 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **1.01120** | 100 |
| oracle (per-view best cell) | 0.99341 | 100 |
| best constant cell (Y, t=0.44) | 1.00019 | 100 |
| random finite cell (seed 1337) | 1.03280 | 100 |
| SAH | 1.00000 | 100 |

**Model vs best constant cell:** WORSE by 1.1005 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 13 | 0.000 | 0.00 | n/a | n/a | 1.01258 | 1.00397 |
| 0 < headroom <= 0.5 % | 33 | -27.982 | -327.08 | -6.0896 | 0.0095 | 1.01286 | 0.99998 |
| 0.5 < headroom <= 1 % | 27 | -1.413 | -4.04 | -1.4141 | 0.1697 | 1.00978 | 0.99883 |
| 1 < headroom <= 5 % | 27 | -0.637 | -2.45 | -0.5963 | 0.0062 | 1.00943 | 0.99990 |
| headroom > 5 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| all views | 100 | -9.788 | -327.08 | -1.7460 | -0.0269 | 1.01111 | 1.00017 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 13 / 100 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 205, 295, 365, 395, 415, 465, 515, 575, 595, 675, 835, 865, 895.

## Population (a) - ALL matched held-out views, no exclusion (n = 100)

| Metric | Value |
|---|---:|
| totalViews | 100 |
| etaPooled | -1.7460 |
| costRatio | 1.01111 |
| oracleCostRatio | 0.99364 |
| meanEta | -9.7875 |
| medianEta | -0.9554 |
| p10Eta | -10.7222 |
| p90Eta | 0.0769 |
| fractionNegativeEta | 73.00 % |
| regressionCount | 83 |
| regressionPct | 83.00 % |
| meanCostReductionPct | -1.1198 % |
| negativeHeadroomCount | 13 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 27)

| Metric | Value |
|---|---:|
| totalViews | 27 |
| etaPooled | -0.5963 |
| costRatio | 1.00943 |
| oracleCostRatio | 0.98419 |
| meanEta | -0.6372 |
| medianEta | -0.5693 |
| p10Eta | -1.6702 |
| p90Eta | 0.0539 |
| fractionNegativeEta | 81.48 % |
| regressionCount | 20 |
| regressionPct | 74.07 % |
| meanCostReductionPct | -0.9596 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 195 | 40430.8008 | 40430.3984 | 40562.3984 | 0.402344 | -327.08 |
| 825 | 42876.0000 | 42870.0000 | 43824.8008 | 6.000000 | -158.13 |
| 645 | 44587.1992 | 44581.6016 | 45130.8008 | 5.597656 | -97.11 |
| 885 | 37572.0000 | 37561.1992 | 38484.3984 | 10.800781 | -84.48 |
| 315 | 44932.3984 | 44921.1992 | 45560.8008 | 11.199219 | -56.11 |
| 765 | 43741.6016 | 43701.1992 | 44828.0000 | 40.402344 | -26.89 |
| 815 | 42215.1992 | 42196.0000 | 42669.1992 | 19.199219 | -23.65 |
| 785 | 41176.0000 | 41165.6016 | 41391.6016 | 10.398438 | -20.73 |
| 355 | 42154.8008 | 42111.6016 | 42935.6016 | 43.199219 | -18.07 |
| 725 | 39594.0000 | 39513.1992 | 40914.8008 | 80.800781 | -16.35 |

## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 100 |
| min | -1.3020 |
| P10 | -0.0417 |
| median | 0.5591 |
| mean | 0.6591 |
| P90 | 1.5689 |
| max | 2.6890 |
| count with headroom > 0 | 87 / 100 |
| count with headroom >= 1% | 27 / 100 |

## Notes and caveats

1. Gate metric: Pooled efficiency ratio etaPooled = sum(C_SAH - C_pred) / sum(C_SAH - C_opt) and costRatio = sum(C_pred) / sum(C_SAH) < 1.0. This aggregates total work across views, avoiding Cauchy-like distortion from thin denominators in per-view ratios.
2. Diagnostic per-view eta: Evaluated on population (b) (headroom >= 1.000%). Reported as median and P10 worst-decile rather than unclamped arithmetic mean.
3. Degenerate views: Views where C_SAH - C_opt <= 1e-6 have virtually zero headroom; a tiny prediction offset can create extreme per-view ratios (e.g. -84,000). The outlier table above logs these cases.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes costRatio = +inf. This run: 0 / 100 rows in population (a), 0 / 27 in population (b).
5. Negative headroom: 13 views have C_SAH < C_opt in the raw dataset.

