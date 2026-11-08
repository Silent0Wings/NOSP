# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=cap_holdout seed=2004; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\playground\_output\64_hdc_ensemble_fresh_seeds\quick\08_member_export\seed2004\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-1.4385` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.0368` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.974417` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.396826` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-5.38404` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `1` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `63.3333%` | `--` | INFO |
| **Mean Cost Reduction** | `-1.99039%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `20 / 30 (66.6667%)` | `<= 5.0%` | FAIL |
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
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\64_hdc_ensemble_fresh_seeds\quick\08_member_export\seed2004\m2_predictions_cap_holdout.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\64_hdc_ensemble_fresh_seeds\quick\09_member_eval\seed2004_cap_holdout.md` |
| split name | cap_holdout seed=2004 |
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
| **model predictions** | **1.01990** | 30 |
| oracle (per-view best cell) | 0.96695 | 30 |
| best constant cell (X, t=0.32) | 0.99557 | 30 |
| random finite cell (seed 1337) | 1.02812 | 30 |
| SAH | 1.00000 | 30 |

**Model vs best constant cell:** WORSE by 2.4334 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 4 | 0.750 | 0.00 | n/a | n/a | 1.02896 | 1.01549 |
| 0 < headroom <= 0.5 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| 0.5 < headroom <= 1 % | 3 | -7.467 | -9.41 | -7.4163 | -1.1960 | 1.05271 | 1.00850 |
| 1 < headroom <= 5 % | 14 | -1.263 | -6.23 | -1.2991 | 0.6645 | 1.03584 | 0.98167 |
| headroom > 5 % | 9 | -0.130 | -1.40 | -0.0411 | 0.2575 | 1.00267 | 0.98330 |
| all views | 30 | -1.275 | -9.41 | -1.4385 | 0.4160 | 1.03680 | 0.98936 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 4 / 30 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 158, 235, 237, 238.

## Population (a) - ALL matched held-out views, no exclusion (n = 30)

| Metric | Value |
|---|---:|
| totalViews | 30 |
| etaPooled | -1.4385 |
| costRatio | 1.03680 |
| oracleCostRatio | 0.97442 |
| meanEta | -1.2751 |
| medianEta | -0.3968 |
| p10Eta | -5.3840 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 63.33 % |
| regressionCount | 20 |
| regressionPct | 66.67 % |
| meanCostReductionPct | -1.9904 % |
| negativeHeadroomCount | 1 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 23)

| Metric | Value |
|---|---:|
| totalViews | 23 |
| etaPooled | -0.9500 |
| costRatio | 1.03118 |
| oracleCostRatio | 0.96717 |
| meanEta | -0.8196 |
| medianEta | -0.3992 |
| p10Eta | -2.0000 |
| p90Eta | 0.5362 |
| fractionNegativeEta | 69.57 % |
| regressionCount | 16 |
| regressionPct | 69.57 % |
| meanCostReductionPct | -1.6276 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 158 | 624.8000 | 627.2000 | 665.2000 | -2.400024 | 0.00 |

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

