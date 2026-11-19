# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=gbdt_offset cap_holdout seed=2024; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\playground\_output\129_hdc_offset_nonparametric\quick\02_predict\seed2024\gbdt_offset\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-0.789819` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.02021` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.974417` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.25` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-1.73566` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `1` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `60%` | `--` | INFO |
| **Mean Cost Reduction** | `-1.38699%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `19 / 30 (63.3333%)` | `<= 5.0%` | FAIL |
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
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\129_hdc_offset_nonparametric\quick\02_predict\seed2024\gbdt_offset\m2_predictions_cap_holdout.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\129_hdc_offset_nonparametric\quick\03_eval\gbdt_offset\seed2024_cap_holdout.md` |
| split name | gbdt_offset cap_holdout seed=2024 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| train views (best constant chosen on) | (none: in-sample constant) |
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
| **model predictions** | **1.01387** | 30 |
| oracle (per-view best cell) | 0.96695 | 30 |
| best_const_in_sample (reported only; chosen on the evaluated views) (X, t=0.32) | 0.99557 | 30 |
| random finite cell (seed 1337) | 1.02812 | 30 |
| SAH | 1.00000 | 30 |

**Warning: in-sample best constant (no training split given).** The constant baseline above was chosen on the evaluated views, which flatters it. Earlier reports used this same in-sample constant.

**Model vs best constant cell (in-sample):** WORSE by 1.8300 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 4 | 0.750 | 0.00 | n/a | n/a | 1.01835 | 1.01549 |
| 0 < headroom <= 0.5 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| 0.5 < headroom <= 1 % | 3 | -4.833 | -9.41 | -4.5286 | -1.1960 | 1.03218 | 1.00850 |
| 1 < headroom <= 5 % | 14 | -0.719 | -2.94 | -0.6324 | 0.6645 | 1.01745 | 0.98167 |
| headroom > 5 % | 9 | -0.114 | -0.84 | -0.0985 | 0.2575 | 1.00639 | 0.98330 |
| all views | 30 | -0.753 | -9.41 | -0.7898 | 0.4160 | 1.02021 | 0.98936 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 4 / 30 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 158, 235, 237, 238.

## Population (a) - ALL matched held-out views, no exclusion (n = 30)

| Metric | Value |
|---|---:|
| totalViews | 30 |
| etaPooled | -0.7898 |
| costRatio | 1.02021 |
| oracleCostRatio | 0.97442 |
| meanEta | -0.7532 |
| medianEta | -0.2500 |
| p10Eta | -1.7357 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 60.00 % |
| regressionCount | 19 |
| regressionPct | 63.33 % |
| meanCostReductionPct | -1.3870 % |
| negativeHeadroomCount | 1 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 23)

| Metric | Value |
|---|---:|
| totalViews | 23 |
| etaPooled | -0.4843 |
| costRatio | 1.01590 |
| oracleCostRatio | 0.96717 |
| meanEta | -0.4824 |
| medianEta | -0.2629 |
| p10Eta | -1.5532 |
| p90Eta | 0.1000 |
| fractionNegativeEta | 65.22 % |
| regressionCount | 15 |
| regressionPct | 65.22 % |
| meanCostReductionPct | -1.2434 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 158 | 624.8000 | 627.2000 | 650.4000 | -2.400024 | 0.00 |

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

