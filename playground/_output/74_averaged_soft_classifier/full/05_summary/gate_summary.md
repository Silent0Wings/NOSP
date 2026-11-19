# 74_averaged_soft_classifier - gate summary (full run)

gate: for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.

Gate declared before any code or run (.ignore/implementation/plan_enhance_top_ideas.md section 2).

| mesh | worst-seed ratio / SAH | CI upper | panel beaten | best panel member | vs best member |
|---|---:|---:|---:|---|---:|
| high_depth_complexity | 0.9105 | 0.9237 | 1.000 | default-sah | 0.9105 |
| elongated_diagonal | 0.9945 | 0.9966 | 0.750 | tinybvh | 1.0270 |
| ellipsoid_cluster | 0.9518 | 0.9537 | 1.000 | tinybvh | 0.9577 |
| curved_torus | 1.0037 | 1.0072 | 0.625 | uniform-grid | 1.1304 |
| suzane_lvl_1 | 0.9465 | 0.9529 | 0.875 | uniform-grid | 1.2373 |
| bunny | 0.9951 | 0.9968 | 0.750 | tinybvh | 1.0060 |
| dragon_res4 | 0.9733 | 0.9789 | 1.000 | bvh-index | 0.9859 |
| dragon_res3 | 0.9853 | 0.9885 | 1.000 | bvh-index | 0.9974 |
| crytek_sponza | 0.9192 | 0.9229 | 0.750 | uniform-grid | 1.8108 |

**Verdict: FAIL - 8/9 meshes pass**

## Reported beside the gate, never gated (per mesh and seed; cap views, jitter-0 rays)

- high_depth_complexity/1337 tau 0.003: gated 0.9054; hard_ce 0.8806 [0.8566, 0.9036] (beats 8 of 8); soft_j0 0.9048 [0.8894, 0.9197] (beats 8 of 8); idea69 0.9765 [0.9737, 0.9794] (beats 8 of 8); constant 1.0630 [1.0574, 1.0685] (beats 4 of 8); oracle 0.8464 [0.8216, 0.8713] (beats 8 of 8); per-shell gated 0: 0.9255, 1: 0.8819, 2: 0.8709, 3: 0.9285, 4: 0.9727, 5: 0.9911
- high_depth_complexity/7 tau 0.003: gated 0.8793; hard_ce 0.8933 [0.8778, 0.9089] (beats 8 of 8); soft_j0 0.8927 [0.8776, 0.9079] (beats 8 of 8); idea69 0.9766 [0.9740, 0.9793] (beats 8 of 8); constant 1.0630 [1.0574, 1.0685] (beats 4 of 8); oracle 0.8464 [0.8216, 0.8713] (beats 8 of 8); per-shell gated 0: 0.8903, 1: 0.8495, 2: 0.8709, 3: 0.9285, 4: 0.9727, 5: 0.9911
- high_depth_complexity/42 tau 0.003: gated 0.9105; hard_ce 0.8885 [0.8659, 0.9099] (beats 8 of 8); soft_j0 0.9076 [0.8926, 0.9218] (beats 8 of 8); idea69 0.9774 [0.9752, 0.9799] (beats 8 of 8); constant 1.0630 [1.0574, 1.0685] (beats 4 of 8); oracle 0.8464 [0.8216, 0.8713] (beats 8 of 8); per-shell gated 0: 0.9253, 1: 0.8967, 2: 0.8709, 3: 0.9285, 4: 0.9727, 5: 0.9911
- high_depth_complexity gated arm, worst seed: rank among the panel 1; panel members beaten: ['default-sah', 'flatbvh-sah', 'tinybvh', 'bvh-index', 'uniform-grid', 'rtree', 'pca-oriented', 'lbvh']
- elongated_diagonal/1337 tau 0.01: gated 0.9942; hard_ce 0.9944 [0.9922, 0.9966] (beats 6 of 8); soft_j0 0.9944 [0.9921, 0.9965] (beats 6 of 8); idea69 0.9945 [0.9923, 0.9966] (beats 6 of 8); constant 1.0000 [1.0000, 1.0000] (beats 6 of 8); oracle 0.9928 [0.9907, 0.9948] (beats 6 of 8); per-shell gated 0: 0.9924, 1: 0.9944, 2: 0.9948, 3: 0.9961, 4: 1.0010, 5: 1.0016
- elongated_diagonal/7 tau 0.003: gated 0.9940; hard_ce 0.9942 [0.9920, 0.9963] (beats 6 of 8); soft_j0 0.9940 [0.9918, 0.9961] (beats 6 of 8); idea69 0.9945 [0.9922, 0.9967] (beats 6 of 8); constant 1.0000 [1.0000, 1.0000] (beats 6 of 8); oracle 0.9928 [0.9907, 0.9948] (beats 6 of 8); per-shell gated 0: 0.9922, 1: 0.9940, 2: 0.9953, 3: 0.9951, 4: 1.0015, 5: 0.9999
- elongated_diagonal/42 tau 0.03: gated 0.9945; hard_ce 0.9943 [0.9921, 0.9964] (beats 6 of 8); soft_j0 0.9955 [0.9932, 0.9975] (beats 6 of 8); idea69 0.9944 [0.9922, 0.9966] (beats 6 of 8); constant 1.0000 [1.0000, 1.0000] (beats 6 of 8); oracle 0.9928 [0.9907, 0.9948] (beats 6 of 8); per-shell gated 0: 0.9927, 1: 0.9944, 2: 0.9953, 3: 0.9953, 4: 1.0006, 5: 1.0033
- elongated_diagonal gated arm, worst seed: rank among the panel 3; panel members beaten: ['default-sah', 'flatbvh-sah', 'uniform-grid', 'rtree', 'pca-oriented', 'lbvh']
- ellipsoid_cluster/1337 tau 0.03: gated 0.9518; hard_ce 0.9519 [0.9501, 0.9538] (beats 8 of 8); soft_j0 0.9519 [0.9500, 0.9538] (beats 8 of 8); idea69 0.9517 [0.9498, 0.9536] (beats 8 of 8); constant 0.9931 [0.9914, 0.9949] (beats 8 of 8); oracle 0.9511 [0.9492, 0.9529] (beats 8 of 8); per-shell gated 0: 0.9336, 1: 0.9626, 2: 0.9641, 3: 0.9778, 4: 0.9911, 5: 0.9998
- ellipsoid_cluster/7 tau 0.03: gated 0.9518; hard_ce 0.9518 [0.9499, 0.9537] (beats 8 of 8); soft_j0 0.9518 [0.9499, 0.9536] (beats 8 of 8); idea69 0.9516 [0.9497, 0.9535] (beats 8 of 8); constant 0.9931 [0.9914, 0.9949] (beats 8 of 8); oracle 0.9511 [0.9492, 0.9529] (beats 8 of 8); per-shell gated 0: 0.9336, 1: 0.9625, 2: 0.9638, 3: 0.9800, 4: 0.9882, 5: 0.9981
- ellipsoid_cluster/42 tau 0.03: gated 0.9517; hard_ce 0.9527 [0.9509, 0.9546] (beats 8 of 8); soft_j0 0.9518 [0.9499, 0.9536] (beats 8 of 8); idea69 0.9516 [0.9497, 0.9536] (beats 8 of 8); constant 0.9931 [0.9914, 0.9949] (beats 8 of 8); oracle 0.9511 [0.9492, 0.9529] (beats 8 of 8); per-shell gated 0: 0.9336, 1: 0.9623, 2: 0.9641, 3: 0.9790, 4: 0.9893, 5: 0.9968
- ellipsoid_cluster gated arm, worst seed: rank among the panel 1; panel members beaten: ['default-sah', 'flatbvh-sah', 'tinybvh', 'bvh-index', 'uniform-grid', 'rtree', 'pca-oriented', 'lbvh']
- curved_torus/1337 tau 0.003: gated 1.0030; hard_ce 1.0027 [0.9997, 1.0058] (beats 5 of 8); soft_j0 1.0037 [1.0003, 1.0071] (beats 5 of 8); idea69 1.0093 [1.0066, 1.0120] (beats 5 of 8); constant 1.0001 [0.9987, 1.0015] (beats 5 of 8); oracle 0.9959 [0.9945, 0.9972] (beats 6 of 8); per-shell gated 0: 1.0060, 1: 1.0017, 2: 0.9980, 3: 0.9995, 4: 1.0012, 5: 1.0007
- curved_torus/7 tau 0.003: gated 1.0035; hard_ce 1.0014 [0.9988, 1.0042] (beats 5 of 8); soft_j0 1.0047 [1.0012, 1.0082] (beats 5 of 8); idea69 1.0118 [1.0072, 1.0164] (beats 5 of 8); constant 1.0001 [0.9987, 1.0015] (beats 5 of 8); oracle 0.9959 [0.9945, 0.9972] (beats 6 of 8); per-shell gated 0: 1.0060, 1: 1.0035, 2: 0.9977, 3: 0.9987, 4: 0.9998, 5: 1.0001
- curved_torus/42 tau 0.003: gated 1.0037; hard_ce 1.0024 [0.9995, 1.0055] (beats 5 of 8); soft_j0 1.0040 [1.0007, 1.0074] (beats 5 of 8); idea69 1.0135 [1.0087, 1.0184] (beats 5 of 8); constant 1.0001 [0.9987, 1.0015] (beats 5 of 8); oracle 0.9959 [0.9945, 0.9972] (beats 6 of 8); per-shell gated 0: 1.0060, 1: 1.0040, 2: 0.9974, 3: 0.9993, 4: 1.0005, 5: 1.0012
- curved_torus gated arm, worst seed: rank among the panel 4; panel members beaten: ['flatbvh-sah', 'tinybvh', 'rtree', 'pca-oriented', 'lbvh']
- suzane_lvl_1/1337 tau 0.03: gated 0.9441; hard_ce 0.9492 [0.9422, 0.9561] (beats 7 of 8); soft_j0 0.9440 [0.9388, 0.9493] (beats 7 of 8); idea69 0.9531 [0.9449, 0.9614] (beats 7 of 8); constant 0.9894 [0.9858, 0.9928] (beats 5 of 8); oracle 0.9406 [0.9353, 0.9458] (beats 7 of 8); per-shell gated 0: 0.9181, 1: 0.9604, 2: 0.9770, 3: 0.9898, 4: 0.9961, 5: 0.9998
- suzane_lvl_1/7 tau 0.003: gated 0.9465; hard_ce 0.9493 [0.9428, 0.9558] (beats 7 of 8); soft_j0 0.9476 [0.9409, 0.9544] (beats 7 of 8); idea69 0.9557 [0.9481, 0.9636] (beats 7 of 8); constant 0.9894 [0.9858, 0.9928] (beats 5 of 8); oracle 0.9406 [0.9353, 0.9458] (beats 7 of 8); per-shell gated 0: 0.9234, 1: 0.9603, 2: 0.9766, 3: 0.9878, 4: 0.9947, 5: 0.9995
- suzane_lvl_1/42 tau 0.01: gated 0.9445; hard_ce 0.9497 [0.9432, 0.9562] (beats 7 of 8); soft_j0 0.9452 [0.9390, 0.9514] (beats 7 of 8); idea69 0.9577 [0.9481, 0.9676] (beats 7 of 8); constant 0.9894 [0.9858, 0.9928] (beats 5 of 8); oracle 0.9406 [0.9353, 0.9458] (beats 7 of 8); per-shell gated 0: 0.9190, 1: 0.9606, 2: 0.9769, 3: 0.9884, 4: 0.9958, 5: 0.9999
- suzane_lvl_1 gated arm, worst seed: rank among the panel 2; panel members beaten: ['default-sah', 'flatbvh-sah', 'tinybvh', 'bvh-index', 'rtree', 'pca-oriented', 'lbvh']
- bunny/1337 tau 0.003: gated 0.9946; hard_ce 0.9962 [0.9938, 0.9987] (beats 6 of 8); soft_j0 0.9961 [0.9940, 0.9983] (beats 6 of 8); idea69 0.9960 [0.9939, 0.9980] (beats 6 of 8); constant 1.0000 [1.0000, 1.0000] (beats 6 of 8); oracle 0.9866 [0.9839, 0.9890] (beats 8 of 8); per-shell gated 0: 0.9944, 1: 0.9932, 2: 0.9968, 3: 0.9967, 4: 0.9987, 5: 1.0008
- bunny/7 tau 0.003: gated 0.9940; hard_ce 0.9941 [0.9920, 0.9962] (beats 6 of 8); soft_j0 0.9965 [0.9947, 0.9984] (beats 6 of 8); idea69 1.0017 [0.9991, 1.0047] (beats 5 of 8); constant 1.0000 [1.0000, 1.0000] (beats 6 of 8); oracle 0.9866 [0.9839, 0.9890] (beats 8 of 8); per-shell gated 0: 0.9936, 1: 0.9929, 2: 0.9963, 3: 0.9979, 4: 0.9980, 5: 0.9992
- bunny/42 tau 0.01: gated 0.9951; hard_ce 0.9966 [0.9938, 0.9995] (beats 6 of 8); soft_j0 0.9953 [0.9936, 0.9971] (beats 6 of 8); idea69 0.9971 [0.9946, 0.9996] (beats 6 of 8); constant 1.0000 [1.0000, 1.0000] (beats 6 of 8); oracle 0.9866 [0.9839, 0.9890] (beats 8 of 8); per-shell gated 0: 0.9952, 1: 0.9936, 2: 0.9963, 3: 0.9979, 4: 0.9994, 5: 1.0003
- bunny gated arm, worst seed: rank among the panel 3; panel members beaten: ['default-sah', 'flatbvh-sah', 'uniform-grid', 'rtree', 'pca-oriented', 'lbvh']
- dragon_res4/1337 tau 0.01: gated 0.9725; hard_ce 0.9736 [0.9675, 0.9797] (beats 8 of 8); soft_j0 0.9727 [0.9670, 0.9783] (beats 8 of 8); idea69 0.9732 [0.9677, 0.9788] (beats 8 of 8); constant 0.9759 [0.9710, 0.9809] (beats 8 of 8); oracle 0.9686 [0.9629, 0.9744] (beats 8 of 8); per-shell gated 0: 0.9645, 1: 0.9780, 2: 0.9798, 3: 0.9871, 4: 0.9889, 5: 0.9988
- dragon_res4/7 tau 0.003: gated 0.9715; hard_ce 0.9743 [0.9683, 0.9802] (beats 8 of 8); soft_j0 0.9725 [0.9665, 0.9784] (beats 8 of 8); idea69 0.9716 [0.9660, 0.9771] (beats 8 of 8); constant 0.9759 [0.9710, 0.9809] (beats 8 of 8); oracle 0.9686 [0.9629, 0.9744] (beats 8 of 8); per-shell gated 0: 0.9641, 1: 0.9755, 2: 0.9798, 3: 0.9883, 4: 0.9876, 5: 0.9974
- dragon_res4/42 tau 0.01: gated 0.9733; hard_ce 0.9748 [0.9691, 0.9805] (beats 8 of 8); soft_j0 0.9730 [0.9675, 0.9786] (beats 8 of 8); idea69 0.9728 [0.9672, 0.9782] (beats 8 of 8); constant 0.9759 [0.9710, 0.9809] (beats 8 of 8); oracle 0.9686 [0.9629, 0.9744] (beats 8 of 8); per-shell gated 0: 0.9653, 1: 0.9787, 2: 0.9813, 3: 0.9878, 4: 0.9897, 5: 0.9987
- dragon_res4 gated arm, worst seed: rank among the panel 1; panel members beaten: ['default-sah', 'flatbvh-sah', 'tinybvh', 'bvh-index', 'uniform-grid', 'rtree', 'pca-oriented', 'lbvh']
- dragon_res3/1337 tau 0.003: gated 0.9849; hard_ce 0.9867 [0.9836, 0.9898] (beats 8 of 8); soft_j0 0.9849 [0.9819, 0.9879] (beats 8 of 8); idea69 0.9870 [0.9839, 0.9900] (beats 8 of 8); constant 0.9846 [0.9815, 0.9877] (beats 8 of 8); oracle 0.9801 [0.9770, 0.9831] (beats 8 of 8); per-shell gated 0: 0.9810, 1: 0.9863, 2: 0.9898, 3: 0.9971, 4: 0.9937, 5: 1.0026
- dragon_res3/7 tau 0.003: gated 0.9850; hard_ce 0.9849 [0.9822, 0.9876] (beats 8 of 8); soft_j0 0.9848 [0.9817, 0.9878] (beats 8 of 8); idea69 0.9881 [0.9849, 0.9915] (beats 7 of 8); constant 0.9846 [0.9815, 0.9877] (beats 8 of 8); oracle 0.9801 [0.9770, 0.9831] (beats 8 of 8); per-shell gated 0: 0.9807, 1: 0.9875, 2: 0.9894, 3: 0.9971, 4: 0.9929, 5: 1.0022
- dragon_res3/42 tau 0.003: gated 0.9853; hard_ce 0.9860 [0.9829, 0.9891] (beats 8 of 8); soft_j0 0.9852 [0.9819, 0.9885] (beats 8 of 8); idea69 0.9856 [0.9828, 0.9882] (beats 8 of 8); constant 0.9846 [0.9815, 0.9877] (beats 8 of 8); oracle 0.9801 [0.9770, 0.9831] (beats 8 of 8); per-shell gated 0: 0.9811, 1: 0.9879, 2: 0.9901, 3: 0.9959, 4: 0.9922, 5: 0.9990
- dragon_res3 gated arm, worst seed: rank among the panel 1; panel members beaten: ['default-sah', 'flatbvh-sah', 'tinybvh', 'bvh-index', 'uniform-grid', 'rtree', 'pca-oriented', 'lbvh']
- crytek_sponza/1337 tau 0.003: gated 0.9191; hard_ce 0.9186 [0.9148, 0.9225] (beats 6 of 8); soft_j0 0.9187 [0.9151, 0.9225] (beats 6 of 8); idea69 0.9192 [0.9156, 0.9229] (beats 6 of 8); constant 0.9192 [0.9156, 0.9229] (beats 6 of 8); oracle 0.9174 [0.9139, 0.9209] (beats 6 of 8); per-shell gated 0: 0.9067, 1: 0.9277, 2: 0.9336, 3: 0.9452, 4: 0.9680, 5: 0.9847
- crytek_sponza/7 tau 0.003: gated 0.9192; hard_ce 0.9220 [0.9173, 0.9269] (beats 5 of 8); soft_j0 0.9192 [0.9156, 0.9229] (beats 6 of 8); idea69 0.9192 [0.9156, 0.9229] (beats 6 of 8); constant 0.9192 [0.9156, 0.9229] (beats 6 of 8); oracle 0.9174 [0.9139, 0.9209] (beats 6 of 8); per-shell gated 0: 0.9069, 1: 0.9277, 2: 0.9336, 3: 0.9452, 4: 0.9680, 5: 0.9847
- crytek_sponza/42 tau 0.003: gated 0.9192; hard_ce 0.9177 [0.9142, 0.9212] (beats 6 of 8); soft_j0 0.9192 [0.9156, 0.9229] (beats 6 of 8); idea69 0.9192 [0.9156, 0.9229] (beats 6 of 8); constant 0.9192 [0.9156, 0.9229] (beats 6 of 8); oracle 0.9174 [0.9139, 0.9209] (beats 6 of 8); per-shell gated 0: 0.9069, 1: 0.9277, 2: 0.9336, 3: 0.9452, 4: 0.9680, 5: 0.9847
- crytek_sponza gated arm, worst seed: rank among the panel 3; panel members beaten: ['default-sah', 'flatbvh-sah', 'tinybvh', 'rtree', 'pca-oriented', 'lbvh']

## Interleaved split (reported, not gated; worst seed, scored from costVector)

| mesh | held-out views | gated recipe / SAH | best constant / SAH |
|---|---:|---:|---:|
| high_depth_complexity | 144 | 0.9509 | 1.0000 |
| elongated_diagonal | 144 | 0.9925 | 1.0000 |
| ellipsoid_cluster | 144 | 0.9573 | 0.9841 |
| curved_torus | 144 | 0.9741 | 1.0000 |
| suzane_lvl_1 | 144 | 0.9684 | 0.9844 |
| bunny | 144 | 0.9891 | 1.0000 |
| dragon_res4 | 144 | 0.9659 | 0.9792 |
| dragon_res3 | 144 | 0.9805 | 0.9917 |
| crytek_sponza | 144 | 0.9237 | 0.9393 |

## Skipped meshes

- none

## Not charged

- Nothing is timed. Counted cost only (Ct * box tests + Ci * triangle tests).
- Inference (one 40-wide network forward pass) is not charged.
- Tool run time for the averaged labels, training time and memory are not charged.
