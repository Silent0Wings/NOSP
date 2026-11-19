# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=gbdt_offset cap_holdout seed=2024; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\playground\_output\129_hdc_offset_nonparametric\full\02_predict\seed2024\gbdt_offset\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-inf` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `inf` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.848059` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `0.473684` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `0` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `1` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `9.73725%` | `--` | INFO |
| **Mean Cost Reduction** | `-inf%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `305 / 900 (33.8889%)` | `<= 5.0%` | FAIL |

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
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\129_hdc_offset_nonparametric\full\02_predict\seed2024\gbdt_offset\m2_predictions_cap_holdout.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\129_hdc_offset_nonparametric\full\03_eval\gbdt_offset\seed2024_cap_holdout.md` |
| split name | gbdt_offset cap_holdout seed=2024 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| train views (best constant chosen on) | (none: in-sample constant) |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 6000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 900 |
| unique matched held-out views | 900 |
| prediction rows evaluated (population a) | 900 |
| population b views | 804 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 253 / 900 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 222 / 804 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **0.96372** | 647 (+253 on rejected cells) |
| oracle (per-view best cell) | 0.90321 | 900 |
| best_const_in_sample (reported only; chosen on the evaluated views) (Y, t=0.94) | 0.90658 | 900 |
| random finite cell (seed 1337) | 1.20483 | 900 |
| SAH | 1.00000 | 900 |

**Warning: in-sample best constant (no training split given).** The constant baseline above was chosen on the evaluated views, which flatters it. Earlier reports used this same in-sample constant.

**Model vs best constant cell (in-sample):** WORSE by 5.7136 % of C_SAH. A pose-independent split does at least as well as the model.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| 0 < headroom <= 0.5 % | 6 | 0.810 | 0.67 | 0.8113 | 1.0000 | 0.99683 | 0.99609 |
| 0.5 < headroom <= 1 % | 59 | 0.580 | -0.25 | 0.5747 | 0.9904 | 0.99596 | 0.99304 |
| 1 < headroom <= 5 % | 174 | 0.595 | -0.88 | 0.4902 | -0.3116 | 0.98187 | 1.01152 |
| headroom > 5 % | 408 | 0.342 | -0.89 | 0.2871 | 0.9799 | 0.95065 | 0.83154 |
| all views | 647 | 0.436 | -0.89 | 0.2943 | 0.9350 | 0.95556 | 0.85879 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 0 / 900 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0).

## Population (a) - ALL matched held-out views, no exclusion (n = 900)

| Metric | Value |
|---|---:|
| totalViews | 900 |
| etaPooled | -inf |
| costRatio | inf |
| oracleCostRatio | 0.84806 |
| meanEta | 0.4358 |
| medianEta | 0.4737 |
| p10Eta | 0.0000 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 9.74 % |
| regressionCount | 305 |
| regressionPct | 33.89 % |
| meanCostReductionPct | -inf % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 804)

| Metric | Value |
|---|---:|
| totalViews | 804 |
| etaPooled | -inf |
| costRatio | inf |
| oracleCostRatio | 0.84608 |
| meanEta | 0.4174 |
| medianEta | 0.4167 |
| p10Eta | -0.0007 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 10.14 % |
| regressionCount | 272 |
| regressionPct | 33.83 % |
| meanCostReductionPct | -inf % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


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
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes costRatio = +inf. This run: 253 / 900 rows in population (a), 222 / 804 in population (b).

