# 76_fair_knn_lookup - gate summary (full run)

gate: for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.

Gate declared before any code or run (plan_enhance_top_ideas.md section 2, the same sentence for ideas 73 to 76).

## Gate (per mesh; the gated arm is deterministic, one row per mesh)

| mesh | k | beta | lam | pooled ratio vs SAH | CI lower | CI upper | panel beaten | gate |
|---|---:|---|---:|---:|---:|---:|---|---|
| high_depth_complexity | 15 | 1 | 0.0 | 0.9694 | 0.9635 | 0.9750 | 8 of 8 | pass |
| elongated_diagonal | 5 | 0.5 | 0.5 | 0.9950 | 0.9927 | 0.9970 | 6 of 8 | pass |
| ellipsoid_cluster | 5 | 1 | 2.0 | 0.9547 | 0.9521 | 0.9576 | 8 of 8 | pass |
| curved_torus | 1 | 0.5 | 2.0 | 1.0020 | 0.9990 | 1.0052 | 5 of 8 | fail |
| suzane_lvl_1 | 3 | 0.5 | 0.0 | 0.9477 | 0.9412 | 0.9543 | 7 of 8 | pass |
| bunny | 5 | 1 | 2.0 | 0.9949 | 0.9932 | 0.9964 | 6 of 8 | pass |
| dragon_res4 | 3 | 1 | 2.0 | 0.9722 | 0.9664 | 0.9779 | 8 of 8 | pass |
| dragon_res3 | 3 | 1 | 0.0 | 0.9868 | 0.9836 | 0.9900 | 8 of 8 | pass |
| crytek_sponza | 1 | 0.5 | 0.0 | 0.9179 | 0.9144 | 0.9213 | 6 of 8 | pass |

## Reported, never gated (cap holdout, same views and rays)

| mesh | best constant | oracle | winner vote (5) | classifier, worst of 3 seeds | classifier CI | lookup vs classifier | lookup vs classifier CI | best panel member | ratio vs best member | rank among panel + lookup |
|---|---:|---:|---:|---:|---|---:|---|---|---:|---|
| high_depth_complexity | 1.0630 | 0.8464 | 0.9547 | 0.9774 (seed 42) | [0.9752, 0.9799] | 0.9918 | [0.9843, 0.9986] | default-sah | 0.9694 | 1 of 9 |
| elongated_diagonal | 1.0000 | 0.9928 | 0.9941 | 0.9945 (seed 7) | [0.9922, 0.9967] | 1.0004 | [0.9995, 1.0016] | tinybvh | 1.0275 | 3 of 9 |
| ellipsoid_cluster | 0.9931 | 0.9511 | 0.9552 | 0.9517 (seed 1337) | [0.9498, 0.9536] | 1.0032 | [1.0013, 1.0054] | tinybvh | 0.9606 | 1 of 9 |
| curved_torus | 1.0001 | 0.9959 | 1.0054 | 1.0131 (seed 42) | [1.0084, 1.0180] | 0.9890 | [0.9853, 0.9924] | uniform-grid | 1.1285 | 4 of 9 |
| suzane_lvl_1 | 0.9894 | 0.9406 | 0.9532 | 0.9577 (seed 42) | [0.9481, 0.9676] | 0.9896 | [0.9826, 0.9956] | uniform-grid | 1.2389 | 2 of 9 |
| bunny | 1.0000 | 0.9866 | 0.9950 | 1.0017 (seed 7) | [0.9991, 1.0047] | 0.9932 | [0.9893, 0.9966] | tinybvh | 1.0057 | 3 of 9 |
| dragon_res4 | 0.9759 | 0.9686 | 0.9723 | 0.9732 (seed 1337) | [0.9677, 0.9788] | 0.9990 | [0.9977, 1.0003] | bvh-index | 0.9849 | 1 of 9 |
| dragon_res3 | 0.9846 | 0.9801 | 0.9867 | 0.9880 (seed 7) | [0.9847, 0.9915] | 0.9988 | [0.9964, 1.0011] | bvh-index | 0.9990 | 1 of 9 |
| crytek_sponza | 0.9192 | 0.9174 | 0.9192 | 0.9192 (seed 1337) | [0.9156, 0.9229] | 0.9985 | [0.9969, 0.9998] | uniform-grid | 1.8081 | 3 of 9 |

## Per-shell ratios (pooled cost / pooled SAH, cap holdout)

| mesh | arm | shell 0 | shell 1 | shells 2 to 5 (each) |
|---|---|---|---|---|
| high_depth_complexity | lookup | 0.9939 | 0.9543 | 2: 0.9400, 3: 0.9396, 4: 0.9745, 5: 0.9917 |
| high_depth_complexity | vote | 0.9910 | 0.9410 | 2: 0.8804, 3: 0.9285, 4: 0.9727, 5: 0.9917 |
| high_depth_complexity | classifier_worst | 0.9910 | 0.9986 | 2: 0.8993, 3: 0.9285, 4: 0.9727, 5: 0.9911 |
| high_depth_complexity | constant | 1.0719 | 1.0668 | 2: 1.0553, 3: 1.0329, 4: 1.0134, 5: 1.0040 |
| elongated_diagonal | lookup | 0.9938 | 0.9950 | 2: 0.9953, 3: 0.9958, 4: 1.0005, 5: 0.9999 |
| elongated_diagonal | vote | 0.9922 | 0.9941 | 2: 0.9952, 3: 0.9961, 4: 1.0008, 5: 1.0024 |
| elongated_diagonal | classifier_worst | 0.9931 | 0.9947 | 2: 0.9949, 3: 0.9958, 4: 1.0001, 5: 1.0007 |
| elongated_diagonal | constant | 1.0000 | 1.0000 | 2: 1.0000, 3: 1.0000, 4: 1.0000, 5: 1.0000 |
| ellipsoid_cluster | lookup | 0.9381 | 0.9635 | 2: 0.9675, 3: 0.9805, 4: 0.9906, 5: 0.9981 |
| ellipsoid_cluster | vote | 0.9394 | 0.9638 | 2: 0.9654, 3: 0.9805, 4: 0.9916, 5: 0.9987 |
| ellipsoid_cluster | classifier_worst | 0.9336 | 0.9625 | 2: 0.9640, 3: 0.9773, 4: 0.9898, 5: 0.9962 |
| ellipsoid_cluster | constant | 0.9874 | 0.9992 | 2: 0.9952, 3: 0.9967, 4: 0.9966, 5: 0.9995 |
| curved_torus | lookup | 1.0059 | 0.9991 | 2: 0.9981, 3: 0.9989, 4: 1.0009, 5: 1.0037 |
| curved_torus | vote | 1.0060 | 1.0072 | 2: 1.0014, 3: 1.0011, 4: 1.0039, 5: 0.9950 |
| curved_torus | classifier_worst | 1.0163 | 1.0136 | 2: 1.0077, 3: 1.0040, 4: 1.0065, 5: 0.9971 |
| curved_torus | constant | 1.0001 | 1.0000 | 2: 1.0001, 3: 0.9999, 4: 1.0000, 5: 1.0000 |
| suzane_lvl_1 | lookup | 0.9237 | 0.9625 | 2: 0.9794, 3: 0.9871, 4: 0.9974, 5: 0.9987 |
| suzane_lvl_1 | vote | 0.9333 | 0.9651 | 2: 0.9791, 3: 0.9878, 4: 0.9972, 5: 1.0005 |
| suzane_lvl_1 | classifier_worst | 0.9408 | 0.9677 | 2: 0.9785, 3: 0.9880, 4: 0.9955, 5: 1.0012 |
| suzane_lvl_1 | constant | 0.9894 | 0.9891 | 2: 0.9881, 3: 0.9893, 4: 0.9933, 5: 0.9983 |
| bunny | lookup | 0.9938 | 0.9946 | 2: 0.9979, 3: 0.9980, 4: 0.9981, 5: 1.0001 |
| bunny | vote | 0.9942 | 0.9936 | 2: 0.9983, 3: 1.0007, 4: 0.9983, 5: 1.0009 |
| bunny | classifier_worst | 1.0040 | 0.9999 | 2: 0.9993, 3: 0.9964, 4: 0.9992, 5: 1.0004 |
| bunny | constant | 1.0000 | 1.0000 | 2: 1.0000, 3: 1.0000, 4: 1.0000, 5: 1.0000 |
| dragon_res4 | lookup | 0.9653 | 0.9755 | 2: 0.9813, 3: 0.9863, 4: 0.9893, 5: 0.9981 |
| dragon_res4 | vote | 0.9653 | 0.9753 | 2: 0.9814, 3: 0.9873, 4: 0.9920, 5: 0.9992 |
| dragon_res4 | classifier_worst | 0.9651 | 0.9793 | 2: 0.9807, 3: 0.9874, 4: 0.9877, 5: 0.9985 |
| dragon_res4 | constant | 0.9698 | 0.9797 | 2: 0.9830, 3: 0.9872, 4: 0.9875, 5: 0.9975 |
| dragon_res3 | lookup | 0.9828 | 0.9886 | 2: 0.9930, 3: 0.9960, 4: 0.9958, 5: 1.0002 |
| dragon_res3 | vote | 0.9825 | 0.9874 | 2: 0.9952, 3: 0.9980, 4: 0.9975, 5: 1.0010 |
| dragon_res3 | classifier_worst | 0.9822 | 0.9931 | 2: 0.9937, 3: 0.9982, 4: 0.9944, 5: 1.0006 |
| dragon_res3 | constant | 0.9801 | 0.9873 | 2: 0.9903, 3: 0.9952, 4: 0.9932, 5: 0.9991 |
| crytek_sponza | lookup | 0.9042 | 0.9277 | 2: 0.9336, 3: 0.9452, 4: 0.9680, 5: 0.9869 |
| crytek_sponza | vote | 0.9069 | 0.9277 | 2: 0.9336, 3: 0.9452, 4: 0.9680, 5: 0.9847 |
| crytek_sponza | classifier_worst | 0.9069 | 0.9277 | 2: 0.9336, 3: 0.9452, 4: 0.9680, 5: 0.9847 |
| crytek_sponza | constant | 0.9069 | 0.9277 | 2: 0.9336, 3: 0.9452, 4: 0.9680, 5: 0.9847 |

## Interleaved (reported, never gated; tuned and fitted on interleaved training rows)

| mesh | k | beta | lam | train views | held-out views | lookup ratio vs SAH | best constant | constant ratio |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| high_depth_complexity | 3 | 0.5 | 0.0 | 1296 | 144 | 0.9523 | plane 0 | 1.0000 |
| elongated_diagonal | 1 | 0.5 | 2.0 | 1296 | 144 | 0.9925 | plane 0 | 1.0000 |
| ellipsoid_cluster | 3 | 0.5 | 0.0 | 1296 | 144 | 0.9568 | plane 70 | 0.9841 |
| curved_torus | 3 | 0.5 | 8.0 | 1296 | 144 | 0.9741 | plane 0 | 1.0000 |
| suzane_lvl_1 | 3 | 0.5 | 0.0 | 1296 | 144 | 0.9686 | plane 130 | 0.9844 |
| bunny | 1 | 0.5 | 0.5 | 1296 | 144 | 0.9903 | plane 0 | 1.0000 |
| dragon_res4 | 15 | 0.5 | 2.0 | 1296 | 144 | 0.9670 | plane 18 | 0.9792 |
| dragon_res3 | 3 | 1 | 8.0 | 1296 | 144 | 0.9817 | plane 19 | 0.9917 |
| crytek_sponza | 1 | 0.5 | 0.0 | 1296 | 144 | 0.9329 | plane 83 | 0.9393 |

## Not charged

| mesh | fit views | stored cost bytes | tree rebuilds | inference |
|---|---:|---:|---:|---|
| high_depth_complexity | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |
| elongated_diagonal | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |
| ellipsoid_cluster | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |
| curved_torus | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |
| suzane_lvl_1 | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |
| bunny | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |
| dragon_res4 | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |
| dragon_res3 | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |
| crytek_sponza | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |

## Chosen settings (inner-cap tuning, 15 % of training directions)

- high_depth_complexity: k=15, beta=1, lam=0.0 (inner-cap pooled 0.9942, 80 settings tried)
- elongated_diagonal: k=5, beta=0.5, lam=0.5 (inner-cap pooled 0.9897, 80 settings tried)
- ellipsoid_cluster: k=5, beta=1, lam=2.0 (inner-cap pooled 0.9731, 80 settings tried)
- curved_torus: k=1, beta=0.5, lam=2.0 (inner-cap pooled 0.9888, 80 settings tried)
- suzane_lvl_1: k=3, beta=0.5, lam=0.0 (inner-cap pooled 0.9692, 80 settings tried)
- bunny: k=5, beta=1, lam=2.0 (inner-cap pooled 0.9944, 80 settings tried)
- dragon_res4: k=3, beta=1, lam=2.0 (inner-cap pooled 0.9724, 80 settings tried)
- dragon_res3: k=3, beta=1, lam=0.0 (inner-cap pooled 0.9834, 80 settings tried)
- crytek_sponza: k=1, beta=0.5, lam=0.0 (inner-cap pooled 0.9382, 80 settings tried)

## Skipped meshes

- none

## What this does not say

- Counted cost only. Nothing is timed; wall-clock seconds in the stage outputs only drive the skip rule.
- Sponza views are exterior only. Panel comparison is on jitter 0.
- The idea 57 replay metric is not reproduced.
- Idea 15's nearest-anchor numbers are local-perturbation results; they are not this lookup.
- The classifier arm is reported from costVector on the cap views (worst seed), not from ONNX scoring.
- Quick runs measure the three cheapest meshes and are never a verdict.
