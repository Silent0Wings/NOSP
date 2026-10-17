# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved seed=1337; requiredEta=0.8500; predictions=C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed1337\m2_predictions_interleaved.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-0.450697` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.00653` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.985503` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.246274` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-5.60002` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `0.630244` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `60%` | `--` | INFO |
| **Mean Cost Reduction** | `-0.55455%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `393 / 600 (65.5%)` | `<= 5.0%` | FAIL |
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
| **model predictions** | **1.00555** | 600 |
| oracle (per-view best cell) | 0.98791 | 600 |
| best constant cell (Y, t=0.44) | 1.00019 | 600 |
| random finite cell (seed 1337) | 1.02379 | 600 |
| SAH | 1.00000 | 600 |

**Model vs best constant cell:** WORSE by 0.5358 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 56 | 0.000 | 0.00 | n/a | n/a | 1.01486 | 1.00607 |
| 0 < headroom <= 0.5 % | 133 | -10.873 | -219.59 | -5.3381 | -0.1699 | 1.01266 | 1.00040 |
| 0.5 < headroom <= 1 % | 127 | -0.983 | -7.23 | -1.2235 | 0.0612 | 1.00908 | 0.99955 |
| 1 < headroom <= 5 % | 272 | -0.146 | -3.06 | -0.1158 | 0.0268 | 1.00255 | 0.99941 |
| headroom > 5 % | 12 | 0.238 | -0.44 | 0.2378 | 0.0709 | 0.98302 | 0.99494 |
| all views | 600 | -2.680 | -219.59 | -0.4507 | -0.0203 | 1.00653 | 1.00029 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 56 / 600 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 135, 245, 295, 345, 355, 405, 455, 615, 675, 1135, 1235, 1245, 1295, 1355, 1365, 1405, 1455, 1465, 1505, 1515 (+36 more).

## Population (a) - ALL matched held-out views, no exclusion (n = 600)

| Metric | Value |
|---|---:|
| totalViews | 600 |
| etaPooled | -0.4507 |
| costRatio | 1.00653 |
| oracleCostRatio | 0.98550 |
| meanEta | -2.6796 |
| medianEta | -0.2463 |
| p10Eta | -5.6000 |
| p90Eta | 0.6302 |
| fractionNegativeEta | 60.00 % |
| regressionCount | 393 |
| regressionPct | 65.50 % |
| meanCostReductionPct | -0.5545 % |
| negativeHeadroomCount | 56 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 284)

| Metric | Value |
|---|---:|
| totalViews | 284 |
| etaPooled | -0.0248 |
| costRatio | 1.00067 |
| oracleCostRatio | 0.97318 |
| meanEta | -0.1299 |
| medianEta | -0.0900 |
| p10Eta | -1.0284 |
| p90Eta | 0.6545 |
| fractionNegativeEta | 54.58 % |
| regressionCount | 148 |
| regressionPct | 52.11 % |
| meanCostReductionPct | -0.0572 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 2645 | 44587.1992 | 44581.6016 | 45816.3984 | 5.597656 | -219.59 |
| 2195 | 40430.8008 | 40430.3984 | 40492.0000 | 0.402344 | -152.11 |
| 2825 | 42876.0000 | 42870.0000 | 43609.6016 | 6.000000 | -122.27 |
| 1835 | 97803.2031 | 97775.2031 | 99307.2031 | 28.000000 | -53.71 |
| 4405 | 5962.3999 | 5956.3999 | 6225.2002 | 6.000000 | -43.80 |
| 2815 | 42215.1992 | 42196.0000 | 42868.8008 | 19.199219 | -34.04 |
| 1625 | 103396.7969 | 103320.0000 | 105854.3984 | 76.796875 | -32.00 |
| 1315 | 121362.3984 | 121281.6016 | 123895.2031 | 80.796875 | -31.35 |
| 5425 | 4597.6001 | 4596.7998 | 4622.3999 | 0.800293 | -30.99 |
| 2785 | 41176.0000 | 41165.6016 | 41491.1992 | 10.398438 | -30.31 |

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

