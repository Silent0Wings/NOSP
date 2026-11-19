# 68_model_tree_onion_cache - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3): pooled merged cost / pooled SAH cost on the held-out views < 1, and the upper end of its 95 % cell-cluster bootstrap CI < 1

Gate declared in .ignore/implementation/plan_merge_ideas_66_70.md (owner round 11), before any run.

**Verdict: FAIL - 0/3 meshes pass**

| mesh | merged / SAH [95 % CI] | gate | model only / SAH | hit rate | d_max per seed | held-out views per seed | degenerate (merged / model) |
|---|---:|---|---:|---:|---|---:|---|
| bunny | 1.02000 [1.01811, 1.02196] | fail | 1.02021 | 0.81771 | 0.1115 / 0.1164 / 0.1459 | 256 / 256 / 256 | 0 / 0 |
| dragon_res4 | 1.00069 [0.99801, 1.00345] | fail | 1.00054 | 0.58333 | 0.1100 / 0.1164 / 0.1077 | 256 / 256 / 256 | 0 / 0 |
| dragon_res3 | 1.00689 [1.00492, 1.00892] | fail | 1.00699 | 0.66536 | 0.1069 / 0.1164 / 0.1459 | 256 / 256 / 256 | 0 / 0 |

## Per seed (reported, not gated)

| mesh | seed | merged / SAH | model only / SAH | hit rate | calibration views | cache views |
|---|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 1.02094 | 1.02055 | 0.73438 | 115 | 653 |
| bunny | 7 | 1.01897 | 1.01952 | 0.85156 | 115 | 653 |
| bunny | 42 | 1.02010 | 1.02055 | 0.86719 | 115 | 653 |
| dragon_res4 | 1337 | 1.00454 | 1.00471 | 0.57031 | 115 | 653 |
| dragon_res4 | 7 | 1.00068 | 0.99959 | 0.91016 | 115 | 653 |
| dragon_res4 | 42 | 0.99687 | 0.99733 | 0.26953 | 115 | 653 |
| dragon_res3 | 1337 | 1.00862 | 1.00868 | 0.17578 | 115 | 653 |
| dragon_res3 | 7 | 1.00634 | 1.00631 | 0.89844 | 115 | 653 |
| dragon_res3 | 42 | 1.00570 | 1.00599 | 0.92188 | 115 | 653 |

## What this does not say

- A hit reuses another view's tree, so the cost of a hit is measured on the held-out view, not assumed.
- d_max is chosen on training views only, from 10 quantiles; the held-out views never choose it.
- The key is the raw join of the unit direction and the log distance; its parts carry no weight.
- The baseline is SAH. The model's own tree is reported beside it, and it is the miss rule.
- Counted costs only: no build time, memory or cache size is counted.
