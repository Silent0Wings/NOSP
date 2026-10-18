# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=cap_holdout seed=1337; requiredEta=0.8500; predictions=C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed1337\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-0.830878` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.01124` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.986469` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.375723` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-3.87138` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `0.478312` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `69.6667%` | `--` | INFO |
| **Mean Cost Reduction** | `-0.813619%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `624 / 900 (69.3333%)` | `<= 5.0%` | FAIL |
| **Negative Headroom Count (C_SAH < C_opt)** | `28 / 900` | `0` | WARN |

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
| predictions | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed1337\m2_predictions_cap_holdout.csv` |
| report | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\06_eval\seed1337_cap_holdout.md` |
| split name | cap_holdout seed=1337 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 6000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 900 |
| unique matched held-out views | 900 |
| prediction rows evaluated (population a) | 900 |
| population b views | 537 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 900 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 537 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **1.00814** | 900 |
| oracle (per-view best cell) | 0.98704 | 900 |
| best constant cell (X, t=0.36) | 0.99525 | 900 |
| random finite cell (seed 1337) | 1.02231 | 900 |
| SAH | 1.00000 | 900 |

**Model vs best constant cell:** WORSE by 1.2885 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 28 | 0.000 | 0.00 | n/a | n/a | 1.01614 | 1.00555 |
| 0 < headroom <= 0.5 % | 150 | -10.147 | -209.89 | -3.9146 | -2.1721 | 1.00925 | 1.00513 |
| 0.5 < headroom <= 1 % | 185 | -1.347 | -13.13 | -1.9187 | 0.0813 | 1.01438 | 0.99939 |
| 1 < headroom <= 5 % | 535 | -0.434 | -5.73 | -0.5395 | 0.5812 | 1.01078 | 0.98839 |
| headroom > 5 % | 2 | -0.328 | -0.47 | -0.3317 | 1.0000 | 1.01779 | 0.94638 |
| all views | 900 | -2.227 | -209.89 | -0.8309 | 0.4276 | 1.01124 | 0.99421 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 28 / 900 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 1853, 1861, 1864, 1866, 1874, 1877, 1882, 1885, 1895, 1903, 1908, 2861, 2865, 2866, 2869, 2895, 3852, 3887, 3892, 3903 (+8 more).

## Population (a) - ALL matched held-out views, no exclusion (n = 900)

| Metric | Value |
|---|---:|
| totalViews | 900 |
| etaPooled | -0.8309 |
| costRatio | 1.01124 |
| oracleCostRatio | 0.98647 |
| meanEta | -2.2269 |
| medianEta | -0.3757 |
| p10Eta | -3.8714 |
| p90Eta | 0.4783 |
| fractionNegativeEta | 69.67 % |
| regressionCount | 624 |
| regressionPct | 69.33 % |
| meanCostReductionPct | -0.8136 % |
| negativeHeadroomCount | 28 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 537)

| Metric | Value |
|---|---:|
| totalViews | 537 |
| etaPooled | -0.5334 |
| costRatio | 1.01085 |
| oracleCostRatio | 0.97965 |
| meanEta | -0.4339 |
| medianEta | -0.2238 |
| p10Eta | -1.6017 |
| p90Eta | 0.4857 |
| fractionNegativeEta | 66.48 % |
| regressionCount | 336 |
| regressionPct | 62.57 % |
| meanCostReductionPct | -0.6599 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 1909 | 107497.2031 | 107488.7969 | 109261.6016 | 8.406250 | -209.89 |
| 4888 | 6316.0000 | 6314.3999 | 6552.0000 | 1.600098 | -147.49 |
| 4962 | 5870.7998 | 5869.6001 | 5994.3999 | 1.199707 | -103.03 |
| 1872 | 96522.0000 | 96470.7969 | 100124.0000 | 51.203125 | -70.35 |
| 3867 | 13657.2002 | 13650.0000 | 14056.7998 | 7.200195 | -55.50 |
| 1869 | 99409.6016 | 99386.3984 | 100678.3984 | 23.203125 | -54.68 |
| 1922 | 103802.3984 | 103778.3984 | 105012.0000 | 24.000000 | -50.40 |
| 1898 | 95509.2031 | 95468.0000 | 97250.0000 | 41.203125 | -42.25 |
| 2856 | 38392.0000 | 38368.0000 | 39373.6016 | 24.000000 | -40.90 |
| 3869 | 13090.4004 | 13082.4004 | 13393.2002 | 8.000000 | -37.85 |

## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 900 |
| min | -1.1209 |
| P10 | 0.2243 |
| median | 1.2022 |
| mean | 1.2957 |
| P90 | 2.4657 |
| max | 5.4626 |
| count with headroom > 0 | 872 / 900 |
| count with headroom >= 1% | 537 / 900 |

## Notes and caveats

1. Gate metric: Pooled efficiency ratio etaPooled = sum(C_SAH - C_pred) / sum(C_SAH - C_opt) and costRatio = sum(C_pred) / sum(C_SAH) < 1.0. This aggregates total work across views, avoiding Cauchy-like distortion from thin denominators in per-view ratios.
2. Diagnostic per-view eta: Evaluated on population (b) (headroom >= 1.000%). Reported as median and P10 worst-decile rather than unclamped arithmetic mean.
3. Degenerate views: Views where C_SAH - C_opt <= 1e-6 have virtually zero headroom; a tiny prediction offset can create extreme per-view ratios (e.g. -84,000). The outlier table above logs these cases.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes costRatio = +inf. This run: 0 / 900 rows in population (a), 0 / 537 in population (b).
5. Negative headroom: 28 views have C_SAH < C_opt in the raw dataset.

