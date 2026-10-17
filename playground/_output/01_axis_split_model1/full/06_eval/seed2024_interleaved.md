# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved seed=2024; requiredEta=0.8500; predictions=C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed2024\m2_predictions_interleaved.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-0.796486` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.01155` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.985503` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.556925` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-6.76451` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `0.507246` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `66.6667%` | `--` | INFO |
| **Mean Cost Reduction** | `-0.906684%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `440 / 600 (73.3333%)` | `<= 5.0%` | FAIL |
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
| predictions | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed2024\m2_predictions_interleaved.csv` |
| report | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\06_eval\seed2024_interleaved.md` |
| split name | interleaved seed=2024 |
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
| **model predictions** | **1.00907** | 600 |
| oracle (per-view best cell) | 0.98791 | 600 |
| best constant cell (Y, t=0.44) | 1.00019 | 600 |
| random finite cell (seed 1337) | 1.02379 | 600 |
| SAH | 1.00000 | 600 |

**Model vs best constant cell:** WORSE by 0.8880 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 56 | 0.000 | 0.00 | n/a | n/a | 1.02365 | 1.00607 |
| 0 < headroom <= 0.5 % | 133 | -23.305 | -1603.60 | -7.5759 | -0.1699 | 1.01796 | 1.00040 |
| 0.5 < headroom <= 1 % | 127 | -1.582 | -9.39 | -2.2969 | 0.0612 | 1.01705 | 0.99955 |
| 1 < headroom <= 5 % | 272 | -0.267 | -3.77 | -0.3177 | 0.0268 | 1.00700 | 0.99941 |
| headroom > 5 % | 12 | 0.270 | -0.23 | 0.3703 | 0.0709 | 0.97356 | 0.99494 |
| all views | 600 | -5.616 | -1603.60 | -0.7965 | -0.0203 | 1.01155 | 1.00029 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 56 / 600 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 135, 245, 295, 345, 355, 405, 455, 615, 675, 1135, 1235, 1245, 1295, 1355, 1365, 1405, 1455, 1465, 1505, 1515 (+36 more).

## Population (a) - ALL matched held-out views, no exclusion (n = 600)

| Metric | Value |
|---|---:|
| totalViews | 600 |
| etaPooled | -0.7965 |
| costRatio | 1.01155 |
| oracleCostRatio | 0.98550 |
| meanEta | -5.6165 |
| medianEta | -0.5569 |
| p10Eta | -6.7645 |
| p90Eta | 0.5072 |
| fractionNegativeEta | 66.67 % |
| regressionCount | 440 |
| regressionPct | 73.33 % |
| meanCostReductionPct | -0.9067 % |
| negativeHeadroomCount | 56 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 284)

| Metric | Value |
|---|---:|
| totalViews | 284 |
| etaPooled | -0.1406 |
| costRatio | 1.00377 |
| oracleCostRatio | 0.97318 |
| meanEta | -0.2444 |
| medianEta | -0.1244 |
| p10Eta | -1.2310 |
| p90Eta | 0.7110 |
| fractionNegativeEta | 57.04 % |
| regressionCount | 156 |
| regressionPct | 54.93 % |
| meanCostReductionPct | -0.2078 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 2195 | 40430.8008 | 40430.3984 | 41076.0000 | 0.402344 | -1603.60 |
| 2645 | 44587.1992 | 44581.6016 | 45287.1992 | 5.597656 | -125.05 |
| 2825 | 42876.0000 | 42870.0000 | 43289.6016 | 6.000000 | -68.93 |
| 1345 | 105343.6016 | 105287.2031 | 108727.6016 | 56.398438 | -60.00 |
| 2885 | 37572.0000 | 37561.1992 | 38088.0000 | 10.800781 | -47.77 |
| 1305 | 108548.3984 | 108488.0000 | 111411.6016 | 60.398438 | -47.41 |
| 1835 | 97803.2031 | 97775.2031 | 99087.6016 | 28.000000 | -45.87 |
| 5425 | 4597.6001 | 4596.7998 | 4627.2002 | 0.800293 | -36.99 |
| 2315 | 44932.3984 | 44921.1992 | 45322.0000 | 11.199219 | -34.79 |
| 2815 | 42215.1992 | 42196.0000 | 42868.8008 | 19.199219 | -34.04 |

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

