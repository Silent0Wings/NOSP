# 74_averaged_soft_classifier - gate summary (quick run)

gate: for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.

Gate declared before any code or run (.ignore/implementation/plan_enhance_top_ideas.md section 2).

| mesh | worst-seed ratio / SAH | CI upper | panel beaten | best panel member | vs best member |
|---|---:|---:|---:|---|---:|
| high_depth_complexity | 0.9964 | 0.9975 | 1.000 | default-sah | 0.9964 |
| elongated_diagonal | 0.9940 | 0.9960 | 0.750 | tinybvh | 1.0265 |
| ellipsoid_cluster | 1.0050 | 1.0123 | 0.625 | tinybvh | 1.0112 |

**Verdict: FAIL - 2/3 meshes pass**

## Reported beside the gate, never gated (per mesh and seed; cap views, jitter-0 rays)

- high_depth_complexity/1337 tau 0.003: gated 0.9964; hard_ce 1.0000 [1.0000, 1.0000] (beats 8 of 8); soft_j0 0.9964 [0.9954, 0.9976] (beats 8 of 8); idea69 1.0000 [1.0000, 1.0000] (beats 8 of 8); constant 1.0630 [1.0580, 1.0688] (beats 4 of 8); oracle 0.8464 [0.8205, 0.8699] (beats 8 of 8); per-shell gated 0: 0.9940, 1: 0.9973, 2: 0.9992, 3: 1.0003, 4: 1.0000, 5: 0.9989
- high_depth_complexity gated arm, worst seed: rank among the panel 1; panel members beaten: ['default-sah', 'flatbvh-sah', 'tinybvh', 'bvh-index', 'uniform-grid', 'rtree', 'pca-oriented', 'lbvh']
- elongated_diagonal/1337 tau 0.003: gated 0.9940; hard_ce 0.9977 [0.9957, 0.9994] (beats 6 of 8); soft_j0 0.9941 [0.9921, 0.9960] (beats 6 of 8); idea69 1.0000 [1.0000, 1.0000] (beats 6 of 8); constant 1.0000 [1.0000, 1.0000] (beats 6 of 8); oracle 0.9928 [0.9907, 0.9948] (beats 6 of 8); per-shell gated 0: 0.9922, 1: 0.9940, 2: 0.9950, 3: 0.9955, 4: 1.0006, 5: 1.0010
- elongated_diagonal gated arm, worst seed: rank among the panel 3; panel members beaten: ['default-sah', 'flatbvh-sah', 'uniform-grid', 'rtree', 'pca-oriented', 'lbvh']
- ellipsoid_cluster/1337 tau 0.003: gated 1.0050; hard_ce 1.0117 [1.0075, 1.0164] (beats 5 of 8); soft_j0 1.0068 [1.0006, 1.0128] (beats 5 of 8); idea69 1.0185 [1.0151, 1.0228] (beats 5 of 8); constant 0.9931 [0.9913, 0.9948] (beats 8 of 8); oracle 0.9511 [0.9489, 0.9528] (beats 8 of 8); per-shell gated 0: 1.0157, 1: 1.0007, 2: 0.9876, 3: 0.9903, 4: 0.9939, 5: 0.9978
- ellipsoid_cluster gated arm, worst seed: rank among the panel 4; panel members beaten: ['flatbvh-sah', 'uniform-grid', 'rtree', 'pca-oriented', 'lbvh']

## Interleaved split (reported, not gated; worst seed, scored from costVector)

| mesh | held-out views | gated recipe / SAH | best constant / SAH |
|---|---:|---:|---:|
| high_depth_complexity | 144 | 0.9576 | 1.0000 |
| elongated_diagonal | 144 | 0.9925 | 1.0000 |
| ellipsoid_cluster | 144 | 0.9585 | 0.9841 |

## Skipped meshes

- none

## Not charged

- Nothing is timed. Counted cost only (Ct * box tests + Ci * triangle tests).
- Inference (one 40-wide network forward pass) is not charged.
- Tool run time for the averaged labels, training time and memory are not charged.
