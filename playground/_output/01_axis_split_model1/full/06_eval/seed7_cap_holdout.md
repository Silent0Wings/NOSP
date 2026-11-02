# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=cap_holdout seed=7; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed7\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-1.09838` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.01486` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.986469` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.51072` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-4.9107` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `0.473684` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `70.5556%` | `--` | INFO |
| **Mean Cost Reduction** | `-0.969303%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `628 / 900 (69.7778%)` | `<= 5.0%` | FAIL |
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
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed7\m2_predictions_cap_holdout.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\01_axis_split_model1\full\06_eval\seed7_cap_holdout.md` |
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
| **model predictions** | **1.00969** | 900 |
| oracle (per-view best cell) | 0.98704 | 900 |
| best constant cell (X, t=0.36) | 0.99525 | 900 |
| random finite cell (seed 1337) | 1.02231 | 900 |
| SAH | 1.00000 | 900 |

**Model vs best constant cell:** WORSE by 1.4442 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 28 | 0.000 | 0.00 | n/a | n/a | 1.01491 | 1.00555 |
| 0 < headroom <= 0.5 % | 150 | -14.350 | -399.89 | -7.2771 | -2.1721 | 1.01719 | 1.00513 |
| 0.5 < headroom <= 1 % | 185 | -1.432 | -9.05 | -2.2751 | 0.0813 | 1.01705 | 0.99939 |
| 1 < headroom <= 5 % | 535 | -0.500 | -6.48 | -0.6710 | 0.5812 | 1.01340 | 0.98839 |
| headroom > 5 % | 2 | -0.106 | -0.92 | -0.1264 | 1.0000 | 1.00678 | 0.94638 |
| all views | 900 | -2.983 | -399.89 | -1.0984 | 0.4276 | 1.01486 | 0.99421 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 28 / 900 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 1853, 1861, 1864, 1866, 1874, 1877, 1882, 1885, 1895, 1903, 1908, 2861, 2865, 2866, 2869, 2895, 3852, 3887, 3892, 3903 (+8 more).

## Population (a) - ALL matched held-out views, no exclusion (n = 900)

| Metric | Value |
|---|---:|
| totalViews | 900 |
| etaPooled | -1.0984 |
| costRatio | 1.01486 |
| oracleCostRatio | 0.98647 |
| meanEta | -2.9833 |
| medianEta | -0.5107 |
| p10Eta | -4.9107 |
| p90Eta | 0.4737 |
| fractionNegativeEta | 70.56 % |
| regressionCount | 628 |
| regressionPct | 69.78 % |
| meanCostReductionPct | -0.9693 % |
| negativeHeadroomCount | 28 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 537)

| Metric | Value |
|---|---:|
| totalViews | 537 |
| etaPooled | -0.6548 |
| costRatio | 1.01333 |
| oracleCostRatio | 0.97965 |
| meanEta | -0.4984 |
| medianEta | -0.2476 |
| p10Eta | -1.8295 |
| p90Eta | 0.5290 |
| fractionNegativeEta | 65.18 % |
| regressionCount | 328 |
| regressionPct | 61.08 % |
| meanCostReductionPct | -0.7688 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 1909 | 107497.2031 | 107488.7969 | 110858.7969 | 8.406250 | -399.89 |
| 4962 | 5870.7998 | 5869.6001 | 5991.2002 | 1.199707 | -100.36 |
| 1922 | 103802.3984 | 103778.3984 | 105802.0000 | 24.000000 | -83.32 |
| 1906 | 95179.6016 | 95133.6016 | 98606.7969 | 46.000000 | -74.50 |
| 2854 | 43031.6016 | 43014.0000 | 44329.6016 | 17.601562 | -73.74 |
| 1888 | 107152.7969 | 107106.0000 | 110323.2031 | 46.796875 | -67.75 |
| 3906 | 12680.4004 | 12673.2002 | 13086.0000 | 7.200195 | -56.33 |
| 4888 | 6316.0000 | 6314.3999 | 6405.6001 | 1.600098 | -56.00 |
| 1869 | 99409.6016 | 99386.3984 | 100678.3984 | 23.203125 | -54.68 |
| 1927 | 96120.0000 | 96050.3984 | 99203.6016 | 69.601562 | -44.30 |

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

