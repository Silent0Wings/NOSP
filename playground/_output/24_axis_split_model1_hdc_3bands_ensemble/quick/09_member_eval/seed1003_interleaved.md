# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved seed=1003; requiredEta=0.8500; predictions=C:\Users\silent\Github\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\quick\08_member_export\seed1003\m2_predictions_interleaved.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-0.170544` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.00577` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.966195` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `0` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-0.722657` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `1` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `50%` | `--` | INFO |
| **Mean Cost Reduction** | `-0.40014%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `12 / 24 (50%)` | `<= 5.0%` | FAIL |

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
| predictions | `C:\Users\silent\Github\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\quick\08_member_export\seed1003\m2_predictions_interleaved.csv` |
| report | `C:\Users\silent\Github\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\quick\09_member_eval\seed1003_interleaved.md` |
| split name | interleaved seed=1003 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 240 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 24 |
| unique matched held-out views | 24 |
| prediction rows evaluated (population a) | 24 |
| population b views | 19 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 24 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 19 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **1.00400** | 24 |
| oracle (per-view best cell) | 0.95460 | 24 |
| best constant cell (X, t=0.32) | 0.99524 | 24 |
| random finite cell (seed 1337) | 1.02159 | 24 |
| SAH | 1.00000 | 24 |

**Model vs best constant cell:** WORSE by 0.8758 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 4 | 0.750 | 0.00 | n/a | n/a | 1.00194 | 1.00969 |
| 0 < headroom <= 0.5 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| 0.5 < headroom <= 1 % | 1 | -5.974 | -5.97 | -5.9743 | -2.4382 | 1.04500 | 1.01836 |
| 1 < headroom <= 5 % | 9 | -0.292 | -3.06 | -0.0362 | -0.2764 | 1.00109 | 1.00831 |
| headroom > 5 % | 10 | -0.023 | -0.58 | 0.0560 | 0.4168 | 0.99652 | 0.97409 |
| all views | 24 | -0.243 | -5.97 | -0.1705 | -0.0633 | 1.00577 | 1.00214 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 4 / 24 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 205, 215, 225, 235.

## Population (a) - ALL matched held-out views, no exclusion (n = 24)

| Metric | Value |
|---|---:|
| totalViews | 24 |
| etaPooled | -0.1705 |
| costRatio | 1.00577 |
| oracleCostRatio | 0.96620 |
| meanEta | -0.2432 |
| medianEta | 0.0000 |
| p10Eta | -0.7227 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 50.00 % |
| regressionCount | 12 |
| regressionPct | 50.00 % |
| meanCostReductionPct | -0.4001 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 19)

| Metric | Value |
|---|---:|
| totalViews | 19 |
| etaPooled | 0.0020 |
| costRatio | 0.99992 |
| oracleCostRatio | 0.96174 |
| meanEta | -0.1506 |
| medianEta | -0.0129 |
| p10Eta | -0.7227 |
| p90Eta | 0.6960 |
| fractionNegativeEta | 57.89 % |
| regressionCount | 10 |
| regressionPct | 52.63 % |
| meanCostReductionPct | -0.2281 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio < 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 205 | 260.0000 | 260.0000 | 262.0000 | 0.000000 | 0.00 |

## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 24 |
| min | 0.0000 |
| P10 | 0.0000 |
| median | 4.3842 |
| mean | 4.5399 |
| P90 | 10.5108 |
| max | 11.9304 |
| count with headroom > 0 | 20 / 24 |
| count with headroom >= 1% | 19 / 24 |

## Notes and caveats

1. Gate metric: Pooled efficiency ratio etaPooled = sum(C_SAH - C_pred) / sum(C_SAH - C_opt) and costRatio = sum(C_pred) / sum(C_SAH) < 1.0. This aggregates total work across views, avoiding Cauchy-like distortion from thin denominators in per-view ratios.
2. Diagnostic per-view eta: Evaluated on population (b) (headroom >= 1.000%). Reported as median and P10 worst-decile rather than unclamped arithmetic mean.
3. Degenerate views: Views where C_SAH - C_opt <= 1e-6 have virtually zero headroom; a tiny prediction offset can create extreme per-view ratios (e.g. -84,000). The outlier table above logs these cases.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes costRatio = +inf. This run: 0 / 24 rows in population (a), 0 / 19 in population (b).

