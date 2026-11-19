# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved seed=1004; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\full\08_member_export\seed1004\m2_predictions_interleaved.csv
**Exit Gate Status:** 🟢 PASS

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `0.874888` | `>= 0.85` | PASS |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `0.953574` | `< 1.0000` | PASS |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.946935` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `1` | `>= 0.80` | PASS |
| **P10 Worst-Decile Ratio (diagnostic)** | `0` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `1` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `6.16667%` | `--` | INFO |
| **Mean Cost Reduction** | `3.02261%` | `> 0.0%` | PASS |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `36 / 600 (6%)` | `<= 5.0%` | FAIL |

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
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\full\08_member_export\seed1004\m2_predictions_interleaved.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\full\09_member_eval\seed1004_interleaved.md` |
| split name | interleaved seed=1004 |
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
| **model predictions** | **0.96977** | 600 |
| oracle (per-view best cell) | 0.96630 | 600 |
| best constant cell (Y, t=0.48) | 1.00000 | 600 |
| random finite cell (seed 1337) | 1.20212 | 600 |
| SAH | 1.00000 | 600 |

**Model vs best constant cell:** BETTER by 3.0226 % of C_SAH. The model captures view-dependent headroom a fixed split cannot.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 158 | 0.886 | 0.00 | n/a | n/a | 1.00021 | 1.00000 |
| 0 < headroom <= 0.5 % | 129 | 0.215 | -9.00 | 0.2644 | 0.0000 | 0.99934 | 1.00000 |
| 0.5 < headroom <= 1 % | 70 | 0.474 | -3.95 | 0.3692 | 0.0000 | 0.99739 | 1.00000 |
| 1 < headroom <= 5 % | 136 | 0.571 | -2.67 | 0.2161 | 0.0000 | 0.99471 | 1.00000 |
| headroom > 5 % | 107 | 0.965 | -0.59 | 0.9792 | 0.0000 | 0.83063 | 1.00000 |
| all views | 600 | 0.636 | -9.00 | 0.8749 | 0.0000 | 0.95357 | 1.00000 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 158 / 600 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 325, 335, 345, 355, 415, 425, 485, 495, 505, 515, 575, 585, 645, 655, 665, 675, 685, 725, 735, 1285 (+138 more).

## Population (a) - ALL matched held-out views, no exclusion (n = 600)

| Metric | Value |
|---|---:|
| totalViews | 600 |
| etaPooled | 0.8749 |
| costRatio | 0.95357 |
| oracleCostRatio | 0.94693 |
| meanEta | 0.6365 |
| medianEta | 1.0000 |
| p10Eta | 0.0000 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 6.17 % |
| regressionCount | 36 |
| regressionPct | 6.00 % |
| meanCostReductionPct | 3.0226 % |
| requiredEta | 0.8500 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 243)

| Metric | Value |
|---|---:|
| totalViews | 243 |
| etaPooled | 0.8882 |
| costRatio | 0.91087 |
| oracleCostRatio | 0.89965 |
| meanEta | 0.7447 |
| medianEta | 1.0000 |
| p10Eta | 0.0000 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 7.82 % |
| regressionCount | 16 |
| regressionPct | 6.58 % |
| meanCostReductionPct | 7.3472 % |
| requiredEta | 0.8500 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 685 | 86546.3984 | 86546.3984 | 86862.3984 | 0.000000 | 0.00 |
| 725 | 88972.0000 | 88972.0000 | 88982.0000 | 0.000000 | 0.00 |
| 1285 | 76478.3984 | 76478.3984 | 76506.3984 | 0.000000 | 0.00 |
| 2695 | 30711.5996 | 30711.5996 | 30769.5996 | 0.000000 | 0.00 |
| 2705 | 30721.5996 | 30721.5996 | 30759.5996 | 0.000000 | 0.00 |
| 2715 | 33642.8008 | 33642.8008 | 33664.8008 | 0.000000 | 0.00 |
| 2725 | 33122.0000 | 33122.0000 | 33148.0000 | 0.000000 | 0.00 |
| 2735 | 31170.8008 | 31170.8008 | 31208.8008 | 0.000000 | 0.00 |
| 3755 | 11509.5996 | 11509.5996 | 11806.0000 | 0.000000 | 0.00 |
| 4695 | 5784.0000 | 5784.0000 | 5792.0000 | 0.000000 | 0.00 |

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

