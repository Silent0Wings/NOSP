# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=cap_holdout seed=1001; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\full\08_member_export\seed1001\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `0.820447` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `0.875341` | `< 1.0000` | PASS |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.848059` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `1` | `>= 0.80` | PASS |
| **P10 Worst-Decile Ratio (diagnostic)** | `0.571429` | `>= 0.50` | PASS |
| **P90 Best-Decile Ratio (diagnostic)** | `1` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `2.88889%` | `--` | INFO |
| **Mean Cost Reduction** | `8.49917%` | `> 0.0%` | PASS |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `23 / 900 (2.55556%)` | `<= 5.0%` | PASS |

> **Verdict:** Fails M2 Headroom Exit Gate (etaPooled >= 0.85 && costRatio < 1.0). Hyperparameter retuning required.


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
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\full\08_member_export\seed1001\m2_predictions_cap_holdout.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\full\09_member_eval\seed1001_cap_holdout.md` |
| split name | cap_holdout seed=1001 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 6000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 900 |
| unique matched held-out views | 900 |
| prediction rows evaluated (population a) | 900 |
| population b views | 804 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 900 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 804 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **0.91501** | 900 |
| oracle (per-view best cell) | 0.90321 | 900 |
| best constant cell (Y, t=0.94) | 0.90658 | 900 |
| random finite cell (seed 1337) | 1.20483 | 900 |
| SAH | 1.00000 | 900 |

**Model vs best constant cell:** WORSE by 0.8424 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| 0 < headroom <= 0.5 % | 6 | 1.000 | 1.00 | 1.0000 | 1.0000 | 0.99609 | 0.99609 |
| 0.5 < headroom <= 1 % | 90 | 0.740 | -0.73 | 0.7027 | 0.9911 | 0.99490 | 0.99281 |
| 1 < headroom <= 5 % | 280 | 0.865 | -2.66 | 0.4906 | -0.1817 | 0.98247 | 1.00649 |
| headroom > 5 % | 524 | 0.911 | -1.00 | 0.8318 | 0.9827 | 0.85557 | 0.82937 |
| all views | 900 | 0.880 | -2.66 | 0.8204 | 0.9442 | 0.87534 | 0.85654 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 0 / 900 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0).

## Population (a) - ALL matched held-out views, no exclusion (n = 900)

| Metric | Value |
|---|---:|
| totalViews | 900 |
| etaPooled | 0.8204 |
| costRatio | 0.87534 |
| oracleCostRatio | 0.84806 |
| meanEta | 0.8801 |
| medianEta | 1.0000 |
| p10Eta | 0.5714 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 2.89 % |
| regressionCount | 23 |
| regressionPct | 2.56 % |
| meanCostReductionPct | 8.4992 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio < 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 804)

| Metric | Value |
|---|---:|
| totalViews | 804 |
| etaPooled | 0.8205 |
| costRatio | 0.87371 |
| oracleCostRatio | 0.84608 |
| meanEta | 0.8949 |
| medianEta | 1.0000 |
| p10Eta | 0.6667 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 1.99 % |
| regressionCount | 16 |
| regressionPct | 1.99 % |
| meanCostReductionPct | 9.4541 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio < 1.0) |


## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 900 |
| min | 0.3544 |
| P10 | 0.9528 |
| median | 6.5180 |
| mean | 9.6794 |
| P90 | 25.7775 |
| max | 27.5229 |
| count with headroom > 0 | 900 / 900 |
| count with headroom >= 1% | 804 / 900 |

## Notes and caveats

1. Gate metric: Pooled efficiency ratio etaPooled = sum(C_SAH - C_pred) / sum(C_SAH - C_opt) and costRatio = sum(C_pred) / sum(C_SAH) < 1.0. This aggregates total work across views, avoiding Cauchy-like distortion from thin denominators in per-view ratios.
2. Diagnostic per-view eta: Evaluated on population (b) (headroom >= 1.000%). Reported as median and P10 worst-decile rather than unclamped arithmetic mean.
3. Degenerate views: Views where C_SAH - C_opt <= 1e-6 have virtually zero headroom; a tiny prediction offset can create extreme per-view ratios (e.g. -84,000). The outlier table above logs these cases.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes costRatio = +inf. This run: 0 / 900 rows in population (a), 0 / 804 in population (b).

