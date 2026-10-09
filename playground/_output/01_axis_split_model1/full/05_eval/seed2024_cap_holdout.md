# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=cap_holdout seed=2024; requiredEta=0.8500; predictions=C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed2024\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Pooled Efficiency Ratio (etaPooled)** | `-0.876859` | `>= 0.85` | FAIL |
| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `1.01186` | `< 1.0000` | FAIL |
| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `0.986469` | `--` | INFO |
| **Median Efficiency Ratio (diagnostic)** | `-0.34641` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio (diagnostic)** | `-4.17736` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio (diagnostic)** | `0.446927` | `--` | INFO |
| **Negative eta Views Fraction (diagnostic)** | `68.8889%` | `--` | INFO |
| **Mean Cost Reduction** | `-0.785882%` | `> 0.0%` | FAIL |
| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `598 / 900 (66.4444%)` | `<= 5.0%` | FAIL |
| **Negative Headroom Count (C_SAH < C_opt)** | `28 / 900` | `0` | WARN |

> **Verdict:** Fails M2 Headroom Exit Gate (etaPooled >= 0.85 && costRatio < 1.0). Hyperparameter retuning required.


---

## Provenance (dataset-fingerprint-chain)

| Field | SHA-256 |
|---|---|
| evaluated dataset (computed) | `6fd9d1512030a266fe5d1e2eefd7af24894250dce8f94d49803122d4729e702c` |
| checkpoint training dataset (CSV) | `6fd9d1512030a266fe5d1e2eefd7af24894250dce8f94d49803122d4729e702c` |
| exporter evaluation dataset (CSV) | `6fd9d1512030a266fe5d1e2eefd7af24894250dce8f94d49803122d4729e702c` |
| **fingerprint** | **MATCH** |

## Run Parameters

| Parameter | Value |
|---|---|
| dataset | `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| predictions | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\04_export\seed2024\m2_predictions_cap_holdout.csv` |
| report | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\full\05_eval\seed2024_cap_holdout.md` |
| split name | cap_holdout seed=2024 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 6000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 900 |
| unique matched held-out views | 900 |
| prediction rows evaluated (population a) | 900 |
| population b views | 537 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 900 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 537 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **1.00786** | 900 |
| oracle (per-view best cell) | 0.98704 | 900 |
| best constant cell (X, t=0.36) | 0.99525 | 900 |
| random finite cell (seed 1337) | 1.02231 | 900 |
| SAH | 1.00000 | 900 |

**Model vs best constant cell:** WORSE by 1.2608 % of C_SAH. A pose-independent split does at least as well as the model.

## Population (a) - ALL matched held-out views, no exclusion (n = 900)

| Metric | Value |
|---|---:|
| totalViews | 900 |
| etaPooled | -0.8769 |
| costRatio | 1.01186 |
| oracleCostRatio | 0.98647 |
| meanEta | -2.5930 |
| medianEta | -0.3464 |
| p10Eta | -4.1774 |
| p90Eta | 0.4469 |
| fractionNegativeEta | 68.89 % |
| regressionCount | 598 |
| regressionPct | 66.44 % |
| meanCostReductionPct | -0.7859 % |
| negativeHeadroomCount | 28 |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


## Population (b) - only views with headroom >= 1.000 % (n = 537)

| Metric | Value |
|---|---:|
| totalViews | 537 |
| etaPooled | -0.5208 |
| costRatio | 1.01060 |
| oracleCostRatio | 0.97965 |
| meanEta | -0.3964 |
| medianEta | -0.2113 |
| p10Eta | -1.5000 |
| p90Eta | 0.4904 |
| fractionNegativeEta | 65.55 % |
| regressionCount | 325 |
| regressionPct | 60.52 % |
| meanCostReductionPct | -0.5870 % |
| requiredEta | 0.8500 |
| verdict | FAIL (etaPooled < requiredEta && costRatio >= 1.0) |


### Outlier / Degenerate Views Diagnostic

Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:

| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |
|---|---:|---:|---:|---:|---:|
| 1909 | 107497.2031 | 107488.7969 | 110346.3984 | 8.406250 | -338.94 |
| 1890 | 97331.6016 | 97300.7969 | 100771.6016 | 30.804688 | -111.67 |
| 4962 | 5870.7998 | 5869.6001 | 5991.2002 | 1.199707 | -100.36 |
| 2854 | 43031.6016 | 43014.0000 | 44329.6016 | 17.601562 | -73.74 |
| 3869 | 13090.4004 | 13082.4004 | 13543.2002 | 8.000000 | -56.60 |
| 1869 | 99409.6016 | 99386.3984 | 100678.3984 | 23.203125 | -54.68 |
| 2885 | 37572.0000 | 37561.1992 | 38154.8008 | 10.800781 | -53.96 |
| 3906 | 12680.4004 | 12673.2002 | 13062.0000 | 7.200195 | -53.00 |
| 1857 | 110509.2031 | 110468.7969 | 112633.6016 | 40.406250 | -52.58 |
| 885 | 145107.2031 | 145003.2031 | 150530.7969 | 104.000000 | -52.15 |

## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 900 |
| min | -1.1209 |
| P10 | 0.2243 |
| median | 1.2022 |
| mean | 1.2957 |
| P90 | 2.4657 |
| max | 5.4626 |
| count with headroom > 0 | 872 / 900 |
| count with headroom >= 1% | 537 / 900 |

## Notes and caveats

1. Gate metric: Pooled efficiency ratio etaPooled = sum(C_SAH - C_pred) / sum(C_SAH - C_opt) and costRatio = sum(C_pred) / sum(C_SAH) < 1.0. This aggregates total work across views, avoiding Cauchy-like distortion from thin denominators in per-view ratios.
2. Diagnostic per-view eta: Evaluated on population (b) (headroom >= 1.000%). Reported as median and P10 worst-decile rather than unclamped arithmetic mean.
3. Degenerate views: Views where C_SAH - C_opt <= 1e-6 have virtually zero headroom; a tiny prediction offset can create extreme per-view ratios (e.g. -84,000). The outlier table above logs these cases.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes costRatio = +inf. This run: 0 / 900 rows in population (a), 0 / 537 in population (b).
5. Negative headroom: 28 views have C_SAH < C_opt in the raw dataset.

