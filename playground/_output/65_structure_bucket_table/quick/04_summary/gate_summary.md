# 65_structure_bucket_table - gate summary (quick run)

gate: for every mesh (bunny, dragon_res4, dragon_res3) and every split (interleaved, cap_holdout): pooled table cost / pooled best-single-structure cost on the held-out views <= 0.97

Gate declared by the owner on 2026-11-08 (owner_decisions.md, round 10), before any code or run.

| mesh | split | best single | table / best single [95 % CI] | gate | table / SAH | per-view ceiling / best single | empty cells | held-out views |
|---|---|---|---:|---|---:|---:|---:|---:|
| bunny | interleaved | `tinybvh` | 0.95936 [0.87835, 1.00000] | pass | 0.90169 | 0.94792 | 72 | 36 |
| bunny | cap_holdout | `tinybvh` | 1.03971 [1.00000, 1.07898] | fail | 0.96919 | 0.99889 | 69 | 18 |
| dragon_res4 | interleaved | `tinybvh` | 0.97734 [0.93337, 1.00170] | fail | 0.94763 | 0.91433 | 72 | 36 |
| dragon_res4 | cap_holdout | `tinybvh` | 1.00000 [1.00000, 1.00000] | fail | 0.98124 | 0.99170 | 69 | 18 |
| dragon_res3 | interleaved | `tinybvh` | 0.99970 [0.99907, 1.00000] | fail | 0.77734 | 0.97506 | 72 | 36 |
| dragon_res3 | cap_holdout | `tinybvh` | 1.00477 [1.00000, 1.00925] | fail | 0.82469 | 0.99491 | 69 | 18 |

## Time-priced reading (reported, not gated)

- bunny, interleaved: table / best single, each structure's counted cost at idea 55's recorded time per unit: 1.03402
- bunny, cap_holdout: table / best single, each structure's counted cost at idea 55's recorded time per unit: 1.25507
- dragon_res4 and dragon_res3: **not timed**. `spp_build_timer` has no mesh option.

## What this does not say

- The structures' memory and their one-time build are not counted.
- The per-view ceiling is found by trying everything on the same views; the table cannot exceed it.
- The baseline is one of the table's own choices. SAH is reported beside it.
