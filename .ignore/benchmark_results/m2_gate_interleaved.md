# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved; requiredEta=0.8500; predictions=.ignore\benchmark_results\m2_predictions_interleaved.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Mean Efficiency Ratio (eta)** | `-3.30879` | `>= 0.85` | FAIL |
| **Median Efficiency Ratio** | `0` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio** | `-2.29521` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio** | `0` | `--` | INFO |
| **Mean Cost Reduction** | `-6.08281%` | `> 0.0%` | FAIL |
| **Regressed Views Count** | `457 / 500 (91.4%)` | `<= 5.0%` | FAIL |

> **Verdict:** Fails M2 Headroom Exit Gate (eta < 0.85). Hyperparameter retuning required.


---

## Run Parameters

| Parameter | Value |
|---|---|
| dataset | `.ignore\benchmark_results\m1_dataset_5000.nospds` |
| predictions | `.ignore\benchmark_results\m2_predictions_interleaved.csv` |
| report | `.ignore\benchmark_results\m2_gate_interleaved.md` |
| split name | interleaved |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 5000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 500 |
| unique matched held-out views | 500 |
| prediction rows evaluated (population a) | 500 |
| population b views | 67 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 500 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 67 |

## Population (a) - ALL matched held-out views, no exclusion (n = 500)

| Metric | Value |
|---|---:|
| totalViews | 500 |
| meanEta | -3.3088 |
| medianEta | 0.0000 |
| p10Eta | -2.2952 |
| p90Eta | 0.0000 |
| regressionCount | 457 |
| regressionPct | 91.40 % |
| meanCostReductionPct | -6.0828 % |
| requiredEta | 0.8500 |
| verdict | FAIL (meanEta < requiredEta) |


## Population (b) - only views with headroom >= 1.000 % (n = 67)

| Metric | Value |
|---|---:|
| totalViews | 67 |
| meanEta | -1.3682 |
| medianEta | -0.5349 |
| p10Eta | -4.9340 |
| p90Eta | 0.7622 |
| regressionCount | 43 |
| regressionPct | 64.18 % |
| meanCostReductionPct | -2.0387 % |
| requiredEta | 0.8500 |
| verdict | FAIL (meanEta < requiredEta) |


## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 500 |
| min | -2.1162 |
| P10 | -0.0602 |
| median | 0.0000 |
| mean | 0.2799 |
| P90 | 1.3733 |
| max | 5.1031 |
| count with headroom > 0 | 113 / 500 |
| count with headroom >= 1% | 67 / 500 |

## Notes and caveats

1. Efficiency ratio: eta = (C_SAH - C_pred) / (C_SAH - C_opt). C_pred is looked up on the 153-entry candidate grid (3 axes x 51 offsets, step 0.02) via HeadroomEvaluator::LookupCandidateCost.
2. Degenerate denominator: when C_SAH - C_opt <= 1e-6 (no measurable headroom) the evaluator defines eta = 1.0 if C_pred <= C_SAH, else 0.0. In this run 387 of 500 evaluated views have headroom <= 0 and therefore vote eta 1.0 whenever the prediction does not regress, which pulls the mean upward. Read population (b) alongside population (a) for that reason.
3. The headroom table above is the raw data behind that caveat: 113 / 500 views have any headroom at all and 67 / 500 clear 1%.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes meanEta non-finite. This run: 0 / 500 rows in population (a), 0 / 67 in population (b). A non-finite meanEta is reported as-is, never silently clipped.
5. The minimum is negative (-2.1162 %), i.e. some records carry C_opt > C_SAH in the raw dataset; those views are kept, not clamped.

Reference: on this dataset population (b) is expected to be small - on the order of ~67 views for an interleaved test split and ~1 for a cap-holdout test split at a 1% threshold. A small count is a property of the data, not a bug in this tool.

The gate table emitted by HeadroomEvaluator::FormatMarkdownReport hardcodes its reference targets (0.85 / 0.80 / 0.50) inside the library; the authoritative M2 gate for this run is the required eta in Run Parameters above.
