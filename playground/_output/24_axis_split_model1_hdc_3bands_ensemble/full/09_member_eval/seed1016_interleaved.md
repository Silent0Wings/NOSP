# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved seed=1016; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\full\08_member_export\seed1016\m2_predictions_interleaved.csv
**Exit Gate Status:** 🟢 PASS

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `0.861189` | `>= 0.85` | PASS |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `0.954301` | `< 1.0000` | PASS |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.946935` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `1` | `>= 0.80` | PASS |
| **P10 Worst-Decile Ratio (diagnostic)** | `0` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `1` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `5.66667%` | `--` | INFO |
| **Mean Cost Reduction** | `2.99641%` | `> 0.0%` | PASS |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `39 / 600 (6.5%)` | `<= 5.0%` | FAIL |

> **Verdict:** Meets or exceeds M2 Headroom Exit Gate (etaPooled >= 0.85 && costRatio < 1.0). Ready for engine runtime integration.


---

## Provenance (dataset-fingerprint-chain)

| Field | SHA-256 |
|---|---|
| evaluated dataset (computed) | `656ca362145a5e1bfef417d978562d8cf785deeb54349b1e1145811dcf8cab68` |
| checkpoint training dataset (CSV) | `656ca362145a5e1bfef417d978562d8cf785deeb54349b1e1145811dcf8cab68` |
| exporter evaluation dataset (CSV) | `656ca362145a5e1bfef417d978562d8cf785deeb54349b1e1145811dcf8cab68` |
| **fingerprint** | **MATCH** |

## Run Parameters

| Parameter | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\full\08_member_export\seed1016\m2_predictions_interleaved.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\full\09_member_eval\seed1016_interleaved.md` |
| split name | interleaved seed=1016 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 6000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 600 |
| unique matched held-out views | 600 |
| prediction rows evaluated (population a) | 600 |
| population b views | 243 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 600 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 243 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **0.97004** | 600 |
| oracle (per-view best cell) | 0.96630 | 600 |
| best constant cell (Y, t=0.48) | 1.00000 | 600 |
| random finite cell (seed 1337) | 1.20212 | 600 |
| SAH | 1.00000 | 600 |

**Model vs best constant cell:** BETTER by 2.9964 % of C_SAH. The model captures view-dependent headroom a fixed split cannot.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 158 | 0.867 | 0.00 | n/a | n/a | 1.00057 | 1.00000 |
| 0 < headroom <= 0.5 % | 129 | -0.017 | -29.00 | 0.1771 | 0.0000 | 0.99956 | 1.00000 |
| 0.5 < headroom <= 1 % | 70 | 0.185 | -8.70 | -0.5406 | 0.0000 | 1.00381 | 1.00000 |
| 1 < headroom <= 5 % | 136 | 0.594 | -2.25 | 0.2230 | 0.0000 | 0.99454 | 1.00000 |
| headroom > 5 % | 107 | 0.967 | -0.59 | 0.9802 | 0.0000 | 0.83045 | 1.00000 |
| all views | 600 | 0.553 | -29.00 | 0.8612 | 0.0000 | 0.95430 | 1.00000 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 158 / 600 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 325, 335, 345, 355, 415, 425, 485, 495, 505, 515, 575, 585, 645, 655, 665, 675, 685, 725, 735, 1285 (+138 more).

## Population (a) - ALL matched held-out views, no exclusion (n = 600)

| Metric | Value |
|---|---:|
| totalViews | 600 |
| etaPooled | 0.8612 |
| costRatio | 0.95430 |
| oracleCostRatio | 0.94693 |
| meanEta | 0.5534 |
| medianEta | 1.0000 |
| p10Eta | 0.0000 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 5.67 % |
| regressionCount | 39 |
| regressionPct | 6.50 % |
| meanCostReductionPct | 2.9964 % |
| requiredEta | 0.8500 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 243)

| Metric | Value |
|---|---:|
| totalViews | 243 |
| etaPooled | 0.8900 |
| costRatio | 0.91069 |
| oracleCostRatio | 0.89965 |
| meanEta | 0.7583 |
| medianEta | 1.0000 |
| p10Eta | 0.0000 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 5.76 % |
| regressionCount | 12 |
| regressionPct | 4.94 % |
| meanCostReductionPct | 7.3680 % |
| requiredEta | 0.8500 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 3745 | 11027.5996 | 11025.5996 | 11085.5996 | 2.000000 | -29.00 |
| 675 | 85100.3984 | 85100.3984 | 86202.3984 | 0.000000 | 0.00 |
| 725 | 88972.0000 | 88972.0000 | 88982.0000 | 0.000000 | 0.00 |
| 2325 | 33398.8008 | 33398.8008 | 33406.8008 | 0.000000 | 0.00 |
| 2725 | 33122.0000 | 33122.0000 | 33148.0000 | 0.000000 | 0.00 |
| 2735 | 31170.8008 | 31170.8008 | 32270.0000 | 0.000000 | 0.00 |
| 3695 | 10748.0000 | 10748.0000 | 10772.0000 | 0.000000 | 0.00 |
| 3725 | 11344.0000 | 11344.0000 | 11382.0000 | 0.000000 | 0.00 |
| 3755 | 11509.5996 | 11509.5996 | 11569.5996 | 0.000000 | 0.00 |
| 4605 | 5762.7998 | 5762.7998 | 5774.7998 | 0.000000 | 0.00 |

## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 600 |
| min | 0.0000 |
| P10 | 0.0000 |
| median | 0.5448 |
| mean | 3.3696 |
| P90 | 11.7463 |
| max | 27.5229 |
| count with headroom > 0 | 442 / 600 |
| count with headroom >= 1% | 243 / 600 |

## Notes and caveats

1. Gate metric: Pooled efficiency ratio etaPooled = sum(C_SAH - C_pred) / sum(C_SAH - C_opt) and costRatio = sum(C_pred) / sum(C_SAH) < 1.0. This aggregates total work across views, avoiding Cauchy-like distortion from thin denominators in per-view ratios.
2. Diagnostic per-view eta: Evaluated on population (b) (headroom >= 1.000%). Reported as median and P10 worst-decile rather than unclamped arithmetic mean.
3. Degenerate views: Views where C_SAH - C_opt <= 1e-6 have virtually zero headroom; a tiny prediction offset can create extreme per-view ratios (e.g. -84,000). The outlier table above logs these cases.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes costRatio = +inf. This run: 0 / 600 rows in population (a), 0 / 243 in population (b).

