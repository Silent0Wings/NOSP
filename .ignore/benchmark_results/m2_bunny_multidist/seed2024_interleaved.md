# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved seed=2024; requiredEta=0.8500; predictions=C:/Users/silent/AppData/Local/Temp/m2out/seed2024/m2_predictions_interleaved.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Mean Efficiency Ratio (eta)** | `-2.87363` | `>= 0.85` | FAIL |
| **Median Efficiency Ratio** | `-0.256056` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio** | `-5.99331` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio** | `0.592204` | `--` | INFO |
| **Mean Cost Reduction** | `-0.543986%` | `> 0.0%` | FAIL |
| **Regressed Views Count** | `420 / 600 (70%)` | `<= 5.0%` | FAIL |

> **Verdict:** Fails M2 Headroom Exit Gate (eta < 0.85). Hyperparameter retuning required.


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
| dataset | `.ignore/benchmark_results/bunny_dataset_multidist.nospds` |
| predictions | `C:/Users/silent/AppData/Local/Temp/m2out/seed2024/m2_predictions_interleaved.csv` |
| report | `.ignore/benchmark_results/m2_bunny_multidist/seed2024_interleaved.md` |
| split name | interleaved seed=2024 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 6000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 600 |
| unique matched held-out views | 600 |
| prediction rows evaluated (population a) | 600 |
| population b views | 284 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 600 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 284 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **1.00544** | 600 |
| oracle (per-view best cell) | 0.98791 | 600 |
| best constant cell (Y, t=0.44) | 1.00019 | 600 |
| random finite cell (seed 1337) | 1.02379 | 600 |
| SAH | 1.00000 | 600 |

**Model vs best constant cell:** WORSE by 0.5253 % of C_SAH. A pose-independent split does at least as well as the model.

## Population (a) - ALL matched held-out views, no exclusion (n = 600)

| Metric | Value |
|---|---:|
| totalViews | 600 |
| meanEta | -2.8736 |
| medianEta | -0.2561 |
| p10Eta | -5.9933 |
| p90Eta | 0.5922 |
| regressionCount | 420 |
| regressionPct | 70.00 % |
| meanCostReductionPct | -0.5440 % |
| requiredEta | 0.8500 |
| verdict | FAIL (meanEta < requiredEta) |


## Population (b) - only views with headroom >= 1.000 % (n = 284)

| Metric | Value |
|---|---:|
| totalViews | 284 |
| meanEta | -0.1085 |
| medianEta | -0.0268 |
| p10Eta | -1.1401 |
| p90Eta | 0.7943 |
| regressionCount | 144 |
| regressionPct | 50.70 % |
| meanCostReductionPct | 0.0471 % |
| requiredEta | 0.8500 |
| verdict | FAIL (meanEta < requiredEta) |


## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 600 |
| min | -1.3020 |
| P10 | 0.0174 |
| median | 0.9139 |
| mean | 1.2086 |
| P90 | 2.5668 |
| max | 9.3808 |
| count with headroom > 0 | 544 / 600 |
| count with headroom >= 1% | 284 / 600 |

## Notes and caveats

1. Efficiency ratio: eta = (C_SAH - C_pred) / (C_SAH - C_opt). C_pred is looked up on the 153-entry candidate grid (3 axes x 51 offsets, step 0.02) via HeadroomEvaluator::LookupCandidateCost.
2. Degenerate denominator: when C_SAH - C_opt <= 1e-6 (no measurable headroom) the evaluator defines eta = 1.0 if C_pred <= C_SAH, else 0.0. In this run 56 of 600 evaluated views have headroom <= 0 and therefore vote eta 1.0 whenever the prediction does not regress, which pulls the mean upward. Read population (b) alongside population (a) for that reason.
3. The headroom table above is the raw data behind that caveat: 544 / 600 views have any headroom at all and 284 / 600 clear 1%.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes meanEta non-finite. This run: 0 / 600 rows in population (a), 0 / 284 in population (b). A non-finite meanEta is reported as-is, never silently clipped.
5. The minimum is negative (-1.3020 %), i.e. some records carry C_opt > C_SAH in the raw dataset; those views are kept, not clamped.

Reference: on this dataset population (b) is expected to be small - on the order of ~67 views for an interleaved test split and ~1 for a cap-holdout test split at a 1% threshold. A small count is a property of the data, not a bug in this tool.

The gate table emitted by HeadroomEvaluator::FormatMarkdownReport hardcodes its reference targets (0.85 / 0.80 / 0.50) inside the library; the authoritative M2 gate for this run is the required eta in Run Parameters above.
