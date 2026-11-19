# 71_structure_kmeans_swap - gate summary (quick run)

gate: for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out unseen directions (cap_holdout), pooled k-means-pick cost / pooled best-single-structure cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

Gate written in .ignore/implementation/plan_merge_ideas_66_70.md (idea 71, round 12), before any code or run; its bound is CFG gate_bound.

Gated row per mesh: the worst of the k-means seeds on cap_holdout, for the ratio and for the upper bound of its CI.

| mesh | worst k-means / best single (gated) | worst CI upper (gated) | row ok |
|---|---:|---:|---|
| bunny | 0.93348 | 0.95964 | pass |
| dragon_res4 | 1.05280 | 1.08911 | fail |
| dragon_res3 | 1.00000 | 1.00000 | fail |

## Per split, seed (reported)

| mesh | split | seed | k-means / best single [95 % CI] | k-means / default SAH (dataset sahCost) | best single / default SAH (dataset sahCost) | per-view ceiling / best single | empty clusters | held-out views |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| bunny | interleaved | 1 | 0.98976 [0.95708, 1.02347] | 0.98731 | 0.99753 | 0.93816 | 0 | 240 |
| bunny | interleaved | 2 | 0.97468 [0.95405, 0.98918] | 0.97228 | 0.99753 | 0.93816 | 0 | 240 |
| bunny | interleaved | 3 | 0.95634 [0.92770, 0.98313] | 0.95398 | 0.99753 | 0.93816 | 0 | 240 |
| bunny | cap_holdout | 1 | 0.93348 [0.90473, 0.95964] | 1.06995 | 1.14619 | 0.86144 | 0 | 180 |
| bunny | cap_holdout | 2 | 0.91296 [0.88105, 0.93829] | 1.04642 | 1.14619 | 0.86144 | 0 | 180 |
| bunny | cap_holdout | 3 | 0.89999 [0.87274, 0.92713] | 1.03156 | 1.14619 | 0.86144 | 0 | 180 |
| dragon_res4 | interleaved | 1 | 0.99982 [0.99960, 1.00002] | 0.99982 | 1.00000 | 0.96722 | 0 | 240 |
| dragon_res4 | interleaved | 2 | 0.99784 [0.99448, 1.00083] | 0.99784 | 1.00000 | 0.96722 | 0 | 240 |
| dragon_res4 | interleaved | 3 | 0.97941 [0.96142, 0.99512] | 0.97941 | 1.00000 | 0.96722 | 0 | 240 |
| dragon_res4 | cap_holdout | 1 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99885 | 0 | 180 |
| dragon_res4 | cap_holdout | 2 | 1.05280 [1.02689, 1.08911] | 1.05280 | 1.00000 | 0.99885 | 0 | 180 |
| dragon_res4 | cap_holdout | 3 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99885 | 0 | 180 |
| dragon_res3 | interleaved | 1 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99308 | 0 | 240 |
| dragon_res3 | interleaved | 2 | 1.00058 [0.99854, 1.00249] | 1.00058 | 1.00000 | 0.99308 | 0 | 240 |
| dragon_res3 | interleaved | 3 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99308 | 0 | 240 |
| dragon_res3 | cap_holdout | 1 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99995 | 0 | 180 |
| dragon_res3 | cap_holdout | 2 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99995 | 0 | 180 |
| dragon_res3 | cap_holdout | 3 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99995 | 0 | 180 |

## Structures picked on the held-out views (share)

| mesh | split | seed | best single | picks |
|---|---|---:|---|---|
| bunny | interleaved | 1 | `tinybvh` | `tinybvh` 0.738, `uniform-grid` 0.263 |
| bunny | interleaved | 2 | `tinybvh` | `default-sah` 0.129, `tinybvh` 0.725, `uniform-grid` 0.146 |
| bunny | interleaved | 3 | `tinybvh` | `tinybvh` 0.637, `uniform-grid` 0.362 |
| bunny | cap_holdout | 1 | `uniform-grid` | `tinybvh` 0.661, `uniform-grid` 0.339 |
| bunny | cap_holdout | 2 | `uniform-grid` | `default-sah` 0.167, `tinybvh` 0.600, `uniform-grid` 0.233 |
| bunny | cap_holdout | 3 | `uniform-grid` | `default-sah` 0.083, `tinybvh` 0.606, `uniform-grid` 0.311 |
| dragon_res4 | interleaved | 1 | `default-sah` | `default-sah` 0.879, `tinybvh` 0.121 |
| dragon_res4 | interleaved | 2 | `default-sah` | `default-sah` 0.854, `tinybvh` 0.146 |
| dragon_res4 | interleaved | 3 | `default-sah` | `default-sah` 0.742, `tinybvh` 0.117, `uniform-grid` 0.142 |
| dragon_res4 | cap_holdout | 1 | `default-sah` | `default-sah` 1.000 |
| dragon_res4 | cap_holdout | 2 | `default-sah` | `default-sah` 0.733, `tinybvh` 0.167, `uniform-grid` 0.100 |
| dragon_res4 | cap_holdout | 3 | `default-sah` | `default-sah` 1.000 |
| dragon_res3 | interleaved | 1 | `default-sah` | `default-sah` 1.000 |
| dragon_res3 | interleaved | 2 | `default-sah` | `default-sah` 0.854, `tinybvh` 0.146 |
| dragon_res3 | interleaved | 3 | `default-sah` | `default-sah` 1.000 |
| dragon_res3 | cap_holdout | 1 | `default-sah` | `default-sah` 1.000 |
| dragon_res3 | cap_holdout | 2 | `default-sah` | `default-sah` 1.000 |
| dragon_res3 | cap_holdout | 3 | `default-sah` | `default-sah` 1.000 |

## Time-priced reading (reported, not gated)

- bunny, interleaved, seed 1: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 1.17130
- bunny, interleaved, seed 2: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 1.10679
- bunny, interleaved, seed 3: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 1.19240
- bunny, cap_holdout, seed 1: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 0.80241
- bunny, cap_holdout, seed 2: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 0.74006
- bunny, cap_holdout, seed 3: k-means / best single, each view's counted cost at idea 55's recorded time per unit: 0.71058
- The default SAH column is priced at flatbvh-sah's recorded time per unit.
- dragon_res4 and dragon_res3: **not timed**. `spp_build_timer` has no mesh option.

## What this does not say

- The memory of all eight structures and their one-time builds are **not counted**. A k-means pick needs every structure it can choose to be stored.
- Costs are counted composites from idea 65's recorded per-view costs, not timed (except the bunny's reading above).
- The per-view ceiling is found by trying every column on the same held-out views. No pick can beat it.
- The baseline is the best single column, chosen on the training views. The default SAH (dataset sahCost) is reported beside it, not flatbvh-sah.
- interleaved holds out whole directions too; it is reported, not gated.
