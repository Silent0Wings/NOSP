# 66_classifier_bucket_table - gate summary (quick run)

gate: for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 training seeds: on the held-out unseen directions (cap_holdout), pooled table cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

Gate fixed in .ignore/implementation/plan_merge_ideas_66_70.md, section 66, before any run.

**Verdict: FAIL - 0/3 meshes pass**

## Gated: cap_holdout, unseen directions outside the training region

| mesh | worst seed table / SAH [95 % CI] | worst seed CI upper | gate |
|---|---:|---:|---|
| bunny | 1.05502 | 1.06859 | fail |
| dragon_res4 | 1.04663 | 1.06898 | fail |
| dragon_res3 | 1.03804 | 1.07333 | fail |

## Per split and seed. cap_holdout is gated; interleaved is reported, not gated

| mesh | split | seed | table / SAH [95 % CI] | classifier / SAH | constant / SAH | views | directions | rejected table picks |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| bunny | cap_holdout | 1337 | 1.00000 [1.00000, 1.00000] | 1.00110 | 0.99740 | 18 | 3 | 18 |
| bunny | cap_holdout | 7 | 1.05502 [1.04518, 1.06859] | 1.05502 | 0.99740 | 18 | 3 | 0 |
| bunny | cap_holdout | 42 | 1.03353 [1.01563, 1.06518] | 1.05380 | 0.99740 | 18 | 3 | 0 |
| bunny | interleaved | 1337 | 1.00236 [1.00000, 1.00680] | 1.00370 | 1.00431 | 18 | 3 | 12 |
| bunny | interleaved | 7 | 1.05526 [1.03147, 1.08004] | 1.05526 | 1.00431 | 18 | 3 | 0 |
| bunny | interleaved | 42 | 1.06239 [1.04781, 1.07121] | 1.03691 | 1.00431 | 18 | 3 | 0 |
| dragon_res4 | cap_holdout | 1337 | 1.01516 [1.00407, 1.03139] | 1.00864 | 1.02122 | 18 | 3 | 0 |
| dragon_res4 | cap_holdout | 7 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.02122 | 18 | 3 | 18 |
| dragon_res4 | cap_holdout | 42 | 1.04663 [1.02953, 1.06898] | 1.05946 | 1.02122 | 18 | 3 | 0 |
| dragon_res4 | interleaved | 1337 | 1.01519 [1.00157, 1.03997] | 1.01609 | 0.98242 | 18 | 3 | 6 |
| dragon_res4 | interleaved | 7 | 0.99465 [0.98129, 1.00000] | 1.00543 | 0.98242 | 18 | 3 | 12 |
| dragon_res4 | interleaved | 42 | 1.04741 [1.04049, 1.05694] | 1.03081 | 0.98242 | 18 | 3 | 0 |
| dragon_res3 | cap_holdout | 1337 | 1.00737 [0.98962, 1.03314] | 1.00773 | 0.98213 | 18 | 3 | 0 |
| dragon_res3 | cap_holdout | 7 | 1.00000 [1.00000, 1.00000] | 0.99966 | 0.98213 | 18 | 3 | 18 |
| dragon_res3 | cap_holdout | 42 | 1.03804 [1.01591, 1.07333] | 1.04323 | 0.98213 | 18 | 3 | 0 |
| dragon_res3 | interleaved | 1337 | 1.02390 [1.00308, 1.06381] | 1.02402 | 1.00290 | 18 | 3 | 0 |
| dragon_res3 | interleaved | 7 | 1.00026 [1.00000, 1.00089] | 1.00545 | 1.00290 | 18 | 3 | 12 |
| dragon_res3 | interleaved | 42 | 1.03213 [1.01714, 1.05103] | 1.05723 | 1.00290 | 18 | 3 | 0 |

## What this does not show

- Cost is the frozen Ct * box + Ci * tri proxy, counted, not wall time. Inference of the classifier is not charged.
- A rejected pick costs the SAH tree's, as in idea 56.
- One trained classifier per seed, one held-out cap per mesh, fixed rays. The CI covers which directions were sampled.
- The table is fitted on the classifier's own picks, so it can differ from the classifier per view; both are reported.
- The constant cell is the table's own choice of baseline; SAH is reported beside it.
