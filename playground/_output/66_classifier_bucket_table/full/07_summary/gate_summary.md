# 66_classifier_bucket_table - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 training seeds: on the held-out unseen directions (cap_holdout), pooled table cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

Gate fixed in .ignore/implementation/plan_merge_ideas_66_70.md, section 66, before any run.

**Verdict: FAIL - 2/3 meshes pass**

## Gated: cap_holdout, unseen directions outside the training region

| mesh | worst seed table / SAH [95 % CI] | worst seed CI upper | gate |
|---|---:|---:|---|
| bunny | 0.99894 | 1.00007 | fail |
| dragon_res4 | 0.97217 | 0.97507 | pass |
| dragon_res3 | 0.98995 | 0.99226 | pass |

## Per split and seed. cap_holdout is gated; interleaved is reported, not gated

| mesh | split | seed | table / SAH [95 % CI] | classifier / SAH | constant / SAH | views | directions | rejected table picks |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| bunny | cap_holdout | 1337 | 0.99568 [0.99482, 0.99651] | 0.99459 | 0.99958 | 972 | 162 | 0 |
| bunny | cap_holdout | 7 | 0.99799 [0.99704, 0.99891] | 0.99641 | 0.99958 | 972 | 162 | 0 |
| bunny | cap_holdout | 42 | 0.99894 [0.99781, 1.00007] | 0.99773 | 0.99958 | 972 | 162 | 0 |
| bunny | interleaved | 1337 | 0.99374 [0.99084, 0.99640] | 0.98916 | 1.00029 | 648 | 108 | 0 |
| bunny | interleaved | 7 | 0.99369 [0.99093, 0.99623] | 0.98937 | 1.00029 | 648 | 108 | 0 |
| bunny | interleaved | 42 | 0.99314 [0.99034, 0.99569] | 0.98919 | 1.00029 | 648 | 108 | 0 |
| dragon_res4 | cap_holdout | 1337 | 0.97212 [0.96926, 0.97502] | 0.97320 | 0.97618 | 900 | 150 | 0 |
| dragon_res4 | cap_holdout | 7 | 0.97217 [0.96925, 0.97507] | 0.97215 | 0.97618 | 900 | 150 | 0 |
| dragon_res4 | cap_holdout | 42 | 0.97217 [0.96925, 0.97507] | 0.97254 | 0.97618 | 900 | 150 | 0 |
| dragon_res4 | interleaved | 1337 | 0.96933 [0.96619, 0.97239] | 0.96763 | 0.97882 | 600 | 100 | 0 |
| dragon_res4 | interleaved | 7 | 0.96981 [0.96664, 0.97287] | 0.96784 | 0.97882 | 600 | 100 | 0 |
| dragon_res4 | interleaved | 42 | 0.96938 [0.96623, 0.97247] | 0.96798 | 0.97882 | 600 | 100 | 0 |
| dragon_res3 | cap_holdout | 1337 | 0.98770 [0.98596, 0.98950] | 0.98784 | 0.98529 | 900 | 150 | 0 |
| dragon_res3 | cap_holdout | 7 | 0.98995 [0.98777, 0.99226] | 0.98934 | 0.98529 | 900 | 150 | 0 |
| dragon_res3 | cap_holdout | 42 | 0.98991 [0.98773, 0.99223] | 0.98835 | 0.98529 | 900 | 150 | 0 |
| dragon_res3 | interleaved | 1337 | 0.98356 [0.98124, 0.98573] | 0.98087 | 0.99155 | 600 | 100 | 0 |
| dragon_res3 | interleaved | 7 | 0.98391 [0.98160, 0.98606] | 0.98080 | 0.99155 | 600 | 100 | 0 |
| dragon_res3 | interleaved | 42 | 0.98301 [0.98068, 0.98512] | 0.98110 | 0.99155 | 600 | 100 | 0 |

## What this does not show

- Cost is the frozen Ct * box + Ci * tri proxy, counted, not wall time. Inference of the classifier is not charged.
- A rejected pick costs the SAH tree's, as in idea 56.
- One trained classifier per seed, one held-out cap per mesh, fixed rays. The CI covers which directions were sampled.
- The table is fitted on the classifier's own picks, so it can differ from the classifier per view; both are reported.
- The constant cell is the table's own choice of baseline; SAH is reported beside it.
