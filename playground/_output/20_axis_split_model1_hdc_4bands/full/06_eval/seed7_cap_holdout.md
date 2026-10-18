# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=cap_holdout seed=7; requiredEta=0.8500; predictions=C:\Users\silent\Github\NOSP-\playground\_output\20_axis_split_model1_hdc_4bands\full\04_export\seed7\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `0.49358` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `0.925005` | `< 1.0000` | PASS |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.848059` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `1` | `>= 0.80` | PASS |
| **P10 Worst-Decile Ratio (diagnostic)** | `0.012458` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `1` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `6.11111%` | `--` | INFO |
| **Mean Cost Reduction** | `6.15322%` | `> 0.0%` | PASS |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `50 / 900 (5.55556%)` | `<= 5.0%` | FAIL |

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
| dataset | `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| predictions | `C:\Users\silent\Github\NOSP-\playground\_output\20_axis_split_model1_hdc_4bands\full\04_export\seed7\m2_predictions_cap_holdout.csv` |
| report | `C:\Users\silent\Github\NOSP-\playground\_output\20_axis_split_model1_hdc_4bands\full\06_eval\seed7_cap_holdout.md` |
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
| population b views | 804 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 900 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 804 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **0.93847** | 900 |
| oracle (per-view best cell) | 0.90321 | 900 |
| best constant cell (Y, t=0.94) | 0.90658 | 900 |
| random finite cell (seed 1337) | 1.20483 | 900 |
| SAH | 1.00000 | 900 |

**Model vs best constant cell:** WORSE by 3.1884 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| 0 < headroom <= 0.5 % | 6 | 1.000 | 1.00 | 1.0000 | 1.0000 | 0.99609 | 0.99609 |
| 0.5 < headroom <= 1 % | 90 | 0.804 | -0.20 | 0.7854 | 0.9911 | 0.99430 | 0.99281 |
| 1 < headroom <= 5 % | 280 | 0.786 | -2.16 | 0.3710 | -0.1817 | 0.98675 | 1.00649 |
| headroom > 5 % | 524 | 0.681 | -1.44 | 0.4976 | 0.9827 | 0.91361 | 0.82937 |
| all views | 900 | 0.728 | -2.16 | 0.4936 | 0.9442 | 0.92500 | 0.85654 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 0 / 900 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0).

## Population (a) - ALL matched held-out views, no exclusion (n = 900)

| Metric | Value |
|---|---:|
| totalViews | 900 |
| etaPooled | 0.4936 |
| costRatio | 0.92500 |
| oracleCostRatio | 0.84806 |
| meanEta | 0.7279 |
| medianEta | 1.0000 |
| p10Eta | 0.0125 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 6.11 % |
| regressionCount | 50 |
| regressionPct | 5.56 % |
| meanCostReductionPct | 6.1532 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio < 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 804)

| Metric | Value |
|---|---:|
| totalViews | 804 |
| etaPooled | 0.4934 |
| costRatio | 0.92406 |
| oracleCostRatio | 0.84608 |
| meanEta | 0.7173 |
| medianEta | 1.0000 |
| p10Eta | 0.0078 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 6.34 % |
| regressionCount | 48 |
| regressionPct | 5.97 % |
| meanCostReductionPct | 6.8213 % |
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

