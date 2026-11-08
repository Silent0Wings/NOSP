# 67_model_tree_bucket_table - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3): pooled merged cost / pooled SAH cost on the held-out views < 1, and the upper end of its 95 % cell-cluster bootstrap CI < 1

Gate declared in .ignore/implementation/plan_merge_ideas_66_70.md, section 67 (owner round 11), before any run.

| mesh | seed | merged / SAH | model's own tree / SAH | merged / own | degenerate (merged / own) | filled / empty cells | candidates | held-out views |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 1.01433 | 1.02055 | 0.99391 | 0 / 0 | 96 / 0 | 768 | 256 |
| bunny | 7 | 1.01198 | 1.01952 | 0.99260 | 0 / 0 | 96 / 0 | 768 | 256 |
| bunny | 42 | 1.01231 | 1.02055 | 0.99192 | 0 / 0 | 96 / 0 | 768 | 256 |
| dragon_res4 | 1337 | 0.99432 | 1.00471 | 0.98966 | 0 / 0 | 96 / 0 | 768 | 256 |
| dragon_res4 | 7 | 0.98879 | 0.99959 | 0.98920 | 0 / 0 | 96 / 0 | 768 | 256 |
| dragon_res4 | 42 | 0.98712 | 0.99733 | 0.98976 | 0 / 0 | 96 / 0 | 768 | 256 |
| dragon_res3 | 1337 | 1.00167 | 1.00868 | 0.99305 | 0 / 0 | 96 / 0 | 768 | 256 |
| dragon_res3 | 7 | 0.99844 | 1.00631 | 0.99218 | 0 / 0 | 96 / 0 | 768 | 256 |
| dragon_res3 | 42 | 0.99617 | 1.00599 | 0.99024 | 0 / 0 | 96 / 0 | 768 | 256 |

**Verdict: FAIL - 1/3 meshes pass**

| mesh | merged / SAH, pooled over seeds [95 % cell-cluster CI] | gate |
|---|---:|---|
| bunny | 1.01287 [1.01108, 1.01473] | fail |
| dragon_res4 | 0.99007 [0.98715, 0.99298] | pass |
| dragon_res3 | 0.99876 [0.99695, 1.00057] | fail |

seeds: [1337, 7, 42], held-out views per seed: 256, tree levels: 2, cells: 96.

Only the gate column decides. Per-seed and model-only ratios are reported, not gated.

## What this does not say

- Costs are counted by nosp_pred_eval, not timed.
- The 96 cells are cut from view directions; the table cannot choose a tree per view.
- Candidates come from the training views only; held-out views are never in a fit.
- SAH is the tree the tool rebuilds, and it is outside the candidate set (no empty trees).
- A degenerate view has a split refused by the tool: SAH from that node down.
