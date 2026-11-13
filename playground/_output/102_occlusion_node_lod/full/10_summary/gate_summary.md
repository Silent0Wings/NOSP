# 102_occlusion_node_lod - gate summary (full run)

gate: for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU draw time (N = 512 draws per timer query) of the mesh with the network's level per node / that with the distance-only level rule fitted on the training views, < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, where a view whose image is below 40 dB PSNR against the full-detail render counts at the full mesh's time for that arm. Per tier, a pooled A/A control (two uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. PSNR per view is reported.

Gate declared 2026-11-13 by the owner in the goal (round 50), before any run (plan_occlusion_node_lod.md section 2).

Decision: FAIL, 0/3 tiers pass (every tier must satisfy median_ratio_vs_distance < 1 and ci_upper_vs_distance < 1: 0/3 pass).

| tier | meshes | learned / distance (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.052 % | fail |
| T250k | 3 | 0.9857 | 0.9642 | 1.0000 | 1.0004 | 0.064 % | fail |
| T500k | 3 | 1.0000 | 1.0000 | 1.0000 | 1.0002 | 0.054 % | fail |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). 512 draws per timer query, order seed 20261320; views below 40.0 dB PSNR count at the full mesh's time for that arm.

## Per tier, reported with the gate

| tier | distance / full GPU | learned / full GPU | distance A/A |
|---|---:|---:|---:|
| T100k | 0.4472 | 0.4472 | 1.0000 |
| T250k | 0.3546 | 0.3495 | 1.0004 |
| T500k | 0.3435 | 0.3435 | 1.0002 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | PSNR mean, distance (dB) | PSNR mean, learned (dB) | PSNR min, learned (dB) | views floored, learned | worst-seed ratio | full-mesh arms |
|---|---|---:|---:|---:|---:|---:|---:|---|
| T100k_3 | T100k | 86431 | 55.07 | 55.07 | 46.41 | 0 | 1.0000 | none |
| T100k_1 | T100k | 92507 | 49.90 | 49.90 | 43.16 | 0 | 1.0000 | none |
| T100k_2 | T100k | 120414 | 43.37 | 43.15 | 38.56 | 59 | 1.0103 | none |
| T250k_3 | T250k | 202027 | 48.80 | 48.63 | 40.13 | 0 | 0.9857 | none |
| T250k_2 | T250k | 208739 | 47.98 | 46.56 | 39.26 | 29 | 0.9409 | none |
| T250k_1 | T250k | 210815 | 45.66 | 45.66 | 42.14 | 0 | 1.0000 | none |
| T500k_3 | T500k | 402375 | 47.38 | 47.38 | 43.81 | 0 | 1.0000 | none |
| T500k_1 | T500k | 403068 | 46.63 | 47.28 | 42.45 | 0 | 1.1062 | none |
| T500k_2 | T500k | 439678 | 44.16 | 44.16 | 40.98 | 0 | 1.0000 | none |

## Level shares (reported, never gated)

Training labels are shares over the training poses; the arms are shares over the held-out far cap views.

| mesh | arm | level 0 | level 1 | level 2 |
|---|---|---:|---:|---:|
| T100k_3 | training labels | 1.000 | 0.000 | 0.000 |
| T100k_3 | distance | 0.000 | 0.000 | 1.000 |
| T100k_3 | learned seed 1337 | 0.000 | 0.000 | 1.000 |
| T100k_3 | learned seed 2024 | 0.000 | 0.000 | 1.000 |
| T100k_3 | learned seed 7 | 0.000 | 0.000 | 1.000 |
| T100k_1 | training labels | 1.000 | 0.000 | 0.000 |
| T100k_1 | distance | 0.000 | 0.233 | 0.767 |
| T100k_1 | learned seed 1337 | 0.000 | 0.333 | 0.667 |
| T100k_1 | learned seed 2024 | 0.000 | 0.333 | 0.667 |
| T100k_1 | learned seed 7 | 0.000 | 0.333 | 0.667 |
| T100k_2 | training labels | 0.974 | 0.004 | 0.022 |
| T100k_2 | distance | 0.103 | 0.191 | 0.706 |
| T100k_2 | learned seed 1337 | 0.011 | 0.296 | 0.694 |
| T100k_2 | learned seed 2024 | 0.013 | 0.296 | 0.691 |
| T100k_2 | learned seed 7 | 0.016 | 0.288 | 0.696 |
| T250k_3 | training labels | 0.993 | 0.002 | 0.006 |
| T250k_3 | distance | 0.000 | 0.277 | 0.723 |
| T250k_3 | learned seed 1337 | 0.000 | 0.319 | 0.681 |
| T250k_3 | learned seed 2024 | 0.000 | 0.315 | 0.685 |
| T250k_3 | learned seed 7 | 0.000 | 0.327 | 0.673 |
| T250k_2 | training labels | 0.985 | 0.002 | 0.013 |
| T250k_2 | distance | 0.000 | 0.043 | 0.957 |
| T250k_2 | learned seed 1337 | 0.000 | 0.002 | 0.998 |
| T250k_2 | learned seed 2024 | 0.000 | 0.010 | 0.990 |
| T250k_2 | learned seed 7 | 0.000 | 0.017 | 0.983 |
| T250k_1 | training labels | 0.982 | 0.003 | 0.015 |
| T250k_1 | distance | 0.000 | 0.271 | 0.729 |
| T250k_1 | learned seed 1337 | 0.000 | 0.333 | 0.667 |
| T250k_1 | learned seed 2024 | 0.000 | 0.333 | 0.667 |
| T250k_1 | learned seed 7 | 0.000 | 0.333 | 0.667 |
| T500k_3 | training labels | 0.987 | 0.002 | 0.011 |
| T500k_3 | distance | 0.000 | 0.076 | 0.924 |
| T500k_3 | learned seed 1337 | 0.000 | 0.333 | 0.667 |
| T500k_3 | learned seed 2024 | 0.000 | 0.333 | 0.667 |
| T500k_3 | learned seed 7 | 0.000 | 0.333 | 0.667 |
| T500k_1 | training labels | 0.994 | 0.002 | 0.004 |
| T500k_1 | distance | 0.000 | 0.258 | 0.742 |
| T500k_1 | learned seed 1337 | 0.000 | 0.472 | 0.528 |
| T500k_1 | learned seed 2024 | 0.000 | 0.406 | 0.594 |
| T500k_1 | learned seed 7 | 0.000 | 0.350 | 0.650 |
| T500k_2 | training labels | 0.976 | 0.004 | 0.020 |
| T500k_2 | distance | 0.000 | 0.260 | 0.740 |
| T500k_2 | learned seed 1337 | 0.000 | 0.333 | 0.667 |
| T500k_2 | learned seed 2024 | 0.000 | 0.334 | 0.666 |
| T500k_2 | learned seed 7 | 0.000 | 0.333 | 0.667 |

## What this does not say

- The draw is timed hot: one view 512 times back to back, every mesh uploaded once; the level meshes are built before the timing, so the level choice itself is not timed in the gate (the network's inference is reported in the levels stage).
- One draw per frame per mesh. The GPU rows are one laptop's (RTX 3080 Laptop).
- PSNR is measured against the full-detail render of the same view; holes are not reported here.
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
