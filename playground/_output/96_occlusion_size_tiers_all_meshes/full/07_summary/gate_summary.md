# 96_occlusion_size_tiers_all_meshes - gate summary (full run)

gate: for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on all 3 of idea 95's merged meshes per tier with idea 95's trained masks, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of idea 89's network arm / that of its exact back-face arm, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (the median over the tier's meshes of two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 drawn meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Every merged mesh with a closed share of at least 50 % is drawn; idea 89's back-face hole demotion is not applied, hole shares are reported only.

Gate declared 2026-11-13 by the owner (round 48, multiple choice), before any code or run (plan_occlusion_size_tiers_all_meshes.md section 2).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_backface < 1 and ci_upper_vs_backface < 1: 3/3 pass).

| tier | meshes | triangles | net / back-face (pooled, worst seed) | CI lower | CI upper | half-width | A/A full_b / full | A/A half-width | gate |
|---|---:|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 86431 to 120414 | 0.4786 | 0.4731 | 0.4858 | 0.631 % | 0.9998 | 0.057 % | pass |
| T250k | 3 | 202027 to 210815 | 0.6897 | 0.6800 | 0.6999 | 0.996 % | 1.0000 | 0.044 % | pass |
| T500k | 3 | 402375 to 439678 | 0.6642 | 0.6587 | 0.6701 | 0.570 % | 1.0001 | 0.039 % | pass |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). N = 512 draws per query, order seed 20261246.

## Per tier, reported with the gate

| tier | net / full (worst seed) | CI upper | back-face / full | CI upper |
|---|---:|---:|---:|---:|
| T100k | 0.4040 | 0.4085 | 0.8071 | 0.8142 |
| T250k | 0.5478 | 0.5548 | 0.8074 | 0.8222 |
| T500k | 0.5458 | 0.5492 | 0.8038 | 0.8095 |

## Per mesh (reported, never gated)

| mesh | tier | members | triangles | closed share | net/back-face (worst seed) | CI upper | A/A ratio | kept triangles: full, back-face, net (mean of seeds) | idea 89's worst hole share |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| T100k_3 | T100k | 3 | 86431 | 0.7500 | 0.3803 | 0.3851 | 0.9998 | 86431, 68710, 24140 | 0.0156 |
| T100k_1 | T100k | 2 | 92507 | 0.7371 | 0.4786 | 0.4858 | 1.0002 | 92507, 76033, 32093 | 0.0102 |
| T100k_2 | T100k | 3 | 120414 | 0.8862 | 0.7889 | 0.8052 | 0.9998 | 120414, 90898, 67416 | 0.0314 |
| T250k_3 | T250k | 10 | 202027 | 0.9405 | 0.7125 | 0.7357 | 1.0004 | 202027, 160997, 101699 | 0.0205 |
| T250k_2 | T250k | 7 | 208739 | 0.8461 | 0.5985 | 0.6108 | 1.0000 | 208739, 170128, 93912 | 0.0191 |
| T250k_1 | T250k | 3 | 210815 | 0.9118 | 0.6897 | 0.6999 | 1.0000 | 210815, 164414, 107649 | 0.0151 |
| T500k_3 | T500k | 13 | 402375 | 0.7207 | 0.6642 | 0.6701 | 1.0002 | 402375, 327814, 210044 | 0.0148 |
| T500k_1 | T500k | 12 | 403068 | 0.8401 | 0.5910 | 0.6006 | 1.0000 | 403068, 315522, 177593 | 0.0124 |
| T500k_2 | T500k | 16 | 439678 | 0.8027 | 0.7216 | 0.7326 | 1.0001 | 439678, 349916, 244412 | 0.0104 |

Member lists, sha256 and the grid: the merge stage's manifest.json. Idea 89's per-mesh gate on these meshes: the mesh_summary stage's gate_summary.md (reported).

## What this does not say

- A merged mesh is a scene of separate objects on a grid (unit-sized, 10 % gaps), not one large model.
- A pooled median per tier says the typical mesh of that tier draws faster; it does not say every mesh does.
- Idea 93's per-mesh figures on its 10 largest meshes were seen before this gate.
- As idea 92: one laptop and GPU model (RTX 3080 Laptop, 8 GB), the default material, a fixed 1024 x 1024 target, hot buffers.
- Holes are reported as raw data, not a caveat (owner round 45).
- Quick runs merge the two smallest members, use one seed and 3 timed rounds, and are never a verdict.
