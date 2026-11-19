# 75_root_split_bvh_index - gate summary (quick run)

gate: for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.

Gate declared before any code or run (plan_enhance_top_ideas.md section 2).

Gated arm: a per-view root picked by idea 76's kNN on the joined-tree cost matrix; a rejected plane costs the plain bvh-index tree. The gate's baseline is the default SAH.

| mesh | ratio vs SAH | CI upper | panel beaten | gate |
|---|---:|---:|---:|---|
| high_depth_complexity | 0.944338 | 0.951359 | 1.000000 | pass |
| elongated_diagonal | 0.985280 | 0.988701 | 0.875000 | pass |
| ellipsoid_cluster | 0.981083 | 0.983430 | 1.000000 | pass |

## Reported arms on cap_holdout (ratio to plain bvh-index; not gated)

| mesh | static root | plane | gated kNN | oracle over joined | plain vs SAH | kNN (k, beta, lam) | rejected picks |
|---|---:|---:|---:|---:|---:|---|---:|
| high_depth_complexity | 1.045030 | 72 | 0.928349 | 0.832090 | 1.017223 | (1, 0.5, 0.0) | 0.000000 |
| elongated_diagonal | 1.007359 | 24 | 0.997321 | 0.991442 | 0.987927 | (3, 1.0, 8.0) | 0.004630 |
| ellipsoid_cluster | 1.000000 | 0 | 0.984377 | 0.969196 | 0.996653 | (15, 0.5, 8.0) | 0.050926 |

## Gated arm against the panel (reported)

| mesh | rank among panel | panel members beaten | best member | gated vs best member |
|---|---:|---|---|---:|
| high_depth_complexity | 1 | default-sah, flatbvh-sah, tinybvh, bvh-index, uniform-grid, rtree, pca-oriented, lbvh | default-sah | 0.944338 |
| elongated_diagonal | 2 | default-sah, flatbvh-sah, bvh-index, uniform-grid, rtree, pca-oriented, lbvh | tinybvh | 1.017490 |
| ellipsoid_cluster | 1 | default-sah, flatbvh-sah, tinybvh, bvh-index, uniform-grid, rtree, pca-oriented, lbvh | tinybvh | 0.987092 |

## Per-shell ratio to the default SAH, gated arm on cap_holdout (reported)

| mesh | shell 0 | shell 1 | shell 2 | shell 3 | shell 4 | shell 5 |
|---|---:|---:|---:|---:|---:|---:|
| high_depth_complexity | 0.976383 | 0.930810 | 0.875153 | 0.929063 | 0.972905 | 0.992540 |
| elongated_diagonal | 0.983105 | 0.982932 | 0.986612 | 0.992689 | 0.995870 | 1.000307 |
| ellipsoid_cluster | 0.988562 | 0.975388 | 0.965787 | 0.978435 | 0.990147 | 0.997730 |

## Interleaved split (reported, not gated)

Tuned and fitted on the interleaved split's training rows, scored on its held-out rows.

| mesh | ratio vs SAH | ratio vs plain bvh-index | kNN (k, beta, lam) |
|---|---:|---:|---|
| high_depth_complexity | 0.951171 | 0.920335 | (5, 0.5, 0.0) |
| elongated_diagonal | 0.976509 | 0.982455 | (3, 0.5, 8.0) |
| ellipsoid_cluster | 0.969255 | 0.975507 | (1, 0.5, 0.0) |

## Parity and rejected planes

| mesh | plain vs idea 72 (|ratio-1|) | rejected cells | rejected cells differing from the dataset |
|---|---:|---:|---:|
| high_depth_complexity | 0.000e+00 | 5760 | 0 |
| elongated_diagonal | 0.000e+00 | 24480 | 0 |
| ellipsoid_cluster | 0.000e+00 | 25920 | 0 |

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
