# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved seed=1337; requiredEta=0.8500; predictions=C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed1337\m2_predictions_interleaved.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-0.421561` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.00611` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.985503` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.227984` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-5.99471` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `0.580645` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `60.6667%` | `--` | INFO |
| **Mean Cost Reduction** | `-0.518414%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `397 / 600 (66.1667%)` | `<= 5.0%` | FAIL |
| **Negative Headroom Count (C_SAH < C_opt)** | `56 / 600` | `0` | WARN |

> **Verdict:** Fails M2 Headroom Exit Gate (etaPooled >= 0.85 && costRatio < 1.0). Hyperparameter retuning required.


---

## Provenance (dataset-fingerprint-chain)

| Field | SHA-256 |
|---|---|
| evaluated dataset (computed) | `6fd9d1512030a266fe5d1e2eefd7af24894250dce8f94d49803122d4729e702c` |
| checkpoint training dataset (CSV) | `6fd9d1512030a266fe5d1e2eefd7af24894250dce8f94d49803122d4729e702c` |
| exporter evaluation dataset (CSV) | `6fd9d1512030a266fe5d1e2eefd7af24894250dce8f94d49803122d4729e702c` |
| **fingerprint** | **MATCH** |

## Run Parameters

| Parameter | Value |
|---|---|
| dataset | `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| predictions | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed1337\m2_predictions_interleaved.csv` |
| report | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\06_eval\seed1337_interleaved.md` |
| split name | interleaved seed=1337 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 6000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 600 |
| unique matched held-out views | 600 |
| prediction rows evaluated (population a) | 600 |
| population b views | 284 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 600 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 284 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **1.00518** | 600 |
| oracle (per-view best cell) | 0.98791 | 600 |
| best constant cell (Y, t=0.44) | 1.00019 | 600 |
| random finite cell (seed 1337) | 1.02379 | 600 |
| SAH | 1.00000 | 600 |

**Model vs best constant cell:** WORSE by 0.4997 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 56 | 0.000 | 0.00 | n/a | n/a | 1.01611 | 1.00607 |
| 0 < headroom <= 0.5 % | 133 | -38.969 | -3719.20 | -5.8581 | -0.1699 | 1.01389 | 1.00040 |
| 0.5 < headroom <= 1 % | 127 | -0.877 | -7.67 | -0.8560 | 0.0612 | 1.00636 | 0.99955 |
| 1 < headroom <= 5 % | 272 | -0.093 | -3.72 | -0.0921 | 0.0268 | 1.00203 | 0.99941 |
| headroom > 5 % | 12 | 0.348 | -0.25 | 0.3209 | 0.0709 | 0.97708 | 0.99494 |
| all views | 600 | -8.859 | -3719.20 | -0.4216 | -0.0203 | 1.00611 | 1.00029 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 56 / 600 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 135, 245, 295, 345, 355, 405, 455, 615, 675, 1135, 1235, 1245, 1295, 1355, 1365, 1405, 1455, 1465, 1505, 1515 (+36 more).

## Population (a) - ALL matched held-out views, no exclusion (n = 600)

| Metric | Value |
|---|---:|
| totalViews | 600 |
| etaPooled | -0.4216 |
| costRatio | 1.00611 |
| oracleCostRatio | 0.98550 |
| meanEta | -8.8591 |
| medianEta | -0.2280 |
| p10Eta | -5.9947 |
| p90Eta | 0.5806 |
| fractionNegativeEta | 60.67 % |
| regressionCount | 397 |
| regressionPct | 66.17 % |
| meanCostReductionPct | -0.5184 % |
| negativeHeadroomCount | 56 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 284)

| Metric | Value |
|---|---:|
| totalViews | 284 |
| etaPooled | 0.0142 |
| costRatio | 0.99962 |
| oracleCostRatio | 0.97318 |
| meanEta | -0.0747 |
| medianEta | -0.0291 |
| p10Eta | -0.9329 |
| p90Eta | 0.6506 |
| fractionNegativeEta | 52.82 % |
| regressionCount | 136 |
| regressionPct | 47.89 % |
| meanCostReductionPct | 0.0649 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio < 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 2195 | 40430.8008 | 40430.3984 | 41927.1992 | 0.402344 | -3719.20 |
| 2825 | 42876.0000 | 42870.0000 | 43824.8008 | 6.000000 | -158.13 |
| 2645 | 44587.1992 | 44581.6016 | 45130.8008 | 5.597656 | -97.11 |
| 2885 | 37572.0000 | 37561.1992 | 38515.6016 | 10.800781 | -87.36 |
| 1195 | 117572.7969 | 117522.7969 | 121627.2031 | 50.000000 | -81.09 |
| 505 | 137015.5938 | 136870.7969 | 145178.7969 | 144.796875 | -56.38 |
| 785 | 153974.7969 | 153862.0000 | 159247.2031 | 112.796875 | -46.74 |
| 2315 | 44932.3984 | 44921.1992 | 45450.3984 | 11.199219 | -46.25 |
| 3285 | 13733.5996 | 13725.5996 | 14072.0000 | 8.000000 | -42.30 |
| 1835 | 97803.2031 | 97775.2031 | 98838.3984 | 28.000000 | -36.97 |

## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 600 |
| min | -1.3020 |
| P10 | 0.0174 |
| median | 0.9139 |
| mean | 1.2086 |
| P90 | 2.5668 |
| max | 9.3808 |
| count with headroom > 0 | 544 / 600 |
| count with headroom >= 1% | 284 / 600 |

## Notes and caveats

1. Gate metric: Pooled efficiency ratio etaPooled = sum(C_SAH - C_pred) / sum(C_SAH - C_opt) and costRatio = sum(C_pred) / sum(C_SAH) < 1.0. This aggregates total work across views, avoiding Cauchy-like distortion from thin denominators in per-view ratios.
2. Diagnostic per-view eta: Evaluated on population (b) (headroom >= 1.000%). Reported as median and P10 worst-decile rather than unclamped arithmetic mean.
3. Degenerate views: Views where C_SAH - C_opt <= 1e-6 have virtually zero headroom; a tiny prediction offset can create extreme per-view ratios (e.g. -84,000). The outlier table above logs these cases.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes costRatio = +inf. This run: 0 / 600 rows in population (a), 0 / 284 in population (b).
5. Negative headroom: 56 views have C_SAH < C_opt in the raw dataset.

