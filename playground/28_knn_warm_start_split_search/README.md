# 28 kNN warm-start split search

**Status: code complete, not yet run.** Smoke runs (`run_all.bat --quick`) prove the wiring only (PLAYGROUND_RULES rule 5). No number in this folder is a result yet. The gate is PROPOSED: owner confirmation pending (plan Stage 0 Item 1).

- **Plan:** [`.ignore/implementation/plan_knn_warm_start_split_search.md`](../../.ignore/implementation/plan_knn_warm_start_split_search.md), backlog idea 28, kNN family variant B.
- **Rules:** [`../PLAYGROUND_RULES.md`](../PLAYGROUND_RULES.md)
- **Rule 9 statement:** every rho in this flow comes from a measured cost: the dataset `costVector` (`nosp_datagen`) in `offline_window.py`, or the masked evaluator itself (`nosp_knn_warm_start`, real mesh and rays) in `masked_cpp` and `baselines`. There are no formula labels, simulated costs or random fallbacks.

## Idea

A labelled pose's winner is usually shared by its neighbours. The 3 nearest labelled poses' winners, widened by +-W offsets on the same axis, form a candidate window. The exact evaluator scores only the window, so the result is a measured winner inside the window, never a copied label (plan D1). The window arm is compared with two same-budget baselines (global-top-m and uniform stride) and with label-only references (5-NN direct lookup, constant majority).

Pose feature: `(unit direction from the mesh centre, log(r/R))` as `MakePoseKey` in `src/neural/PoseKnnIndex.cpp`. Verdict: `ComputeRetentionVerdict` in `src/spatial/PlaneRetentionProbe.cpp` (eps_flat 0.005, threshold 0.97). Non-flat (headroom > 0.5 %) and all-view numbers are both reported; the gate uses non-flat (D4).

## Gate (declared before any result)

Declared in `scripts/run_flow.py` as `GATE` and `GATE_SPEC`, verbatim from the plan:

> for every seed x split, the 3-NN window at the frozen W evaluates <= 15 % of candidates on average, keeps rho >= 0.97 on >= 95 % of non-flat held-out poses, beats global-top-m at the same budget by >= 10 pp, and the masked C++ labeller is >= 4x faster (p50 wall time per pose) than the full sweep

| Criterion (per unit) | Source |
|---|---|
| `mean_evaluated_frac <= 0.15` | masked_cpp, mean `evaluated` / 153 |
| `pass_nonflat_frac >= 0.95` | masked_cpp, share of non-flat poses with `pass` |
| `beats_global_pp >= 10` | 100 x (window − global-top-m at M), non-flat pass share |
| `speedup_p50 >= 4` | p50(`t_full_us`) / p50(`t_masked_us`) |

`every` over the units, `min_units` 6 (3 seeds x 2 splits). A full run with fewer rows is a FAIL that names the missing rows. Quick runs one unit and never claims the gate.

W is frozen on the training fold before any held-out number is looked at: the smallest W in {1, 2, 3, 5, 8, 10} whose leave-one-out non-flat share is >= 95 % on every seed, at k = 3.

## Stages

| # | Stage | Input | Output |
|---|---|---|---|
| 01 | `dataset` | full: nosp_datagen, shells 0.4,1,4, 1000 views, 64 rays, seeds 1337 / 7331 / 9101 (cache tag shared with idea 29). quick: cached `bunny_v1000_r64_seed1337_fixed.nospds`. | `datasets` list |
| 02 | `offline_window` | `scripts/offline_window.py` over the datasets; test = id % 10 == 0, pool = rest | `window_sweep.csv` (window for every k x W, global-top-m and stride at the same m, 5-NN direct and constant majority), `freeze_loo.csv` (training-fold LOO at k = 3), report |
| 03 | `freeze_w` | `freeze_loo.csv` | `freeze_w.json` (frozen W) |
| 04 | `masked_cpp` | `nosp_knn_warm_start --pool P --out CSV [--holdout-every 10 \| --query Q] --k 3 --half-width W --full-reference --reps 3 --mesh OBJ` per unit | per-unit CSV, window metrics, timing |
| 05 | `baselines` | same tool with `--global-top M` and `--stride M`, M = round(mean evaluated of 04) per unit | per-unit baseline CSVs and metrics |
| 06 | `gate` | 02, 03, 04, 05 | `reports/warm_start_summary.md` (Pareto table, per-unit table, timing p50/p95); full only: copy to `.ignore/benchmark_results/knn_warm_start_split_search/` and `ctx.decide_gate(GATE_SPEC.evaluate(rows))` |

Units. `interleaved`: pool = records with id % 10 != 0, queries = id % 10 == 0 (the tool's default holdout). `cap` (full only): poses whose direction from the scene centre lies within 30° of (0,0,1) are the queries and are excluded from the index (`nosp_knn_warm_start --holdout-cap 30 --cap-axis 0,0,1`), so no query has a neighbour inside the cap. It replaces the planned `held_out_seed` split (owner decision 2026-10-16, see Open points).

## Outputs

Under `playground/_output/28_knn_warm_start_split_search/<mode>/`: one folder per stage (`01_dataset` ... `06_gate`), `verdict.json` and `state.json` at the mode root. The summary is `06_gate/reports/warm_start_summary.md`.

## How to run

```bat
playground\28_knn_warm_start_split_search\run_all.bat --quick    rem smoke run: wiring only, never a verdict
playground\28_knn_warm_start_split_search\run_all.bat --list     rem stages and resume status
playground\28_knn_warm_start_split_search\run_all.bat            rem full run (needs owner confirmation of the gate)
```

Requires `build\bin\nosp_knn_warm_start.exe`. Without it the flow stops INCOMPLETE (exit 3) in stage 01, before any dataset is generated.

Exit codes: 0 PASS, 4 FAIL, 3 INCOMPLETE, 1 ERROR, 2 environment missing.

## Open points (read before the first full run)

- **held_out_seed split replaced by a spatial cap (owner decision 2026-10-16).** The datagen seed is provenance only (plan_knn_active_labelling D6: `OrbitParamsFor` ignores `config.seed`), so a seed s → s+1 split would query poses the index already holds. The `cap` split holds out a 30° direction cap instead; its size (about 7 % of a uniform sphere) and axis are flow params (`cap_deg`, `cap_axis`) and have not been checked against the real pose distribution yet.
- **Gate units.** For the same reason the three seed datasets probably hold identical poses, so the 3 seeds × 2 splits = 6 units are not 6 independent samples; the first full run should confirm or refute this (compare the seed datasets' poses).
- **Arm labels.** The flow takes each C++ CSV as one arm and reads `pass`, `flat`, `evaluated`, `t_masked_us`, `t_full_us`. It does not depend on the arm string.
- **Quick mode** uses one cached dataset and one unit. Its gate line is a wiring check only.

## Results

None yet. The first full result goes here, with its verdict and `reports/` link, once the owner has confirmed the gate and the run is done on a quiet machine.
