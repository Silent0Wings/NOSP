# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved seed=2015; requiredEta=0.8500; predictions=C:\Users\Gica\Github_Clones\NOSP-\playground\_output\64_hdc_ensemble_fresh_seeds\full\08_member_export\seed2015\m2_predictions_interleaved.csv
**Exit Gate Status:** 🟢 PASS

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `0.858216` | `>= 0.85` | PASS |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `0.954458` | `< 1.0000` | PASS |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.946935` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `1` | `>= 0.80` | PASS |
| **P10 Worst-Decile Ratio (diagnostic)** | `0` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `1` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `7.5%` | `--` | INFO |
| **Mean Cost Reduction** | `2.95991%` | `> 0.0%` | PASS |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `70 / 600 (11.6667%)` | `<= 5.0%` | FAIL |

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
| predictions | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\64_hdc_ensemble_fresh_seeds\full\08_member_export\seed2015\m2_predictions_interleaved.csv` |
| report | `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\64_hdc_ensemble_fresh_seeds\full\09_member_eval\seed2015_interleaved.md` |
| split name | interleaved seed=2015 |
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
| **model predictions** | **0.97040** | 600 |
| oracle (per-view best cell) | 0.96630 | 600 |
| best constant cell (Y, t=0.48) | 1.00000 | 600 |
| random finite cell (seed 1337) | 1.20212 | 600 |
| SAH | 1.00000 | 600 |

**Model vs best constant cell:** BETTER by 2.9599 % of C_SAH. The model captures view-dependent headroom a fixed split cannot.

## eta conditioning (eta-gate-conditioning)

Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the no-learning reference.

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 158 | 0.677 | 0.00 | n/a | n/a | 1.00051 | 1.00000 |
| 0 < headroom <= 0.5 % | 129 | -0.514 | -39.00 | -0.3621 | 0.0000 | 1.00090 | 1.00000 |
| 0.5 < headroom <= 1 % | 70 | 0.069 | -8.44 | -0.3193 | 0.0000 | 1.00225 | 1.00000 |
| 1 < headroom <= 5 % | 136 | 0.629 | -3.71 | 0.2548 | 0.0000 | 0.99376 | 1.00000 |
| headroom > 5 % | 107 | 0.951 | -1.43 | 0.9734 | 0.0000 | 0.83163 | 1.00000 |
| all views | 600 | 0.388 | -39.00 | 0.8582 | 0.0000 | 0.95446 | 1.00000 |

Flat-view guard: relative tolerance 0 (legacy absolute 1e-6); 158 / 600 population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0). View ids: 325, 335, 345, 355, 415, 425, 485, 495, 505, 515, 575, 585, 645, 655, 665, 675, 685, 725, 735, 1285 (+138 more).

## Population (a) - ALL matched held-out views, no exclusion (n = 600)

| Metric | Value |
|---|---:|
| totalViews | 600 |
| etaPooled | 0.8582 |
| costRatio | 0.95446 |
| oracleCostRatio | 0.94693 |
| meanEta | 0.3880 |
| medianEta | 1.0000 |
| p10Eta | 0.0000 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 7.50 % |
| regressionCount | 70 |
| regressionPct | 11.67 % |
| meanCostReductionPct | 2.9599 % |
| requiredEta | 0.8500 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 243)

| Metric | Value |
|---|---:|
| totalViews | 243 |
| etaPooled | 0.8877 |
| costRatio | 0.91092 |
| oracleCostRatio | 0.89965 |
| meanEta | 0.7709 |
| medianEta | 1.0000 |
| p10Eta | 0.0000 |
| p90Eta | 1.0000 |
| fractionNegativeEta | 5.35 % |
| regressionCount | 10 |
| regressionPct | 4.12 % |
| meanCostReductionPct | 7.3699 % |
| requiredEta | 0.8500 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 3745 | 11027.5996 | 11025.5996 | 11105.5996 | 2.000000 | -39.00 |
| 1255 | 76123.2031 | 75881.2031 | 79658.3984 | 242.000000 | -14.61 |
| 3735 | 10276.7998 | 10254.7998 | 10552.0000 | 22.000000 | -12.51 |
| 355 | 82507.6016 | 82507.6016 | 83381.6016 | 0.000000 | 0.00 |
| 1285 | 76478.3984 | 76478.3984 | 76506.3984 | 0.000000 | 0.00 |
| 2325 | 33398.8008 | 33398.8008 | 33406.8008 | 0.000000 | 0.00 |
| 2335 | 30456.4004 | 30456.4004 | 30522.4004 | 0.000000 | 0.00 |
| 2345 | 29864.0000 | 29864.0000 | 29950.0000 | 0.000000 | 0.00 |
| 2355 | 32375.5996 | 32375.5996 | 32503.5996 | 0.000000 | 0.00 |
| 2365 | 31482.8008 | 31482.8008 | 31566.8008 | 0.000000 | 0.00 |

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

