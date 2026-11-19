# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=gbdt_offset interleaved seed=2024; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\playground\_output\129_hdc_offset_nonparametric\full\02_predict\seed2024\gbdt_offset\m2_predictions_interleaved.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-inf` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `inf` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.946935` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `0.620614` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-0.308253` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `1` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `11.6118%` | `--` | INFO |
| **Mean Cost Reduction** | `-inf%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `143 / 600 (23.8333%)` | `<= 5.0%` | FAIL |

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
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\129_hdc_offset_nonparametric\full\02_predict\seed2024\gbdt_offset\m2_predictions_interleaved.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\129_hdc_offset_nonparametric\full\03_eval\gbdt_offset\seed2024_interleaved.md` |
| split name | gbdt_offset interleaved seed=2024 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| train views (best constant chosen on) | (none: in-sample constant) |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 6000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 600 |
| unique matched held-out views | 600 |
| prediction rows evaluated (population a) | 600 |
| population b views | 243 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 23 / 600 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 20 / 243 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **0.97860** | 577 (+23 on rejected cells) |
| oracle (per-view best cell) | 0.96630 | 600 |
| best_const_in_sample (reported only; chosen on the evaluated views) (Y, t=0.48) | 1.00000 | 600 |
| random finite cell (seed 1337) | 1.20212 | 600 |
| SAH | 1.00000 | 600 |

**Warning: in-sample best constant (no training split given).** The constant baseline above was chosen on the evaluated views, which flatters it. Earlier reports used this same in-sample constant.

**Model vs best constant cell (in-sample):** BETTER by 2.1399 % of C_SAH. The model captures view-dependent headroom a fixed split cannot.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 158 | 0.506 | 0.00 | n/a | n/a | 1.00234 | 1.00000 |
| 0 < headroom <= 0.5 % | 128 | -2.885 | -201.62 | -1.7328 | 0.0000 | 1.00430 | 1.00000 |
| 0.5 < headroom <= 1 % | 68 | 0.137 | -5.81 | 0.0353 | 0.0000 | 0.99975 | 1.00000 |
| 1 < headroom <= 5 % | 123 | 0.408 | -4.51 | 0.1394 | 0.0000 | 0.99659 | 1.00000 |
| headroom > 5 % | 100 | 0.775 | -1.43 | 0.7585 | 0.0000 | 0.87091 | 1.00000 |
| all views | 577 | -0.264 | -201.62 | 0.6423 | 0.0000 | 0.96716 | 1.00000 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 158 / 600 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 325, 335, 345, 355, 415, 425, 485, 495, 505, 515, 575, 585, 645, 655, 665, 675, 685, 725, 735, 1285 (+138 more).

## Population (a) - ALL matched held-out views, no exclusion (n = 600)

| Metric | Value |
|---|---:|
| totalViews | 600 |
| etaPooled | -inf |
| costRatio | inf |
| oracleCostRatio | 0.94693 |
| meanEta | -0.2638 |
| medianEta | 0.6206 |
| p10Eta | -0.3083 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 11.61 % |
| regressionCount | 143 |
| regressionPct | 23.83 % |
| meanCostReductionPct | -inf % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 243)

| Metric | Value |
|---|---:|
| totalViews | 243 |
| etaPooled | -inf |
| costRatio | inf |
| oracleCostRatio | 0.89965 |
| meanEta | 0.5726 |
| medianEta | 0.7125 |
| p10Eta | 0.0000 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 9.42 % |
| regressionCount | 41 |
| regressionPct | 16.87 % |
| meanCostReductionPct | -inf % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 1315 | 71629.2031 | 71609.2031 | 75661.6016 | 20.000000 | -201.62 |
| 1275 | 72643.6016 | 72511.6016 | 76277.2031 | 132.000000 | -27.53 |
| 4705 | 5803.2002 | 5801.2002 | 5853.2002 | 2.000000 | -25.00 |
| 2745 | 32353.2012 | 32339.2012 | 32623.2012 | 14.000000 | -19.29 |
| 2305 | 30247.2012 | 30181.2012 | 31398.8008 | 66.000000 | -17.45 |
| 3325 | 11413.2002 | 11395.2002 | 11705.2002 | 18.000000 | -16.22 |
| 1305 | 75362.3984 | 75074.3984 | 79631.6016 | 288.000000 | -14.82 |
| 1295 | 72775.6016 | 72675.6016 | 74221.6016 | 100.000000 | -14.46 |
| 3735 | 10276.7998 | 10254.7998 | 10552.0000 | 22.000000 | -12.51 |
| 1325 | 72292.3984 | 72292.3984 | 72376.3984 | 0.000000 | 0.00 |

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
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes costRatio = +inf. This run: 23 / 600 rows in population (a), 20 / 243 in population (b).

