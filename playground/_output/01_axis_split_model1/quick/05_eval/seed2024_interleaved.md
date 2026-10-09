# NOSP Offline Headroom Evaluation Report

**Model / Candidate Evaluated:** Model 1 Generalizer; split=interleaved seed=2024; requiredEta=0.8500; predictions=C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\quick\04_export\seed2024\m2_predictions_interleaved.csv
**Exit Gate Status:** 🔴 FAIL

| Metric | Evaluated Value | Target Gate | Status |
|---|:---:|:---:|:---:|
| **Mean Efficiency Ratio (eta)** | `-0.30172` | `>= 0.85` | FAIL |
| **Median Efficiency Ratio** | `-0.00940128` | `>= 0.80` | FAIL |
| **P10 Worst-Decile Ratio** | `-1.70104` | `>= 0.50` | FAIL |
| **P90 Best-Decile Ratio** | `0.560747` | `--` | INFO |
| **Mean Cost Reduction** | `-0.752063%` | `> 0.0%` | FAIL |
| **Regressed Views Count** | `15 / 24 (62.5%)` | `<= 5.0%` | FAIL |

> **Verdict:** Fails M2 Headroom Exit Gate (eta < 0.85). Hyperparameter retuning required.


---

## Provenance (dataset-fingerprint-chain)

| Field | SHA-256 |
|---|---|
| evaluated dataset (computed) | `5b7960966ec3c3136bec78d04c87f326ad88cbfc8b07f9f05950770d8cd4ce1d` |
| checkpoint training dataset (CSV) | `5b7960966ec3c3136bec78d04c87f326ad88cbfc8b07f9f05950770d8cd4ce1d` |
| exporter evaluation dataset (CSV) | `5b7960966ec3c3136bec78d04c87f326ad88cbfc8b07f9f05950770d8cd4ce1d` |
| **fingerprint** | **MATCH** |

## Run Parameters

| Parameter | Value |
|---|---|
| dataset | `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| predictions | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\quick\04_export\seed2024\m2_predictions_interleaved.csv` |
| report | `C:\Users\silent\Github\NOSP-\playground\_output\01_axis_split_model1\quick\05_eval\seed2024_interleaved.md` |
| split name | interleaved seed=2024 |
| required eta (authoritative M2 gate) | 0.8500 |
| min headroom pct (population b filter) | 1.000 |
| dataset schema version | 2 |
| dataset record size | 684 bytes |
| dataset records | 240 |
| cost weights ct / ci | 1.000 / 1.200 |
| prediction rows parsed | 24 |
| unique matched held-out views | 24 |
| prediction rows evaluated (population a) | 24 |
| population b views | 19 |
| prediction rows on a rejected (+inf) candidate slot, population (a) | 0 / 24 |
| prediction rows on a rejected (+inf) candidate slot, population (b) | 0 / 19 |

## Baselines on the same views (headroom-ceiling-precheck)

Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).

| row | mean C/C_SAH | views |
|---|---:|---:|
| **model predictions** | **1.00752** | 24 |
| oracle (per-view best cell) | 0.95460 | 24 |
| best constant cell (X, t=0.32) | 0.99524 | 24 |
| random finite cell (seed 1337) | 1.02159 | 24 |
| SAH | 1.00000 | 24 |

**Model vs best constant cell:** WORSE by 1.2278 % of C_SAH. A pose-independent split does at least as well as the model.

## Population (a) - ALL matched held-out views, no exclusion (n = 24)

| Metric | Value |
|---|---:|
| totalViews | 24 |
| meanEta | -0.3017 |
| medianEta | -0.0094 |
| p10Eta | -1.7010 |
| p90Eta | 0.5607 |
| regressionCount | 15 |
| regressionPct | 62.50 % |
| meanCostReductionPct | -0.7521 % |
| requiredEta | 0.8500 |
| verdict | FAIL (meanEta < requiredEta) |


## Population (b) - only views with headroom >= 1.000 % (n = 19)

| Metric | Value |
|---|---:|
| totalViews | 19 |
| meanEta | -0.3969 |
| medianEta | -0.1688 |
| p10Eta | -2.5747 |
| p90Eta | 0.4816 |
| regressionCount | 12 |
| regressionPct | 63.16 % |
| meanCostReductionPct | -0.7206 % |
| requiredEta | 0.8500 |
| verdict | FAIL (meanEta < requiredEta) |


## Headroom distribution over the evaluated views (population (a))

Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.

| Statistic | Value (%) |
|---|---:|
| views | 24 |
| min | 0.0000 |
| P10 | 0.0000 |
| median | 4.3842 |
| mean | 4.5399 |
| P90 | 10.5108 |
| max | 11.9304 |
| count with headroom > 0 | 20 / 24 |
| count with headroom >= 1% | 19 / 24 |

## Notes and caveats

1. Efficiency ratio: eta = (C_SAH - C_pred) / (C_SAH - C_opt). C_pred is looked up on the 153-entry candidate grid (3 axes x 51 offsets, step 0.02) via HeadroomEvaluator::LookupCandidateCost.
2. Degenerate denominator: when C_SAH - C_opt <= 1e-6 (no measurable headroom) the evaluator defines eta = 1.0 if C_pred <= C_SAH, else 0.0. In this run 4 of 24 evaluated views have headroom <= 0 and therefore vote eta 1.0 whenever the prediction does not regress, which pulls the mean upward. Read population (b) alongside population (a) for that reason.
3. The headroom table above is the raw data behind that caveat: 20 / 24 views have any headroom at all and 19 / 24 clear 1%.
4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores eta = -inf and makes meanEta non-finite. This run: 0 / 24 rows in population (a), 0 / 19 in population (b). A non-finite meanEta is reported as-is, never silently clipped.

Reference: on this dataset population (b) is expected to be small - on the order of ~67 views for an interleaved test split and ~1 for a cap-holdout test split at a 1% threshold. A small count is a property of the data, not a bug in this tool.

The gate table emitted by HeadroomEvaluator::FormatMarkdownReport hardcodes its reference targets (0.85 / 0.80 / 0.50) inside the library; the authoritative M2 gate for this run is the required eta in Run Parameters above.
