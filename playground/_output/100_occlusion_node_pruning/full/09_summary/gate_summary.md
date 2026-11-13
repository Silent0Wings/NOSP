# 100_occlusion_node_pruning - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of the node-pruning network (its kept tree nodes' groups, then exact back-face culling at the view's camera position) / that of exact back-face culling at the camera position alone, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

Gate declared 2026-11-13 by the owner in the goal (round 50), before any run (plan_occlusion_node_pruning.md section 2).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_backface < 1 and ci_upper_vs_backface < 1: 3/3 pass).

| tier | meshes | net / back-face (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.9686 | 0.9651 | 0.9720 | 1.0001 | 0.073 % | pass |
| T250k | 3 | 0.9004 | 0.8957 | 0.9034 | 0.9999 | 0.034 % | pass |
| T500k | 3 | 0.8195 | 0.8087 | 0.8301 | 1.0001 | 0.048 % | pass |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). N = 512 draws per query, order seed 20261300.

## Per tier, reported with the gate

| tier | net / full (worst seed) | back-face / full |
|---|---:|---:|
| T100k | 0.6003 | 0.6197 |
| T250k | 0.5205 | 0.5847 |
| T500k | 0.5037 | 0.6225 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | net / back-face (worst seed) | kept triangles: full, back-face, net (mean of seeds), idea 96's net | resident GB |
|---|---|---:|---:|---|---:|---:|
| T100k_3 | T100k | 86431 | 0.5958 | 86431, 52076, 28893, 24140 | 0.03 |
| T100k_1 | T100k | 92507 | 1.0000 | 92507, 59593, 58798, 32093 | 0.03 |
| T100k_2 | T100k | 120414 | 0.9686 | 120414, 67531, 64626, 67416 | 0.04 |
| T250k_3 | T250k | 202027 | 0.9049 | 202027, 107721, 96294, 101699 | 0.07 |
| T250k_2 | T250k | 208739 | 0.8723 | 208739, 119935, 103124, 93912 | 0.07 |
| T250k_1 | T250k | 210815 | 0.9004 | 210815, 116274, 103109, 107649 | 0.07 |
| T500k_3 | T500k | 402375 | 0.7667 | 402375, 258635, 195994, 210044 | 0.14 |
| T500k_1 | T500k | 403068 | 0.8195 | 403068, 232573, 186127, 177593 | 0.14 |
| T500k_2 | T500k | 439678 | 0.8913 | 439678, 265104, 233736, 244412 | 0.15 |

## Walk, inference and holes per mesh (reported, never gated; held-out far cap views)

| mesh | seed | nodes tested (mean) | nodes | ONNX inference us per view (median) | hole share (pooled) | hole share (worst view) |
|---|---:|---:|---:|---:|---:|---:|
| T100k_3 | 1337 | 1166.4 | 2743 | 132.9 | 0.00271 | 0.02500 |
| T100k_3 | 2024 | 1153.5 | 2743 | 75.4 | 0.00235 | 0.02041 |
| T100k_3 | 7 | 1277.9 | 2743 | 70.5 | 0.00054 | 0.01087 |
| T100k_1 | 1337 | 2927.0 | 2927 | 70.7 | 0.00000 | 0.00000 |
| T100k_1 | 2024 | 2921.3 | 2927 | 69.3 | 0.00000 | 0.00000 |
| T100k_1 | 7 | 2884.0 | 2927 | 69.6 | 0.00019 | 0.00833 |
| T100k_2 | 1337 | 3219.1 | 3803 | 84.8 | 0.00407 | 0.01601 |
| T100k_2 | 2024 | 3212.5 | 3803 | 83.6 | 0.00520 | 0.01935 |
| T100k_2 | 7 | 3287.8 | 3803 | 81.5 | 0.00290 | 0.01187 |
| T250k_3 | 1337 | 5643.9 | 6353 | 121.5 | 0.00083 | 0.00688 |
| T250k_3 | 2024 | 5618.2 | 6353 | 116.1 | 0.00087 | 0.00501 |
| T250k_3 | 7 | 5709.3 | 6353 | 145.2 | 0.00072 | 0.00688 |
| T250k_2 | 1337 | 5830.6 | 6567 | 124.9 | 0.00111 | 0.00575 |
| T250k_2 | 2024 | 5938.7 | 6567 | 186.5 | 0.00088 | 0.00580 |
| T250k_2 | 7 | 5817.9 | 6567 | 142.8 | 0.00102 | 0.00575 |
| T250k_1 | 1337 | 6051.9 | 6629 | 135.2 | 0.00131 | 0.00581 |
| T250k_1 | 2024 | 5993.4 | 6629 | 138.9 | 0.00123 | 0.00442 |
| T250k_1 | 7 | 5943.7 | 6629 | 131.2 | 0.00140 | 0.00543 |
| T500k_3 | 1337 | 8388.4 | 12615 | 241.6 | 0.00194 | 0.00765 |
| T500k_3 | 2024 | 8534.0 | 12615 | 263.7 | 0.00134 | 0.00574 |
| T500k_3 | 7 | 8386.6 | 12615 | 292.2 | 0.00179 | 0.00901 |
| T500k_1 | 1337 | 10793.0 | 12635 | 258.6 | 0.00095 | 0.00504 |
| T500k_1 | 2024 | 10796.8 | 12635 | 262.9 | 0.00109 | 0.00631 |
| T500k_1 | 7 | 10237.2 | 12635 | 272.2 | 0.00179 | 0.00757 |
| T500k_2 | 1337 | 12485.4 | 13777 | 312.1 | 0.00083 | 0.00476 |
| T500k_2 | 2024 | 12222.0 | 13777 | 303.4 | 0.00127 | 0.00476 |
| T500k_2 | 7 | 12192.1 | 13777 | 367.3 | 0.00118 | 0.00476 |

## What this does not say

- The gate's denominator is exact back-face culling at the camera position, which a renderer can do on the GPU for free; the gain must come from the occlusion the network finds.
- The network sees only the camera position: a moving object or a changed mesh needs new labels and training.
- One laptop and GPU model (RTX 3080 Laptop), the default material, a fixed 1024 x 1024 target, hot buffers.
- The ONNX time is CPU, Python, one call per view; it is reported, not added to the GPU time.
- Holes are reported as raw data, not a caveat (owner round 45).
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
