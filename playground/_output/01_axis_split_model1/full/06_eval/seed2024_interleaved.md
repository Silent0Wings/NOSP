# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved seed=2024; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed2024\m2_predictions_interleaved.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-0.349873` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.00507` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.985503` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.222145` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-5.02784` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `0.563035` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `60.1667%` | `--` | INFO |
| **Mean Cost Reduction** | `-0.465788%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `394 / 600 (65.6667%)` | `<= 5.0%` | FAIL |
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
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed2024\m2_predictions_interleaved.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\01_axis_split_model1\full\06_eval\seed2024_interleaved.md` |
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
| **model predictions** | **1.00466** | 600 |
| oracle (per-view best cell) | 0.98791 | 600 |
| best constant cell (Y, t=0.44) | 1.00019 | 600 |
| random finite cell (seed 1337) | 1.02379 | 600 |
| SAH | 1.00000 | 600 |

**Model vs best constant cell:** WORSE by 0.4471 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 56 | 0.000 | 0.00 | n/a | n/a | 1.01240 | 1.00607 |
| 0 < headroom <= 0.5 % | 133 | -8.513 | -143.80 | -4.3350 | -0.1699 | 1.01028 | 1.00040 |
| 0.5 < headroom <= 1 % | 127 | -1.112 | -9.44 | -1.6189 | 0.0612 | 1.01202 | 0.99955 |
| 1 < headroom <= 5 % | 272 | -0.146 | -4.09 | -0.0707 | 0.0268 | 1.00156 | 0.99941 |
| headroom > 5 % | 12 | 0.442 | -0.15 | 0.3894 | 0.0709 | 0.97219 | 0.99494 |
| all views | 600 | -2.180 | -143.80 | -0.3499 | -0.0203 | 1.00507 | 1.00029 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 56 / 600 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 135, 245, 295, 345, 355, 405, 455, 615, 675, 1135, 1235, 1245, 1295, 1355, 1365, 1405, 1455, 1465, 1505, 1515 (+36 more).

## Population (a) - ALL matched held-out views, no exclusion (n = 600)

| Metric | Value |
|---|---:|
| totalViews | 600 |
| etaPooled | -0.3499 |
| costRatio | 1.00507 |
| oracleCostRatio | 0.98550 |
| meanEta | -2.1800 |
| medianEta | -0.2221 |
| p10Eta | -5.0278 |
| p90Eta | 0.5630 |
| fractionNegativeEta | 60.17 % |
| regressionCount | 394 |
| regressionPct | 65.67 % |
| meanCostReductionPct | -0.4658 % |
| negativeHeadroomCount | 56 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 284)

| Metric | Value |
|---|---:|
| totalViews | 284 |
| etaPooled | 0.0478 |
| costRatio | 0.99872 |
| oracleCostRatio | 0.97318 |
| meanEta | -0.1214 |
| medianEta | -0.0032 |
| p10Eta | -1.0885 |
| p90Eta | 0.6987 |
| fractionNegativeEta | 50.70 % |
| regressionCount | 132 |
| regressionPct | 46.48 % |
| meanCostReductionPct | 0.0760 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio < 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 2825 | 42876.0000 | 42870.0000 | 43738.8008 | 6.000000 | -143.80 |
| 2645 | 44587.1992 | 44581.6016 | 45287.1992 | 5.597656 | -125.05 |
| 1835 | 97803.2031 | 97775.2031 | 99087.6016 | 28.000000 | -45.87 |
| 3285 | 13733.5996 | 13725.5996 | 14072.0000 | 8.000000 | -42.30 |
| 5425 | 4597.6001 | 4596.7998 | 4627.2002 | 0.800293 | -36.99 |
| 2885 | 37572.0000 | 37561.1992 | 37892.3984 | 10.800781 | -29.66 |
| 1825 | 104978.7969 | 104881.6016 | 107744.3984 | 97.195312 | -28.45 |
| 5335 | 4502.0000 | 4500.3999 | 4538.3999 | 1.600098 | -22.75 |
| 4715 | 6482.7998 | 6477.6001 | 6598.3999 | 5.199707 | -22.23 |
| 1315 | 121362.3984 | 121281.6016 | 123138.8047 | 80.796875 | -21.99 |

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

