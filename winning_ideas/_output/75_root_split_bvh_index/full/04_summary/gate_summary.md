# 75_root_split_bvh_index - gate summary (full run)

gate: for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.

Gate declared before any code or run (plan_enhance_top_ideas.md section 2).

Gated arm: a per-view root picked by idea 76's kNN on the joined-tree cost matrix; a rejected plane costs the plain bvh-index tree. The gate's baseline is the default SAH.

| mesh | ratio vs SAH | CI upper | panel beaten | gate |
|---|---:|---:|---:|---|
| high_depth_complexity | 0.944338 | 0.951359 | 1.000000 | pass |
| elongated_diagonal | 0.985280 | 0.988701 | 0.875000 | pass |
| ellipsoid_cluster | 0.981083 | 0.983430 | 1.000000 | pass |
| curved_torus | 0.953011 | 0.954248 | 0.875000 | pass |
| suzane_lvl_1 | 0.943942 | 0.950491 | 0.875000 | pass |
| bunny | 0.974318 | 0.976726 | 1.000000 | pass |
| dragon_res4 | 0.967223 | 0.971255 | 1.000000 | pass |
| dragon_res3 | 0.976058 | 0.979275 | 1.000000 | pass |
| crytek_sponza | 0.845223 | 0.849284 | 0.875000 | pass |

## Reported arms on cap_holdout (ratio to plain bvh-index; not gated)

| mesh | static root | plane | gated kNN | oracle over joined | plain vs SAH | kNN (k, beta, lam) | rejected picks |
|---|---:|---:|---:|---:|---:|---|---:|
| high_depth_complexity | 1.045030 | 72 | 0.928349 | 0.832090 | 1.017223 | (1, 0.5, 0.0) | 0.000000 |
| elongated_diagonal | 1.007359 | 24 | 0.997321 | 0.991442 | 0.987927 | (3, 1.0, 8.0) | 0.004630 |
| ellipsoid_cluster | 1.000000 | 0 | 0.984377 | 0.969196 | 0.996653 | (15, 0.5, 8.0) | 0.050926 |
| curved_torus | 1.000062 | 126 | 0.998181 | 0.997996 | 0.954748 | (3, 0.5, 8.0) | 0.481481 |
| suzane_lvl_1 | 1.013539 | 130 | 0.981668 | 0.967298 | 0.961569 | (5, 0.5, 0.0) | 0.208333 |
| bunny | 1.000000 | 0 | 0.980607 | 0.973907 | 0.993587 | (1, 0.5, 0.5) | 0.055556 |
| dragon_res4 | 0.994703 | 27 | 0.979781 | 0.973844 | 0.987183 | (9, 2.0, 2.0) | 0.000000 |
| dragon_res3 | 0.988821 | 19 | 0.988070 | 0.981935 | 0.987843 | (3, 1.0, 0.5) | 0.055556 |
| crytek_sponza | 1.000000 | 0 | 0.956940 | 0.953479 | 0.883256 | (1, 0.5, 0.5) | 0.375000 |

## Gated arm against the panel (reported)

| mesh | rank among panel | panel members beaten | best member | gated vs best member |
|---|---:|---|---|---:|
| high_depth_complexity | 1 | default-sah, flatbvh-sah, tinybvh, bvh-index, uniform-grid, rtree, pca-oriented, lbvh | default-sah | 0.944338 |
| elongated_diagonal | 2 | default-sah, flatbvh-sah, bvh-index, uniform-grid, rtree, pca-oriented, lbvh | tinybvh | 1.017490 |
| ellipsoid_cluster | 1 | default-sah, flatbvh-sah, tinybvh, bvh-index, uniform-grid, rtree, pca-oriented, lbvh | tinybvh | 0.987092 |
| curved_torus | 2 | default-sah, flatbvh-sah, tinybvh, bvh-index, rtree, pca-oriented, lbvh | uniform-grid | 1.073334 |
| suzane_lvl_1 | 2 | default-sah, flatbvh-sah, tinybvh, bvh-index, rtree, pca-oriented, lbvh | uniform-grid | 1.233980 |
| bunny | 1 | default-sah, flatbvh-sah, tinybvh, bvh-index, uniform-grid, rtree, pca-oriented, lbvh | tinybvh | 0.984936 |
| dragon_res4 | 1 | default-sah, flatbvh-sah, tinybvh, bvh-index, uniform-grid, rtree, pca-oriented, lbvh | bvh-index | 0.979781 |
| dragon_res3 | 1 | default-sah, flatbvh-sah, tinybvh, bvh-index, uniform-grid, rtree, pca-oriented, lbvh | bvh-index | 0.988070 |
| crytek_sponza | 2 | default-sah, flatbvh-sah, tinybvh, bvh-index, rtree, pca-oriented, lbvh | uniform-grid | 1.665016 |

## Per-shell ratio to the default SAH, gated arm on cap_holdout (reported)

| mesh | shell 0 | shell 1 | shell 2 | shell 3 | shell 4 | shell 5 |
|---|---:|---:|---:|---:|---:|---:|
| high_depth_complexity | 0.976383 | 0.930810 | 0.875153 | 0.929063 | 0.972905 | 0.992540 |
| elongated_diagonal | 0.983105 | 0.982932 | 0.986612 | 0.992689 | 0.995870 | 1.000307 |
| ellipsoid_cluster | 0.988562 | 0.975388 | 0.965787 | 0.978435 | 0.990147 | 0.997730 |
| curved_torus | 0.935342 | 0.961947 | 0.968238 | 0.975753 | 0.988655 | 0.996003 |
| suzane_lvl_1 | 0.927388 | 0.952377 | 0.964699 | 0.976328 | 0.989571 | 0.997230 |
| bunny | 0.970866 | 0.974407 | 0.979467 | 0.984618 | 0.991957 | 0.995723 |
| dragon_res4 | 0.960340 | 0.970537 | 0.974620 | 0.981124 | 0.987706 | 0.998107 |
| dragon_res3 | 0.970608 | 0.978261 | 0.983845 | 0.987616 | 0.991588 | 1.000312 |
| crytek_sponza | 0.824348 | 0.853882 | 0.877531 | 0.904246 | 0.943624 | 0.976236 |

## Interleaved split (reported, not gated)

Tuned and fitted on the interleaved split's training rows, scored on its held-out rows.

| mesh | ratio vs SAH | ratio vs plain bvh-index | kNN (k, beta, lam) |
|---|---:|---:|---|
| high_depth_complexity | 0.951171 | 0.920335 | (5, 0.5, 0.0) |
| elongated_diagonal | 0.976509 | 0.982455 | (3, 0.5, 8.0) |
| ellipsoid_cluster | 0.969255 | 0.975507 | (1, 0.5, 0.0) |
| curved_torus | 0.948236 | 0.980469 | (9, 1.0, 8.0) |
| suzane_lvl_1 | 0.955785 | 0.981168 | (1, 0.5, 0.0) |
| bunny | 0.968405 | 0.982674 | (5, 2.0, 0.0) |
| dragon_res4 | 0.957940 | 0.972739 | (5, 0.5, 2.0) |
| dragon_res3 | 0.969487 | 0.985634 | (9, 2.0, 8.0) |
| crytek_sponza | 0.908805 | 0.965441 | (9, 0.5, 0.0) |

## Parity and rejected planes

| mesh | plain vs idea 72 (|ratio-1|) | rejected cells | rejected cells differing from the dataset |
|---|---:|---:|---:|
| high_depth_complexity | 0.000e+00 | 5760 | 0 |
| elongated_diagonal | 0.000e+00 | 24480 | 0 |
| ellipsoid_cluster | 0.000e+00 | 25920 | 0 |
| curved_torus | 0.000e+00 | 25920 | 0 |
| suzane_lvl_1 | 0.000e+00 | 53280 | 0 |
| bunny | 0.000e+00 | 46080 | 0 |
| dragon_res4 | 0.000e+00 | 59040 | 0 |
| dragon_res3 | 0.000e+00 | 60480 | 0 |
| crytek_sponza | 0.000e+00 | 105120 | 0 |

## Skipped meshes

- none

## Not charged

- Inference: the kNN lookup is not timed or counted.
- Rebuild: 153 joined trees per mesh are built once, offline; a deployed picker would hold them all.
- Memory: up to 153 trees of (2N-1) x 40 B each.

## What this does not say

- Counted cost only. Nothing is timed.
- Sponza views are exterior only.
- The panel comparison is on jitter 0, the same views and rays as idea 72.
- Quick runs measure a few small meshes and are never a verdict.
