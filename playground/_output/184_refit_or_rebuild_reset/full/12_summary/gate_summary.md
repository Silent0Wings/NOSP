# 184_refit_or_rebuild_reset - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on 16 held-out deterministic moving-object paths per mesh (32 frames each: paths 16 to 31 of split_motion_paths; the 12 training paths and the 4 calibration paths are excluded), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over paths (each path's frames timed as one block, K runs per block) of the single-thread time of the learned refit-or-rebuild update (refit every box, score each candidate node of the top five levels with a small network read from its live tree, rebuild the subtrees of the top-most candidates whose score is above the calibrated tau, and reset the features of every rebuilt candidate) divided by the same pooled sum of the growth rule (no network: a candidate is a rebuild root when its box area has grown past its calibrated factor times its area at its last rebuild) is below 1, and the upper end of its 95 % bootstrap CI over whole motion paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, is below 1; the same CI upper end of the learned update divided by the engine rule (refit every frame, rebuild the whole tree when its SAH sum has grown past 1.2 times its value after the last rebuild) is below 1; and the median over the tier's meshes of the learned update's pooled SAH sum over paths and frames, divided by the growth rule's, and divided by the engine rule's, is at most 1. All timed by idea 184's tool (build-variants/x184) on the CPU. Per tier, the pooled A/A controls (baseline_b against baseline, growth_b against growth) must each have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if not, if a tier has fewer than 3 meshes, or if the GPU named by nvidia-smi is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The network must decide: on any mesh and seed where the learned arm never rebuilds, rebuilds the whole tree on every frame, gives the same score to every candidate on every frame, or matches the growth rule's rebuilds and SAH sum on every frame, or where the growth or engine rule never rebuilds, the verdict is INCOMPLETE, recorded BLOCKED (degenerate). The tau of each arm is chosen on the 4 calibration paths only, by choose_tau. The always-refit, interval and always-rebuild ablations and the oracle are reported only.

RETRY of loser 118 (plan_184 section 1 to 3), gate A, strict, two references (owner's choice 2026-11-25); the learned arm is not claimed to win unless the verdict says so.

Decision: FAIL, 0/3 tiers pass (every tier must satisfy median_ratio_vs_growth < 1 and ci_upper_vs_growth < 1 and ci_upper_vs_baseline < 1 and median_quality_vs_growth <= 1 and median_quality_vs_baseline <= 1: 0/3 pass).

| tier | learned / growth (pooled, all seeds) | CI upper | learned / engine CI upper | SAH / growth | SAH / engine | gate |
|---|---:|---:|---:|---:|---:|---|
| T100k | 1.3109 | 1.4675 | 0.8805 | 0.9994 | 1.0096 | fail |
| T250k | 1.0084 | 1.0830 | 1.5473 | 1.0008 | 1.0078 | fail |
| T500k | 0.7551 | 0.8434 | 1.5765 | 1.0050 | 1.0052 | fail |

## Time breakdown per frame (profile pass, microseconds; share of the arm's frame)

### T100k

| arm | the refit | the SAH sum | the feature build | the network inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 10.19 us (28 %) | 2.87 us (8 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 22.21 us (62 %) | 0.56 us (2 %) | 0.02 us (0 %) | 35.86 us |
| growth | 9.33 us (47 %) | 0.09 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.06 us (0 %) | 8.20 us (41 %) | 2.27 us (11 %) | 0.03 us (0 %) | 19.98 us |
| learned (seed 1337) | 9.41 us (44 %) | 0.17 us (1 %) | 1.01 us (5 %) | 0.54 us (3 %) | 0.06 us (0 %) | 7.77 us (36 %) | 2.43 us (11 %) | 0.09 us (0 %) | 21.47 us |

the learned arm is slower than the growth rule (21.47 against 19.98 us per frame). The largest per-frame difference is the feature build: 1.01 against 0.00 us, +5 % of the the growth rule frame.

the learned arm is faster than the engine rule (21.47 against 35.86 us per frame). The largest per-frame difference is the subtree rebuilds: 7.77 against 22.21 us, -40 % of the the engine rule frame.

### T250k

| arm | the refit | the SAH sum | the feature build | the network inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 25.11 us (20 %) | 6.22 us (5 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 94.17 us (74 %) | 1.93 us (2 %) | 0.03 us (0 %) | 127.47 us |
| growth | 23.07 us (13 %) | 0.12 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.08 us (0 %) | 143.42 us (79 %) | 14.48 us (8 %) | 0.04 us (0 %) | 181.22 us |
| learned (seed 1337) | 23.97 us (15 %) | 0.18 us (0 %) | 1.12 us (1 %) | 0.58 us (0 %) | 0.08 us (0 %) | 117.89 us (76 %) | 12.02 us (8 %) | 0.12 us (0 %) | 155.94 us |

the learned arm is faster than the growth rule (155.94 against 181.22 us per frame). The largest per-frame difference is the subtree rebuilds: 117.89 against 143.42 us, -14 % of the the growth rule frame.

the learned arm is slower than the engine rule (155.94 against 127.47 us per frame). The largest per-frame difference is the subtree rebuilds: 117.89 against 94.17 us, +19 % of the the engine rule frame.

### T500k

| arm | the refit | the SAH sum | the feature build | the network inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 56.24 us (17 %) | 12.06 us (4 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 263.79 us (78 %) | 4.67 us (1 %) | 0.05 us (0 %) | 336.80 us |
| growth | 47.64 us (11 %) | 0.15 us (0 %) | 0.00 us (0 %) | 0.00 us (0 %) | 0.09 us (0 %) | 370.09 us (83 %) | 29.31 us (7 %) | 0.05 us (0 %) | 447.32 us |
| learned (seed 2024) | 45.01 us (12 %) | 0.19 us (0 %) | 1.14 us (0 %) | 0.69 us (0 %) | 0.08 us (0 %) | 297.95 us (81 %) | 23.78 us (6 %) | 0.13 us (0 %) | 368.98 us |

the learned arm is faster than the growth rule (368.98 against 447.32 us per frame). The largest per-frame difference is the subtree rebuilds: 297.95 against 370.09 us, -16 % of the the growth rule frame.

the learned arm is slower than the engine rule (368.98 against 336.80 us per frame). The largest per-frame difference is the subtree rebuilds: 297.95 against 263.79 us, +10 % of the the engine rule frame.

## Reported arms (never gated; time against the engine rule, pooled over the held paths)

| tier | arm | time / engine (pooled) | CI upper | SAH / engine (median) |
|---|---|---:|---:|---:|
| T100k | always_refit | 0.2387 | 0.3046 | 1.0450 |
| T100k | interval_8 | 1.9771 | 2.3806 | 0.9879 |
| T100k | growth | 0.5263 | 0.7547 | 1.0102 |
| T250k | always_refit | 0.1697 | 0.1932 | 1.0786 |
| T250k | interval_8 | 1.5035 | 1.7084 | 1.0004 |
| T250k | growth | 1.1744 | 1.3409 | 0.9967 |
| T500k | always_refit | 0.1271 | 0.1593 | 1.1914 |
| T500k | interval_8 | 1.2971 | 1.5994 | 1.0257 |
| T500k | growth | 1.1306 | 1.3508 | 1.0002 |

## Inference of the same network, one frame of candidate rows (reported, never gated)

- rows: 31; CPU scalar inference inside the tool (profile pass): 0.4601 us per frame.
- GPU (NVIDIA GeForce RTX 3080 Laptop GPU): p50 210.6000 us, p95 236.1150 us, input in and answer out inside each call.
- Faster at this batch size: CPU. The gated path stays the CPU inference inside the tool.


## What this does not say

- The denominators are the growth rule (tau chosen on the calibration paths) and the engine rule.
- Group boxes are cubes of side sqrt(area) around idea 79's centroid; the motion is synthetic (idea 118's).
- Labels come from live trees at three growth thresholds; the network is trained on the GPU and its inference is the CPU tool's.
- Quick runs use one mesh pair, one seed and 3 timed rounds; never a verdict.
