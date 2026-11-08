# 67_model_tree_bucket_table - gate summary (quick run)

gate: for every mesh (bunny, dragon_res4, dragon_res3): pooled merged cost / pooled SAH cost on the held-out views < 1, and the upper end of its 95 % cell-cluster bootstrap CI < 1

Gate declared in .ignore/implementation/plan_merge_ideas_66_70.md, section 67 (owner round 11), before any run.

| mesh | seed | merged / SAH | model's own tree / SAH | merged / own | degenerate (merged / own) | filled / empty cells | candidates | held-out views |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 1.04063 | 1.01767 | 1.02256 | 0 / 0 | 24 / 72 | 24 | 6 |
| bunny | 7 | 1.00262 | 1.00812 | 0.99455 | 0 / 0 | 24 / 72 | 24 | 6 |
| dragon_res4 | 1337 | 1.03353 | 1.01978 | 1.01348 | 0 / 0 | 24 / 72 | 24 | 6 |
| dragon_res4 | 7 | 1.01759 | 1.02244 | 0.99526 | 0 / 0 | 24 / 72 | 24 | 6 |
| dragon_res3 | 1337 | 1.00795 | 1.00463 | 1.00330 | 0 / 0 | 24 / 72 | 24 | 6 |
| dragon_res3 | 7 | 1.01982 | 1.01204 | 1.00769 | 0 / 0 | 24 / 72 | 24 | 6 |

**Verdict: FAIL - 0/3 meshes pass**

| mesh | merged / SAH, pooled over seeds [95 % cell-cluster CI] | gate |
|---|---:|---|
| bunny | 1.02162 [1.01016, 1.03484] | fail |
| dragon_res4 | 1.02556 [1.00725, 1.04156] | fail |
| dragon_res3 | 1.01389 [0.99669, 1.03251] | fail |

seeds: [1337, 7], held-out views per seed: 6, tree levels: 2, cells: 96.

Only the gate column decides. Per-seed and model-only ratios are reported, not gated.

## What this does not say

- Costs are counted by nosp_pred_eval, not timed.
- The 96 cells are cut from view directions; the table cannot choose a tree per view.
- Candidates come from the training views only; held-out views are never in a fit.
- SAH is the tree the tool rebuilds, and it is outside the candidate set (no empty trees).
- A degenerate view has a split refused by the tool: SAH from that node down.
