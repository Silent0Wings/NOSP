# 68_model_tree_onion_cache - gate summary (quick run)

gate: for every mesh (bunny, dragon_res4, dragon_res3): pooled merged cost / pooled SAH cost on the held-out views < 1, and the upper end of its 95 % cell-cluster bootstrap CI < 1

Gate declared in .ignore/implementation/plan_merge_ideas_66_70.md (owner round 11), before any run.

**Verdict: FAIL - 0/3 meshes pass**

| mesh | merged / SAH [95 % CI] | gate | model only / SAH | hit rate | d_max per seed | held-out views per seed | degenerate (merged / model) |
|---|---:|---|---:|---:|---|---:|---|
| bunny | 1.00364 [0.99130, 1.02117] | fail | 1.00642 | 0.27778 | 0.6442 / 0.6442 / 0.6442 | 6 / 6 / 6 | 0 / 0 |
| dragon_res4 | 1.00902 [0.99302, 1.02514] | fail | 1.01302 | 0.44444 | 0.6442 / 0.6459 / 0.6478 | 6 / 6 / 6 | 0 / 0 |
| dragon_res3 | 1.00187 [0.99253, 1.00893] | fail | 1.00516 | 0.44444 | 0.6442 / 0.6442 / 0.6478 | 6 / 6 / 6 | 0 / 0 |

## Per seed (reported, not gated)

| mesh | seed | merged / SAH | model only / SAH | hit rate | calibration views | cache views |
|---|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 1.01103 | 1.01767 | 0.33333 | 3 | 21 |
| bunny | 7 | 1.00454 | 1.00812 | 0.16667 | 3 | 21 |
| bunny | 42 | 0.99536 | 0.99346 | 0.33333 | 3 | 21 |
| dragon_res4 | 1337 | 1.01771 | 1.01978 | 0.16667 | 3 | 21 |
| dragon_res4 | 7 | 1.01907 | 1.02244 | 0.50000 | 3 | 21 |
| dragon_res4 | 42 | 0.99027 | 0.99684 | 0.66667 | 3 | 21 |
| dragon_res3 | 1337 | 0.99895 | 1.00463 | 0.33333 | 3 | 21 |
| dragon_res3 | 7 | 1.01328 | 1.01204 | 0.33333 | 3 | 21 |
| dragon_res3 | 42 | 0.99337 | 0.99881 | 0.66667 | 3 | 21 |

## What this does not say

- A hit reuses another view's tree, so the cost of a hit is measured on the held-out view, not assumed.
- d_max is chosen on training views only, from 10 quantiles; the held-out views never choose it.
- The key is the raw join of the unit direction and the log distance; its parts carry no weight.
- The baseline is SAH. The model's own tree is reported beside it, and it is the miss rule.
- Counted costs only: no build time, memory or cache size is counted.
