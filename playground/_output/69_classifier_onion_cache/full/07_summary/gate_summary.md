# 69_classifier_onion_cache - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 training seeds: on the held-out unseen directions (cap_holdout), pooled merged cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

Gate frozen in .ignore/implementation/plan_merge_ideas_66_70.md (section 69, owner round 11), before any code or run.

**Verdict: PASS - 3/3 meshes pass**

## Gated: cap_holdout

| mesh | seed | merged / SAH [95 % CI] | classifier / SAH [95 % CI] | merged / classifier [95 % CI] | hit rate | d_max | rejected merged picks |
|---|---:|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 0.99459 [0.99373, 0.99542] | 0.99459 [0.99373, 0.99542] | 1.00000 [1.00000, 1.00000] | 0.0000 | 0.27622 | 0 |
| bunny | 7 | 0.99641 [0.99553, 0.99729] | 0.99641 [0.99553, 0.99729] | 1.00000 [1.00000, 1.00000] | 0.0000 | 0.27622 | 0 |
| bunny | 42 | 0.99773 [0.99663, 0.99889] | 0.99773 [0.99663, 0.99890] | 1.00000 [1.00000, 1.00000] | 0.0792 | 0.34630 | 0 |
| dragon_res4 | 1337 | 0.97320 [0.97020, 0.97623] | 0.97320 [0.97020, 0.97623] | 1.00000 [1.00000, 1.00000] | 0.0467 | 0.32487 | 0 |
| dragon_res4 | 7 | 0.97215 [0.96938, 0.97487] | 0.97215 [0.96938, 0.97487] | 1.00000 [1.00000, 1.00000] | 0.0000 | none | 0 |
| dragon_res4 | 42 | 0.97255 [0.96966, 0.97543] | 0.97254 [0.96966, 0.97541] | 1.00001 [1.00000, 1.00003] | 0.0311 | 0.30343 | 0 |
| dragon_res3 | 1337 | 0.98785 [0.98616, 0.98952] | 0.98784 [0.98616, 0.98951] | 1.00001 [0.99998, 1.00005] | 0.0233 | 0.30125 | 0 |
| dragon_res3 | 7 | 0.98930 [0.98743, 0.99126] | 0.98934 [0.98747, 0.99131] | 0.99996 [0.99989, 1.00000] | 0.1367 | 0.42961 | 0 |
| dragon_res3 | 42 | 0.98835 [0.98659, 0.99016] | 0.98835 [0.98659, 0.99016] | 1.00000 [1.00000, 1.00000] | 0.0222 | 0.30125 | 0 |

Best constant cell / SAH, per mesh: bunny 0.99958 [0.99936, 0.99982]; dragon_res4 0.97618 [0.97380, 0.97860]; dragon_res3 0.98529 [0.98372, 0.98684]

## Reported, not gated: interleaved

| mesh | seed | merged / SAH [95 % CI] | classifier / SAH [95 % CI] | merged / classifier [95 % CI] | hit rate | d_max | rejected merged picks |
|---|---:|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 0.98916 [0.98646, 0.99164] | 0.98916 [0.98646, 0.99164] | 1.00000 [1.00000, 1.00000] | 0.4059 | 0.35006 | 0 |
| bunny | 7 | 0.98937 [0.98667, 0.99188] | 0.98937 [0.98667, 0.99188] | 1.00000 [1.00000, 1.00000] | 0.0000 | none | 0 |
| bunny | 42 | 0.98919 [0.98652, 0.99168] | 0.98919 [0.98652, 0.99168] | 1.00000 [1.00000, 1.00000] | 0.0000 | none | 0 |
| dragon_res4 | 1337 | 0.96765 [0.96448, 0.97067] | 0.96763 [0.96446, 0.97065] | 1.00002 [1.00000, 1.00005] | 0.4400 | 0.85253 | 0 |
| dragon_res4 | 7 | 0.96786 [0.96467, 0.97089] | 0.96784 [0.96465, 0.97086] | 1.00002 [1.00000, 1.00005] | 0.4417 | 0.83152 | 0 |
| dragon_res4 | 42 | 0.96798 [0.96478, 0.97104] | 0.96798 [0.96478, 0.97104] | 1.00000 [1.00000, 1.00000] | 0.4500 | 0.66072 | 0 |
| dragon_res3 | 1337 | 0.98087 [0.97851, 0.98314] | 0.98087 [0.97851, 0.98314] | 1.00000 [1.00000, 1.00000] | 0.4350 | 0.43944 | 0 |
| dragon_res3 | 7 | 0.98080 [0.97847, 0.98303] | 0.98080 [0.97847, 0.98303] | 1.00000 [1.00000, 1.00000] | 0.0000 | none | 0 |
| dragon_res3 | 42 | 0.98110 [0.97872, 0.98337] | 0.98110 [0.97872, 0.98337] | 1.00000 [1.00000, 1.00000] | 0.0000 | none | 0 |

Best constant cell / SAH, per mesh: bunny 1.00029 [0.99950, 1.00109]; dragon_res4 0.97882 [0.97544, 0.98209]; dragon_res3 0.99155 [0.98911, 0.99401]

## What this does not show

- Cost is the frozen Ct * box + Ci * tri proxy, not wall time. Inference, the lookup and the cache's memory are not charged.
- d_max is fitted on the classifier's own picks for the inner cap. Those views are training views, so the classifier has seen them: the fit is in-sample for the classifier, and held-out views play no part in it.
- A hit reuses a pick found on other directions. The bootstrap covers which directions were sampled, on one cap, fixed rays and one trained model per seed.
- A rejected pick costs the SAH tree's, as in the other arms.
