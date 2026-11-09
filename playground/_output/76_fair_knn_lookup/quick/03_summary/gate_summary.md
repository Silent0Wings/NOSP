# 76_fair_knn_lookup - gate summary (quick run)

gate: for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.

Gate declared before any code or run (plan_enhance_top_ideas.md section 2, the same sentence for ideas 73 to 76).

## Gate (per mesh; the gated arm is deterministic, one row per mesh)

| mesh | k | beta | lam | pooled ratio vs SAH | CI lower | CI upper | panel beaten | gate |
|---|---:|---|---:|---:|---:|---:|---|---|
| high_depth_complexity | 15 | 1 | 0.0 | 0.9694 | 0.9645 | 0.9750 | 8 of 8 | pass |
| elongated_diagonal | 5 | 0.5 | 0.5 | 0.9950 | 0.9927 | 0.9970 | 6 of 8 | pass |
| ellipsoid_cluster | 5 | 1 | 2.0 | 0.9547 | 0.9523 | 0.9576 | 8 of 8 | pass |

## Reported, never gated (cap holdout, same views and rays)

| mesh | best constant | oracle | winner vote (5) | classifier, worst of 3 seeds | classifier CI | lookup vs classifier | lookup vs classifier CI | best panel member | ratio vs best member | rank among panel + lookup |
|---|---:|---:|---:|---:|---|---:|---|---|---:|---|
| high_depth_complexity | 1.0630 | 0.8464 | 0.9547 | 1.0016 (seed 42) | [1.0010, 1.0024] | 0.9679 | [0.9629, 0.9725] | default-sah | 0.9694 | 1 of 9 |
| elongated_diagonal | 1.0000 | 0.9928 | 0.9941 | 1.0000 (seed 1337) | [1.0000, 1.0000] | 0.9950 | [0.9927, 0.9972] | tinybvh | 1.0275 | 3 of 9 |
| ellipsoid_cluster | 0.9931 | 0.9511 | 0.9552 | 1.0251 (seed 7) | [1.0229, 1.0275] | 0.9313 | [0.9278, 0.9344] | tinybvh | 0.9606 | 1 of 9 |

## Per-shell ratios (pooled cost / pooled SAH, cap holdout)

| mesh | arm | shell 0 | shell 1 | shells 2 to 5 (each) |
|---|---|---|---|---|
| high_depth_complexity | lookup | 0.9939 | 0.9543 | 2: 0.9400, 3: 0.9396, 4: 0.9745, 5: 0.9917 |
| high_depth_complexity | vote | 0.9910 | 0.9410 | 2: 0.8804, 3: 0.9285, 4: 0.9727, 5: 0.9917 |
| high_depth_complexity | classifier_worst | 1.0000 | 1.0000 | 2: 1.0020, 3: 1.0171, 4: 1.0154, 5: 1.0057 |
| high_depth_complexity | constant | 1.0719 | 1.0668 | 2: 1.0553, 3: 1.0329, 4: 1.0134, 5: 1.0040 |
| elongated_diagonal | lookup | 0.9938 | 0.9950 | 2: 0.9953, 3: 0.9958, 4: 1.0005, 5: 0.9999 |
| elongated_diagonal | vote | 0.9922 | 0.9941 | 2: 0.9952, 3: 0.9961, 4: 1.0008, 5: 1.0024 |
| elongated_diagonal | classifier_worst | 1.0000 | 1.0000 | 2: 1.0000, 3: 1.0000, 4: 1.0000, 5: 1.0000 |
| elongated_diagonal | constant | 1.0000 | 1.0000 | 2: 1.0000, 3: 1.0000, 4: 1.0000, 5: 1.0000 |
| ellipsoid_cluster | lookup | 0.9381 | 0.9635 | 2: 0.9675, 3: 0.9805, 4: 0.9906, 5: 0.9981 |
| ellipsoid_cluster | vote | 0.9394 | 0.9638 | 2: 0.9654, 3: 0.9805, 4: 0.9916, 5: 0.9987 |
| ellipsoid_cluster | classifier_worst | 1.0397 | 1.0195 | 2: 1.0057, 3: 1.0031, 4: 0.9999, 5: 0.9992 |
| ellipsoid_cluster | constant | 0.9874 | 0.9992 | 2: 0.9952, 3: 0.9967, 4: 0.9966, 5: 0.9995 |

## Interleaved (reported, never gated; tuned and fitted on interleaved training rows)

| mesh | k | beta | lam | train views | held-out views | lookup ratio vs SAH | best constant | constant ratio |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| high_depth_complexity | 3 | 0.5 | 0.0 | 1296 | 144 | 0.9523 | plane 0 | 1.0000 |
| elongated_diagonal | 1 | 0.5 | 2.0 | 1296 | 144 | 0.9925 | plane 0 | 1.0000 |
| ellipsoid_cluster | 3 | 0.5 | 0.0 | 1296 | 144 | 0.9568 | plane 70 | 0.9841 |

## Not charged

| mesh | fit views | stored cost bytes | tree rebuilds | inference |
|---|---:|---:|---:|---|
| high_depth_complexity | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |
| elongated_diagonal | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |
| ellipsoid_cluster | 1224 | 1498176 | 0 | not timed; the lookup reads stored counted costs |

## Chosen settings (inner-cap tuning, 15 % of training directions)

- high_depth_complexity: k=15, beta=1, lam=0.0 (inner-cap pooled 0.9942, 80 settings tried)
- elongated_diagonal: k=5, beta=0.5, lam=0.5 (inner-cap pooled 0.9897, 80 settings tried)
- ellipsoid_cluster: k=5, beta=1, lam=2.0 (inner-cap pooled 0.9731, 80 settings tried)

## Skipped meshes

- none

## What this does not say

- Counted cost only. Nothing is timed; wall-clock seconds in the stage outputs only drive the skip rule.
- Sponza views are exterior only. Panel comparison is on jitter 0.
- The idea 57 replay metric is not reproduced.
- Idea 15's nearest-anchor numbers are local-perturbation results; they are not this lookup.
- The classifier arm is reported from costVector on the cap views (worst seed), not from ONNX scoring.
- Quick runs measure the three cheapest meshes and are never a verdict.
