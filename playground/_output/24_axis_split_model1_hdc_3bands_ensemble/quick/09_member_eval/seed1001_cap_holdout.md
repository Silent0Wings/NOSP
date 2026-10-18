# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=cap_holdout seed=1001; requiredEta=0.8500; predictions=C:\Users\silent\Github\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\quick\08_member_export\seed1001\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-0.374117` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.00957` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.974417` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.0817614` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-1.65672` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `1` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `53.3333%` | `--` | INFO |
| **Mean Cost Reduction** | `-1.72858%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `17 / 30 (56.6667%)` | `<= 5.0%` | FAIL |
| **Negative Headroom Count (C_SAH < C_opt)** | `1 / 30` | `0` | WARN |

> **Verdict:** Fails M2 Headroom Exit Gate (etaPooled >= 0.85 && costRatio < 1.0). Hyperparameter retuning required.


---

## Provenance (dataset-fingerprint-chain)

| Field | SHA-256 |
|---|---|
| evaluated dataset (computed) | `5b7960966ec3c3136bec78d04c87f326ad88cbfc8b07f9f05950770d8cd4ce1d` |
| checkpoint training dataset (CSV) | `5b7960966ec3c3136bec78d04c87f326ad88cbfc8b07f9f05950770d8cd4ce1d` |
| exporter evaluation dataset (CSV) | `5b7960966ec3c3136bec78d04c87f326ad88cbfc8b07f9f05950770d8cd4ce1d` |
| **fingerprint** | **MATCH** |

## Run Parameters

| Parameter | Value |
|---|---|
| dataset | `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| predictions | `C:\Users\silent\Github\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\quick\08_member_export\seed1001\m2_predictions_cap_holdout.csv` |
| report | `C:\Users\silent\Github\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\quick\09_member_eval\seed1001_cap_holdout.md` |
| split name | cap_holdout seed=1001 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 240 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 30 |
| unique matched held-out views | 30 |
| prediction rows evaluated (population a) | 30 |
| population b views | 23 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 30 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 23 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **1.01729** | 30 |
| oracle (per-view best cell) | 0.96695 | 30 |
| best constant cell (X, t=0.32) | 0.99557 | 30 |
| random finite cell (seed 1337) | 1.02812 | 30 |
| SAH | 1.00000 | 30 |

**Model vs best constant cell:** WORSE by 2.1716 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 4 | 0.750 | 0.00 | n/a | n/a | 1.01348 | 1.01549 |
| 0 < headroom <= 0.5 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| 0.5 < headroom <= 1 % | 3 | -0.686 | -3.17 | -0.6476 | -1.1960 | 1.00460 | 1.00850 |
| 1 < headroom <= 5 % | 14 | -0.579 | -4.01 | -0.3278 | 0.6645 | 1.00905 | 0.98167 |
| headroom > 5 % | 9 | -0.503 | -1.66 | -0.3865 | 0.2575 | 1.02508 | 0.98330 |
| all views | 30 | -0.390 | -4.01 | -0.3741 | 0.4160 | 1.00957 | 0.98936 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 4 / 30 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 158, 235, 237, 238.

## Population (a) - ALL matched held-out views, no exclusion (n = 30)

| Metric | Value |
|---|---:|
| totalViews | 30 |
| etaPooled | -0.3741 |
| costRatio | 1.00957 |
| oracleCostRatio | 0.97442 |
| meanEta | -0.3898 |
| medianEta | -0.0818 |
| p10Eta | -1.6567 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 53.33 % |
| regressionCount | 17 |
| regressionPct | 56.67 % |
| meanCostReductionPct | -1.7286 % |
| negativeHeadroomCount | 1 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 23)

| Metric | Value |
|---|---:|
| totalViews | 23 |
| etaPooled | -0.3441 |
| costRatio | 1.01130 |
| oracleCostRatio | 0.96717 |
| meanEta | -0.5493 |
| medianEta | -0.2188 |
| p10Eta | -1.6567 |
| p90Eta | 0.2809 |
| fractionNegativeEta | 65.22 % |
| regressionCount | 15 |
| regressionPct | 65.22 % |
| meanCostReductionPct | -2.0128 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 158 | 624.8000 | 627.2000 | 643.6000 | -2.400024 | 0.00 |

## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 30 |
| min | -0.3841 |
| P10 | 0.0000 |
| median | 3.1477 |
| mean | 3.3054 |
| P90 | 6.5146 |
| max | 7.9167 |
| count with headroom > 0 | 26 / 30 |
| count with headroom >= 1% | 23 / 30 |

## Notes and caveats

1. Gate metric: Pooled efficiency ratio etaPooled = sum(C_SAH - C_pred) / sum(C_SAH - C_opt) and costRatio = sum(C_pred) / sum(C_SAH) < 1.0. This aggregates total work across views, avoiding Cauchy-like distortion from thin denominators in per-view ratios.
2. Diagnostic per-view eta: Evaluated on population (b) (headroom >= 1.000%). Reported as median and P10 worst-decile rather than unclamped arithmetic mean.
3. Degenerate views: Views where C_SAH - C_opt <= 1e-6 have virtually zero headroom; a tiny prediction offset can create extreme per-view ratios (e.g. -84,000). The outlier table above logs these cases.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes costRatio = +inf. This run: 0 / 30 rows in population (a), 0 / 23 in population (b).
5. Negative headroom: 1 views have C_SAH < C_opt in the raw dataset.

