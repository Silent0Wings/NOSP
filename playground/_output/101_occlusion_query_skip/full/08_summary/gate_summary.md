# 101_occlusion_query_skip - gate summary (full run)

gate: for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the GPU plus CPU time of the occlusion pass (a depth pre-pass of the previous view's visible groups, then one GL_ANY_SAMPLES_PASSED query per tested node box, read back level by level, then the kept groups drawn) with the learned skip (nodes with keep_prob above tau_hi taken as visible and below tau_lo as hidden, not queried) / the same pass querying every node the walk reaches < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the full query pass timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Holes (visible groups taken as hidden) are reported only.

Gate declared 2026-11-13 by the owner in the goal (round 50), before any run (plan_occlusion_query_skip.md section 2).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_allquery < 1 and ci_upper_vs_allquery < 1: 3/3 pass).

| tier | meshes | (learned pass) / (query-every-node pass), pooled, worst seed | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.4506 | 0.4461 | 0.4560 | 0.9990 | 0.095 % | pass |
| T250k | 3 | 0.4958 | 0.4900 | 0.5022 | 0.9997 | 0.071 % | pass |
| T500k | 3 | 0.5662 | 0.5597 | 0.5731 | 0.9995 | 0.085 % | pass |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). N = 20 timed rounds per query arm, order seed 20261301.

## Per mesh (reported, never gated)

| mesh | tier | triangles | queries per view: allquery, learned (each seed) | kept triangles: allquery, learned (mean of seeds) | worst-seed ratio | hole share (pooled, per seed) |
|---|---|---:|---|---|---:|---|
| T100k_3 | T100k | 86431 | 1258.6; 0.0, 0.0, 0.0 | 34554, 86431 | 0.6931 | 0.00606, 0.00461, 0.00479 |
| T100k_1 | T100k | 92507 | 2364.4; 0.0, 0.0, 0.0 | 60821, 92507 | 0.4506 | 0.00130, 0.00153, 0.00165 |
| T100k_2 | T100k | 120414 | 3600.1; 0.0, 0.0, 0.0 | 98759, 120414 | 0.4240 | 0.00632, 0.00812, 0.00462 |
| T250k_3 | T250k | 202027 | 5435.6; 0.0, 0.0, 0.0 | 141612, 202027 | 0.4958 | 0.00403, 0.00327, 0.00358 |
| T250k_2 | T250k | 208739 | 5579.0; 0.0, 0.0, 0.0 | 147082, 208739 | 0.4983 | 0.00343, 0.00243, 0.00296 |
| T250k_1 | T250k | 210815 | 5838.0; 0.0, 0.0, 0.0 | 154940, 210815 | 0.4811 | 0.00223, 0.00217, 0.00240 |
| T500k_3 | T500k | 402375 | 9003.6; 0.0, 0.0, 0.0 | 244006, 402375 | 0.6091 | 0.00760, 0.00575, 0.00661 |
| T500k_1 | T500k | 403068 | 9779.1; 0.0, 0.0, 0.0 | 260381, 403068 | 0.5662 | 0.00353, 0.00375, 0.00450 |
| T500k_2 | T500k | 439678 | 12209.9; 0.0, 0.0, 0.0 | 331204, 439678 | 0.5039 | 0.00317, 0.00394, 0.00332 |

## Band thresholds and inference per mesh (reported, never gated)

| mesh | seed | tau_lo | tau_hi | ONNX inference us per view (median) | groups reached (mean) | hole share (worst view) |
|---|---:|---:|---:|---:|---:|---:|
| T100k_3 | 1337 | 0.00932094 | 0.872549 | 71.4 | 323.9 of 1372 | 0.03361 |
| T100k_3 | 2024 | 0.00757921 | 0.863087 | 70.3 | 332.1 of 1372 | 0.03226 |
| T100k_3 | 7 | 0.015163 | 0.884902 | 70.3 | 341.7 of 1372 | 0.02521 |
| T100k_1 | 1337 | 0.00533715 | 0.941316 | 85.9 | 1054.1 of 1464 | 0.01250 |
| T100k_1 | 2024 | 0.00293922 | 0.946265 | 155.0 | 1066.6 of 1464 | 0.01667 |
| T100k_1 | 7 | 0.017887 | 0.931292 | 101.1 | 944.4 of 1464 | 0.01250 |
| T100k_2 | 1337 | 0.0160286 | 0.947668 | 143.2 | 1110.5 of 1902 | 0.01892 |
| T100k_2 | 2024 | 0.0131709 | 0.955166 | 128.0 | 1097.4 of 1902 | 0.02492 |
| T100k_2 | 7 | 0.00847813 | 0.943069 | 89.4 | 1147.8 of 1902 | 0.01632 |
| T250k_3 | 1337 | 0.0177863 | 0.92558 | 207.4 | 1960.1 of 3177 | 0.01676 |
| T250k_3 | 2024 | 0.0172791 | 0.91855 | 177.9 | 1994.3 of 3177 | 0.01546 |
| T250k_3 | 7 | 0.0196996 | 0.922675 | 154.2 | 1962.0 of 3177 | 0.01289 |
| T250k_2 | 1337 | 0.0174652 | 0.931044 | 176.8 | 2191.3 of 3284 | 0.01408 |
| T250k_2 | 2024 | 0.0104548 | 0.940643 | 214.9 | 2304.6 of 3284 | 0.00958 |
| T250k_2 | 7 | 0.0221756 | 0.932028 | 179.2 | 2179.1 of 3284 | 0.00935 |
| T250k_1 | 1337 | 0.0156414 | 0.946395 | 169.6 | 2312.6 of 3315 | 0.00811 |
| T250k_1 | 2024 | 0.0159082 | 0.949182 | 190.4 | 2268.4 of 3315 | 0.00920 |
| T250k_1 | 7 | 0.0132871 | 0.945836 | 198.3 | 2187.3 of 3315 | 0.00814 |
| T500k_3 | 1337 | 0.0183961 | 0.900924 | 437.5 | 2659.9 of 6308 | 0.03004 |
| T500k_3 | 2024 | 0.0147449 | 0.893915 | 390.3 | 2712.0 of 6308 | 0.01745 |
| T500k_3 | 7 | 0.0172165 | 0.888512 | 296.5 | 2670.1 of 6308 | 0.02523 |
| T500k_1 | 1337 | 0.0163556 | 0.924245 | 310.1 | 3604.4 of 6318 | 0.01387 |
| T500k_1 | 2024 | 0.0191579 | 0.924539 | 290.9 | 3540.6 of 6318 | 0.00994 |
| T500k_1 | 7 | 0.015724 | 0.916991 | 295.4 | 3310.1 of 6318 | 0.01181 |
| T500k_2 | 1337 | 0.014091 | 0.919297 | 349.7 | 4443.3 of 6889 | 0.00951 |
| T500k_2 | 2024 | 0.0163573 | 0.9213 | 356.8 | 4263.7 of 6889 | 0.01152 |
| T500k_2 | 7 | 0.0120125 | 0.917527 | 340.0 | 4259.4 of 6889 | 0.00832 |

## What this does not say

- The CPU and GPU parts are added, as if they never overlapped; a real frame overlaps them.
- The timed pass is one isolated view at a time, hot caches, one mesh resident; it is not a frame.
- The ONNX time is CPU, Python, one call per view; it is reported, not added to the pass time.
- The thresholds come from idea 100's held-out poses; a new scene or a moving object needs new labels.
- One laptop and GPU model (RTX 3080 Laptop). Holes are reported as raw data, not a caveat (owner round 45).
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
