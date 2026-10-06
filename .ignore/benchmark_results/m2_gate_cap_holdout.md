# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=cap_holdout; requiredEta=0.8500; predictions=.ignore\benchmark_results\m2_predictions_cap_holdout.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Mean Efficiency Ratio (eta)** | `-0.288929` | `>= 0.85` | FAIL |
| **Median Efficiency Ratio** | `0` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio** | `0` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio** | `1` | `--` | INFO |
| **Mean Cost Reduction** | `-6.42026%` | `> 0.0%` | FAIL |
| **Regressed Views Count** | `635 / 750 (84.6667%)` | `<= 5.0%` | FAIL |

> **Verdict:** Fails M2 Headroom Exit Gate (eta < 0.85). Hyperparameter retuning required.


---

## Run Parameters

| Parameter | Value |
|---|---|
| dataset | `.ignore\benchmark_results\m1_dataset_5000.nospds` |
| predictions | `.ignore\benchmark_results\m2_predictions_cap_holdout.csv` |
| report | `.ignore\benchmark_results\m2_gate_cap_holdout.md` |
| split name | cap_holdout |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 5000 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 750 |
| unique matched held-out views | 750 |
| prediction rows evaluated (population a) | 750 |
| population b views | 1 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 750 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 1 |

## Population (a) - ALL matched held-out views, no exclusion (n = 750)

| Metric | Value |
|---|---:|
| totalViews | 750 |
| meanEta | -0.2889 |
| medianEta | 0.0000 |
| p10Eta | 0.0000 |
| p90Eta | 1.0000 |
| regressionCount | 635 |
| regressionPct | 84.67 % |
| meanCostReductionPct | -6.4203 % |
| requiredEta | 0.8500 |
| verdict | FAIL (meanEta < requiredEta) |


## Population (b) - only views with headroom >= 1.000 % (n = 1)

| Metric | Value |
|---|---:|
| totalViews | 1 |
| meanEta | -2.2952 |
| medianEta | -2.2952 |
| p10Eta | -2.2952 |
| p90Eta | -2.2952 |
| regressionCount | 1 |
| regressionPct | 100.00 % |
| meanCostReductionPct | -2.5668 % |
| requiredEta | 0.8500 |
| verdict | FAIL (meanEta < requiredEta) |


## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 750 |
| min | 0.0000 |
| P10 | 0.0000 |
| median | 0.0000 |
| mean | 0.0046 |
| P90 | 0.0000 |
| max | 1.1183 |
| count with headroom > 0 | 7 / 750 |
| count with headroom >= 1% | 1 / 750 |

## Notes and caveats

1. Efficiency ratio: eta = (C_SAH - C_pred) / (C_SAH - C_opt). C_pred is looked up on the 153-entry candidate grid (3 axes x 51 offsets, step 0.02) via HeadroomEvaluator::LookupCandidateCost.
2. Degenerate denominator: when C_SAH - C_opt <= 1e-6 (no measurable headroom) the evaluator defines eta = 1.0 if C_pred <= C_SAH, else 0.0. In this run 743 of 750 evaluated views have headroom <= 0 and therefore vote eta 1.0 whenever the prediction does not regress, which pulls the mean upward. Read population (b) alongside population (a) for that reason.
3. The headroom table above is the raw data behind that caveat: 7 / 750 views have any headroom at all and 1 / 750 clear 1%.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes meanEta non-finite. This run: 0 / 750 rows in population (a), 0 / 1 in population (b). A non-finite meanEta is reported as-is, never silently clipped.

Reference: on this dataset population (b) is expected to be small - on the order of ~67 views for an interleaved test split and ~1 for a cap-holdout test split at a 1% threshold. A small count is a property of the data, not a bug in this tool.

The gate table emitted by HeadroomEvaluator::FormatMarkdownReport hardcodes its reference targets (0.85 / 0.80 / 0.50) inside the library; the authoritative M2 gate for this run is the required eta in Run Parameters above.
