# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=cap_holdout seed=7; requiredEta=0.8500; predictions=C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed7\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-1.31229` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.01776` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.986469` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.635292` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-5.87157` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `0.345947` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `75.7778%` | `--` | INFO |
| **Mean Cost Reduction** | `-1.20844%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `682 / 900 (75.7778%)` | `<= 5.0%` | FAIL |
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
| predictions | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed7\m2_predictions_cap_holdout.csv` |
| report | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\05_eval\seed7_cap_holdout.md` |
| split name | cap_holdout seed=7 |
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
| **model predictions** | **1.01208** | 900 |
| oracle (per-view best cell) | 0.98704 | 900 |
| best constant cell (X, t=0.36) | 0.99525 | 900 |
| random finite cell (seed 1337) | 1.02231 | 900 |
| SAH | 1.00000 | 900 |

**Model vs best constant cell:** WORSE by 1.6833 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 28 | 0.000 | 0.00 | n/a | n/a | 1.01257 | 1.00555 |
| 0 < headroom <= 0.5 % | 150 | -18.803 | -984.79 | -8.5889 | -2.1721 | 1.02029 | 1.00513 |
| 0.5 < headroom <= 1 % | 185 | -1.855 | -12.02 | -2.7005 | 0.0813 | 1.02024 | 0.99939 |
| 1 < headroom <= 5 % | 535 | -0.647 | -7.31 | -0.8226 | 0.5812 | 1.01643 | 0.98839 |
| headroom > 5 % | 2 | -0.140 | -0.29 | -0.1358 | 1.0000 | 1.00728 | 0.94638 |
| all views | 900 | -3.900 | -984.79 | -1.3123 | 0.4276 | 1.01776 | 0.99421 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 28 / 900 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 1853, 1861, 1864, 1866, 1874, 1877, 1882, 1885, 1895, 1903, 1908, 2861, 2865, 2866, 2869, 2895, 3852, 3887, 3892, 3903 (+8 more).

## Population (a) - ALL matched held-out views, no exclusion (n = 900)

| Metric | Value |
|---|---:|
| totalViews | 900 |
| etaPooled | -1.3123 |
| costRatio | 1.01776 |
| oracleCostRatio | 0.98647 |
| meanEta | -3.8999 |
| medianEta | -0.6353 |
| p10Eta | -5.8716 |
| p90Eta | 0.3459 |
| fractionNegativeEta | 75.78 % |
| regressionCount | 682 |
| regressionPct | 75.78 % |
| meanCostReductionPct | -1.2084 % |
| negativeHeadroomCount | 28 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 537)

| Metric | Value |
|---|---:|
| totalViews | 537 |
| etaPooled | -0.8022 |
| costRatio | 1.01633 |
| oracleCostRatio | 0.97965 |
| meanEta | -0.6450 |
| medianEta | -0.3683 |
| p10Eta | -2.0579 |
| p90Eta | 0.4254 |
| fractionNegativeEta | 71.69 % |
| regressionCount | 368 |
| regressionPct | 68.53 % |
| meanCostReductionPct | -0.9835 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 1867 | 107797.2031 | 107794.0000 | 110951.6016 | 3.203125 | -984.79 |
| 1927 | 96120.0000 | 96050.3984 | 103929.6016 | 69.601562 | -112.20 |
| 1922 | 103802.3984 | 103778.3984 | 106408.3984 | 24.000000 | -108.58 |
| 4962 | 5870.7998 | 5869.6001 | 5976.0000 | 1.199707 | -87.69 |
| 1935 | 99887.6016 | 99799.6016 | 106800.7969 | 88.000000 | -78.56 |
| 1888 | 107152.7969 | 107106.0000 | 110805.6016 | 46.796875 | -78.06 |
| 3906 | 12680.4004 | 12673.2002 | 13067.2002 | 7.200195 | -53.72 |
| 1914 | 100679.2031 | 100661.2031 | 101595.2031 | 18.000000 | -50.89 |
| 2885 | 37572.0000 | 37561.1992 | 38088.0000 | 10.800781 | -47.77 |
| 1943 | 101633.6016 | 101464.7969 | 109122.7969 | 168.804688 | -44.37 |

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

