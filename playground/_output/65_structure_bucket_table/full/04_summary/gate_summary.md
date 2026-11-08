# 65_structure_bucket_table - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3) and every split (interleaved, cap_holdout): pooled table cost / pooled best-single-structure cost on the held-out views <= 0.97

Gate declared by the owner on 2026-11-08 (owner_decisions.md, round 10), before any code or run.

| mesh | split | best single | table / best single [95 % CI] | gate | table / SAH | per-view ceiling / best single | empty cells | held-out views |
|---|---|---|---:|---|---:|---:|---:|---:|
| bunny | interleaved | `tinybvh` | 0.94842 [0.93643, 0.95937] | pass | 0.89293 | 0.94294 | 0 | 1200 |
| bunny | cap_holdout | `uniform-grid` | 0.85882 [0.85178, 0.86560] | pass | 0.93423 | 0.85879 | 12 | 900 |
| dragon_res4 | interleaved | `tinybvh` | 0.97127 [0.96402, 0.97824] | fail | 0.93467 | 0.96499 | 0 | 1200 |
| dragon_res4 | cap_holdout | `tinybvh` | 0.99726 [0.99624, 0.99817] | fail | 0.97444 | 0.99655 | 12 | 900 |
| dragon_res3 | interleaved | `tinybvh` | 0.99610 [0.99448, 0.99747] | fail | 0.78477 | 0.99002 | 0 | 1200 |
| dragon_res3 | cap_holdout | `tinybvh` | 0.99456 [0.99326, 0.99578] | fail | 0.81103 | 0.99339 | 12 | 900 |

## Time-priced reading (reported, not gated)

- bunny, interleaved: table / best single, each structure's counted cost at idea 55's recorded time per unit: 1.18074
- bunny, cap_holdout: table / best single, each structure's counted cost at idea 55's recorded time per unit: 0.54748
- dragon_res4 and dragon_res3: **not timed**. `spp_build_timer` has no mesh option.

## What this does not say

- The structures' memory and their one-time build are not counted.
- The per-view ceiling is found by trying everything on the same views; the table cannot exceed it.
- The baseline is one of the table's own choices. SAH is reported beside it.
