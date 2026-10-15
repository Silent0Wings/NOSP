# eta gate conditioning on the bunny (2026-10-15, `eta-gate-conditioning`)

**Producer:** `nosp_eval` (now prints an "eta conditioning" table: `HeadroomEvaluator::ComputeEtaConditioning`). **Inputs:** `bunny_dataset_5000.nospds`, interleaved test split (500 views), Model 1 test predictions from the three post-loss-fix runs `model1_generalizer_20261015-0114{25,42,59}` (seeds 1337 / 2024 / 7, exported with `export_predictions.py`). AC power. Scope: one dataset, one model family. `bunny_dataset_multidist` needs its own bound predictions and was not re-run here.

## model1_generalizer_20261015-011425

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 77 | 0.000 | 0.00 | n/a | n/a | 1.01392 | 1.00308 |
| 0 < headroom <= 0.5 % | 161 | -14.247 | -532.13 | -4.1929 | -0.1395 | 1.01003 | 1.00033 |
| 0.5 < headroom <= 1 % | 113 | -0.561 | -7.16 | -0.4821 | 0.1511 | 1.00358 | 0.99888 |
| 1 < headroom <= 5 % | 149 | 0.211 | -3.91 | 0.2378 | 0.0736 | 0.99624 | 0.99884 |
| headroom > 5 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| all views | 500 | -4.651 | -532.13 | -0.8013 | -0.0032 | 1.00532 | 1.00002 |

## model1_generalizer_20261015-011442

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 77 | 0.000 | 0.00 | n/a | n/a | 1.00946 | 1.00308 |
| 0 < headroom <= 0.5 % | 161 | -9.196 | -234.31 | -3.0587 | -0.1395 | 1.00732 | 1.00033 |
| 0.5 < headroom <= 1 % | 113 | -0.728 | -4.08 | -0.6717 | 0.1511 | 1.00499 | 0.99888 |
| 1 < headroom <= 5 % | 149 | 0.010 | -3.04 | 0.0439 | 0.0736 | 0.99931 | 0.99884 |
| headroom > 5 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| all views | 500 | -3.123 | -234.31 | -0.7355 | -0.0032 | 1.00488 | 1.00002 |

## model1_generalizer_20261015-011459

| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH (model) | C/C_SAH (best const) |
|---|---|---|---|---|---|---|---|
| headroom <= 0 % | 77 | 0.000 | 0.00 | n/a | n/a | 1.01295 | 1.00308 |
| 0 < headroom <= 0.5 % | 161 | -17.423 | -532.13 | -4.9657 | -0.1395 | 1.01188 | 1.00033 |
| 0.5 < headroom <= 1 % | 113 | -0.783 | -7.16 | -0.7096 | 0.1511 | 1.00527 | 0.99888 |
| 1 < headroom <= 5 % | 149 | 0.008 | -2.20 | 0.0364 | 0.0736 | 0.99942 | 0.99884 |
| headroom > 5 % | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| all views | 500 | -5.785 | -532.13 | -1.0634 | -0.0032 | 1.00706 | 1.00002 |

## Reading (bounded to this scope)

| seed | mean eta (all) | min eta | pooled eta (model) | pooled eta (best const) | C/C_SAH model | C/C_SAH best const |
|---|---|---|---|---|---|---|
| 1337 | -4.651 | -532.13 | -0.8013 | -0.0032 | 1.00532 | 1.00002 |
| 2024 | -3.123 | -234.31 | -0.7355 | -0.0032 | 1.00488 | 1.00002 |
| 7 | -5.785 | -532.13 | -1.0634 | -0.0032 | 1.00706 | 1.00002 |

1. **Mean eta is set by flat views.** 351 of the 500 views have oracle headroom <= 1 %, and the (0, 0.5 %] band alone has mean eta -14.2 / -9.2 / -17.4 (min -532 / -234 / -532) per seed. A predictor one grid step off on such a view scores eta in the hundreds of negatives, so the gated statistic cannot tell "slightly off on flat views" from "regresses where it matters".
2. **The bounded statistics tell the real story, and it is worse than mean eta suggests about the model, not better.** The model costs 1.0049-1.0071 x SAH. The best pose-independent constant cell costs 1.00002 x SAH. **On this test split the model is worse than a fixed split on every seed.** Mean eta's noise had hidden that ranking; the cost-ratio row shows it directly. Nuance: on the 149 views with 1-5 % headroom, seed 1337 does beat the constant cell (C/C_SAH 0.99624 vs 0.99884), while seeds 2024 / 7 do not (0.99931 / 0.99942). The losses concentrate on the flat views, where the model pays up to 1.4 % over SAH.

## Recommendation (for owners to re-declare under rule 4; this entry changes no gate)

- Gate on a **bounded** statistic: **pooled eta** = sum(C_SAH - C_pred) / sum(C_SAH - C_opt), reported beside **mean C/C_SAH vs the best constant cell** on the same views. The model must beat the best constant cell before any eta threshold means anything.
- **Threshold derivation:** the oracle row is the ceiling (pooled eta 1.0, here C/C_SAH 0.9934), and the best constant cell is the floor (pooled eta -0.003). A gate "pooled eta >= 0.85" asks for 85 % of the oracle's pooled saving, which is a meaningful, bounded request.
- **Never gate a per-view mean eta on a population whose median headroom is below the 1 % near-tie tolerance.** Report it only as a diagnostic, next to this table.
- Sentence to copy when re-declaring: *"Gate: pooled eta >= X AND mean C/C_SAH < best-constant C/C_SAH on the same views (eta-gate-conditioning, 2026-10-15: per-view mean eta is dominated by <= 1 %-headroom views and is diagnostic only)."*
