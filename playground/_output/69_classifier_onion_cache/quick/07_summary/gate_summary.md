# 69_classifier_onion_cache - gate summary (quick run)

gate: for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 training seeds: on the held-out unseen directions (cap_holdout), pooled merged cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

Gate frozen in .ignore/implementation/plan_merge_ideas_66_70.md (section 69, owner round 11), before any code or run.

**Verdict: FAIL - 0/3 meshes pass**

## Gated: cap_holdout

| mesh | seed | merged / SAH [95 % CI] | classifier / SAH [95 % CI] | merged / classifier [95 % CI] | hit rate | d_max | rejected merged picks |
|---|---:|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 1.00110 [0.99991, 1.00183] | 1.00110 [0.99991, 1.00183] | 1.00000 [1.00000, 1.00000] | 0.1667 | 1.43708 | 10 |
| bunny | 7 | 1.05502 [1.04736, 1.06859] | 1.05502 [1.04736, 1.06859] | 1.00000 [1.00000, 1.00000] | 0.8889 | 1.69956 | 0 |
| dragon_res4 | 1337 | 1.00864 [0.99753, 1.02002] | 1.00864 [0.99753, 1.02002] | 1.00000 [1.00000, 1.00000] | 0.0000 | none | 2 |
| dragon_res4 | 7 | 1.00000 [1.00000, 1.00000] | 1.00000 [1.00000, 1.00000] | 1.00000 [1.00000, 1.00000] | 0.5000 | 1.69956 | 18 |
| dragon_res3 | 1337 | 1.00773 [0.98962, 1.02217] | 1.00773 [0.98962, 1.02217] | 1.00000 [1.00000, 1.00000] | 0.3889 | 1.35826 | 0 |
| dragon_res3 | 7 | 0.99966 [0.99928, 1.00000] | 0.99966 [0.99928, 1.00000] | 1.00000 [1.00000, 1.00000] | 0.2778 | 1.43708 | 16 |

Best constant cell / SAH, per mesh: bunny 0.99740 [0.99522, 0.99893]; dragon_res4 1.02122 [1.01313, 1.03132]; dragon_res3 0.98213 [0.97504, 0.98830]

## Reported, not gated: interleaved

| mesh | seed | merged / SAH [95 % CI] | classifier / SAH [95 % CI] | merged / classifier [95 % CI] | hit rate | d_max | rejected merged picks |
|---|---:|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 1.00370 [1.00018, 1.01016] | 1.00370 [1.00018, 1.01016] | 1.00000 [1.00000, 1.00000] | 0.0000 | none | 12 |
| bunny | 7 | 1.05526 [1.03147, 1.07185] | 1.05526 [1.03147, 1.07185] | 1.00000 [1.00000, 1.00000] | 1.0000 | 1.87175 | 0 |
| dragon_res4 | 1337 | 1.01609 [1.00335, 1.02983] | 1.01609 [1.00335, 1.02983] | 1.00000 [1.00000, 1.00000] | 0.0000 | none | 3 |
| dragon_res4 | 7 | 1.00543 [1.00000, 1.01129] | 1.00543 [1.00000, 1.01129] | 1.00000 [1.00000, 1.00000] | 0.2222 | 1.74230 | 12 |
| dragon_res3 | 1337 | 1.02420 [1.00308, 1.04566] | 1.02402 [1.00308, 1.04566] | 1.00018 [1.00000, 1.00035] | 0.6111 | 1.74230 | 3 |
| dragon_res3 | 7 | 1.00545 [0.99781, 1.01201] | 1.00545 [0.99781, 1.01201] | 1.00000 [1.00000, 1.00000] | 0.2778 | 1.71751 | 11 |

Best constant cell / SAH, per mesh: bunny 1.00431 [1.00102, 1.00773]; dragon_res4 0.98242 [0.97560, 0.98875]; dragon_res3 1.00290 [0.98258, 1.01202]

## What this does not show

- Cost is the frozen Ct * box + Ci * tri proxy, not wall time. Inference, the lookup and the cache's memory are not charged.
- d_max is fitted on the classifier's own picks for the inner cap. Those views are training views, so the classifier has seen them: the fit is in-sample for the classifier, and held-out views play no part in it.
- A hit reuses a pick found on other directions. The bootstrap covers which directions were sampled, on one cap, fixed rays and one trained model per seed.
- A rejected pick costs the SAH tree's, as in the other arms.
