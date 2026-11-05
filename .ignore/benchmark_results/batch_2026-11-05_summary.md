# Backlog runs, 2026-11-05

Run one at a time on the owner's machine, on mains power and the Performance plan. No threshold was changed. C/C_SAH below 1 means cheaper than SAH.

## Results

| Run | Result | Report |
|---|---|---|
| Idea 09, 120 epochs | PASS 3/3, model / heuristic 0.9367, 0.9344, 0.9322 | `playground/_output/09_recursive_node_wise_predictor/full/verdict.json` |
| Model 1 cost gate | FAIL, 0 of 6 configs; regret +0.00608 to +0.00858 | `model1_cost_gate/report.md` |
| Induced-load test | Not green: 14, 14, 12 failures of 392 | `ctest_load/run_2026-11-05/` |
| Full-size pipeline | Stops correctly at the headroom gate. With `--force-train`, all 10 stages run; the M2 gate fails, a recorded outcome | `.ignore/pipeline_runs/full_bunny*_2026-11-05/` |
| Orientation arm | Axis-aligned wins 180 of 180 poses | `ablation_orientation.md` |
| Stabilizer arm | Saves rebuilds, costs more on moving paths | `ablation_stabilizer.md` |
| Ray-grid arm | Small grids rarely match M = 64 | `ablation_ray_grid.md` |
| Transfer regret and framing | Choices transfer poorly between shells; the 0.4x gain overlaps partial framing | `multidistance_audit/shells.md` |
| Sub-frame refit | PASS: p99 6.7 us against 50 us, kernel only, GCC build, 1000 instances, 1000 frames | `subframe_refit.csv` |
| Bucket table | Buckets beat SAH on all 6 paths with no inference | `buckets_table_2026-11-05/` |

## Bucket table

10 buckets, chosen at the coverage knee. 1,277,824 bytes of trees and cube map. 300 frames per path. Mean C/C_SAH:

| Path | Buckets | Bucket flips | Oracle, every frame | Oracle switches |
|---|---:|---:|---:|---:|
| static | 0.98736 | 0 | 0.97941 | 1 |
| slow_orbit | 0.99433 | 13 | 0.98800 | 86 |
| fast_orbit | 0.99757 | 53 | 0.98765 | 213 |
| jitter | 0.98734 | 0 | 0.97779 | 1 |
| revisit | 0.99647 | 20 | 0.98906 | 151 |
| teleport | 0.99511 | 14 | 0.97579 | 12 |

SAH is 1.00000 by definition. Model 1, Model 2 and the radius-map gate are excluded because Model 1 is frozen, idea 15 failed and the radius-map layer is stopped.

**Limits:** this is one mesh and one seed, with no confidence intervals. It wasn't declared under a gate, so it's a lead rather than a verdict. Cost is the proxy, not wall time, and swap time isn't counted. Selection coverage is only 0.645, with no full-coverage bucket count.

## Conclusions the reports left open

- **Orientation:** oriented splits aren't worth their cost on this mesh. Against axis-aligned, PCA adds +0.1456 [0.1366, 0.1543] and the view-depth ceiling +0.0816 [0.0794, 0.0836]; each CI sits entirely above 0, and the view-depth arm is an oracle, not a model. Under this arm's own rule, neither qualifies.
- **Ray grid:** of the 36 poses, every reference is a near-tie. Exact agreement with M = 64 is 0 % at M = 16 and 11.11 % at M = 32, with mean regret 0.0121 and 0.0103. So a small-grid label picks a different plane, and M = 16's maximum regret of 0.0495 makes it unsafe to train on. This fits the decision to treat labels as noise-sensitive.
- **Stabilizer:** on the moving paths it saves up to 153 rebuilds in 300 frames but costs +0.0183 to +0.0221 x SAH, against an ideal predictor. On teleport it costs +0.0185 and saves nothing. Static and jitter are unchanged.

## Induced-load failures

Failures in each of runs 1, 2, 3, under 16 busy processes and `ctest -j16`:

- **Timeouts in 3 of 3:** `depth_budget_sweep_cli`, `dsb_model_py`, `examples_manifest_deterministic`, `fcn_flow_py`, `idea16_oriented_bunny_py`, `playground_integrity_selftest`, `retrain_e2e`, `x38_flow_py`.
- **Timeouts in 2 of 3:** `playground_rule9_lint`, `x41_flow_py`.
- **Perf budgets in 3 of 3:** `playground_integrity_selftest_perf`, `viewpoint_metric_profiler_perf`.
- **Real defects:**
  - `hardware_preflight_selftest`, 3 of 3: the load sample assumed exactly 2 s. Fixed.
  - `speculative_queue`, 2 of 3: a race in the test. Fixed.
  - `model_hot_reload`, 1 of 3: a transiently locked model is never retried. Queued for the forced rebuild.

The two fixes passed afterwards, but the 3-run load test hasn't been repeated. `RUN_SERIAL` doesn't stop `playground_integrity_selftest` from timing out under saturation, which contradicts what round 8 accepted.
