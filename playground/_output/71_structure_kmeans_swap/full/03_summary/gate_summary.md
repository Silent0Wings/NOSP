# 71_structure_kmeans_swap - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out unseen directions (cap_holdout), pooled k-means-pick cost / pooled best-single-structure cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

Gate written in .ignore/implementation/plan_merge_ideas_66_70.md (idea 71, round 12), before any code or run; its bound is CFG gate_bound.

Gated row per mesh: the worst of the k-means seeds on cap_holdout, for the ratio and for the upper bound of its CI.

| mesh | worst k-means / best single (gated) | worst CI upper (gated) | row ok |
|---|---:|---:|---|
| bunny | 0.88587 | 0.89751 | pass |
| dragon_res4 | 1.03266 | 1.04569 | fail |
| dragon_res3 | 1.00000 | 1.00000 | fail |

## Per split, seed (reported)

| mesh | split | seed | k-means / best single [95 % CI] | k-means / default SAH (dataset sahCost) | best single / default SAH (dataset sahCost) | per-view ceiling / best single | empty clusters | held-out views |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| bunny | interleaved | 1 | 0.95279 [0.94068, 0.96404] | 0.95028 | 0.99737 | 0.94165 | 0 | 1200 |
| bunny | interleaved | 2 | 0.95285 [0.94041, 0.96434] | 0.95034 | 0.99737 | 0.94165 | 0 | 1200 |
| bunny | interleaved | 3 | 0.95178 [0.93942, 0.96309] | 0.94927 | 0.99737 | 0.94165 | 0 | 1200 |
| bunny | cap_holdout | 1 | 0.88587 [0.87415, 0.89751] | 1.02021 | 1.15166 | 0.85800 | 0 | 900 |
| bunny | cap_holdout | 2 | 0.87787 [0.86694, 0.88847] | 1.01100 | 1.15166 | 0.85800 | 0 | 900 |
| bunny | cap_holdout | 3 | 0.87155 [0.86164, 0.88151] | 1.00372 | 1.15166 | 0.85800 | 0 | 900 |
| dragon_res4 | interleaved | 1 | 0.97455 [0.96721, 0.98140] | 0.97455 | 1.00000 | 0.96708 | 0 | 1200 |
| dragon_res4 | interleaved | 2 | 0.97602 [0.96853, 0.98324] | 0.97602 | 1.00000 | 0.96708 | 0 | 1200 |
| dragon_res4 | interleaved | 3 | 0.97492 [0.96763, 0.98179] | 0.97492 | 1.00000 | 0.96708 | 0 | 1200 |
| dragon_res4 | cap_holdout | 1 | 1.02783 [1.01651, 1.04025] | 1.02783 | 1.00000 | 0.99898 | 0 | 900 |
| dragon_res4 | cap_holdout | 2 | 1.03146 [1.01993, 1.04444] | 1.03146 | 1.00000 | 0.99898 | 0 | 900 |
| dragon_res4 | cap_holdout | 3 | 1.03266 [1.02101, 1.04569] | 1.03266 | 1.00000 | 0.99898 | 0 | 900 |
| dragon_res3 | interleaved | 1 | 0.99928 [0.99868, 0.99981] | 0.99928 | 1.00000 | 0.99311 | 0 | 1200 |
| dragon_res3 | interleaved | 2 | 0.99919 [0.99856, 0.99976] | 0.99919 | 1.00000 | 0.99311 | 0 | 1200 |
| dragon_res3 | interleaved | 3 | 0.99951 [0.99894, 1.00000] | 0.99951 | 1.00000 | 0.99311 | 0 | 1200 |
| dragon_res3 | cap_holdout | 1 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99993 | 0 | 900 |
| dragon_res3 | cap_holdout | 2 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99993 | 0 | 900 |
| dragon_res3 | cap_holdout | 3 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99993 | 0 | 900 |

## Structures picked on the held-out views (share)

| mesh | split | seed | best single | picks |
|---|---|---:|---|---|
| bunny | interleaved | 1 | `tinybvh` | `default-sah` 0.135, `tinybvh` 0.576, `uniform-grid` 0.289 |
| bunny | interleaved | 2 | `tinybvh` | `default-sah` 0.106, `tinybvh` 0.516, `uniform-grid` 0.378 |
| bunny | interleaved | 3 | `tinybvh` | `default-sah` 0.117, `tinybvh` 0.514, `uniform-grid` 0.369 |
| bunny | cap_holdout | 1 | `uniform-grid` | `default-sah` 0.191, `tinybvh` 0.658, `uniform-grid` 0.151 |
| bunny | cap_holdout | 2 | `uniform-grid` | `default-sah` 0.152, `tinybvh` 0.702, `uniform-grid` 0.146 |
| bunny | cap_holdout | 3 | `uniform-grid` | `default-sah` 0.154, `tinybvh` 0.758, `uniform-grid` 0.088 |
| dragon_res4 | interleaved | 1 | `default-sah` | `default-sah` 0.742, `tinybvh` 0.170, `uniform-grid` 0.088 |
| dragon_res4 | interleaved | 2 | `default-sah` | `default-sah` 0.742, `tinybvh` 0.165, `uniform-grid` 0.093 |
| dragon_res4 | interleaved | 3 | `default-sah` | `default-sah` 0.762, `tinybvh` 0.121, `uniform-grid` 0.117 |
| dragon_res4 | cap_holdout | 1 | `default-sah` | `default-sah` 0.903, `tinybvh` 0.053, `uniform-grid` 0.043 |
| dragon_res4 | cap_holdout | 2 | `default-sah` | `default-sah` 0.838, `tinybvh` 0.111, `uniform-grid` 0.051 |
| dragon_res4 | cap_holdout | 3 | `default-sah` | `default-sah` 0.841, `tinybvh` 0.106, `uniform-grid` 0.053 |
| dragon_res3 | interleaved | 1 | `default-sah` | `default-sah` 0.937, `tinybvh` 0.063 |
| dragon_res3 | interleaved | 2 | `default-sah` | `default-sah` 0.900, `tinybvh` 0.100 |
| dragon_res3 | interleaved | 3 | `default-sah` | `default-sah` 0.932, `tinybvh` 0.068 |
| dragon_res3 | cap_holdout | 1 | `default-sah` | `default-sah` 1.000 |
| dragon_res3 | cap_holdout | 2 | `default-sah` | `default-sah` 1.000 |
| dragon_res3 | cap_holdout | 3 | `default-sah` | `default-sah` 1.000 |

## Time-priced reading (reported, not gated)

- bunny, interleaved, seed 1: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 1.16574
- bunny, interleaved, seed 2: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 1.21938
- bunny, interleaved, seed 3: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 1.18606
- bunny, cap_holdout, seed 1: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 0.66152
- bunny, cap_holdout, seed 2: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 0.63301
- bunny, cap_holdout, seed 3: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 0.60764
- The default SAH column is priced at flatbvh-sah's recorded time per unit.
- dragon_res4 and dragon_res3: **not timed**. `spp_build_timer` has no mesh option.

## What this does not say

- The memory of all eight structures and their one-time builds are **not counted**. A k-means pick needs every structure it can choose to be stored.
- Costs are counted composites from idea 65's recorded per-view costs, not timed (except the bunny's reading above).
- The per-view ceiling is found by trying every column on the same held-out views. No pick can beat it.
- The baseline is the best single column, chosen on the training views. The default SAH (dataset sahCost) is reported beside it, not flatbvh-sah.
- interleaved holds out whole directions too; it is reported, not gated.
