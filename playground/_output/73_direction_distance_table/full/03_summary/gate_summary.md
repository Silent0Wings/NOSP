# 73_direction_distance_table - gate summary (full run)

gate: for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.

Gate declared before any code or run (plan_enhance_top_ideas.md, section 2; owner rounds 14 and 15).

**Result: FAIL - 8/9 meshes pass** (every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and panel_beaten_fraction > 0.5: 8/9 pass)

## Per mesh, every reported column

| mesh | triangles | cap_views | cap_directions | gate | ratio_vs_sah | ci_upper | panel_beaten | panel_members | panel_beaten_fraction | rank_among_panel | best_member | ratio_vs_best_member | constant_vs_sah | constant_cell | oracle_vs_sah | direction_only_vs_sah | direction_only_ci_upper | six_band_vs_sah | six_band_ci_upper | fill_rule | table_keys | table_filled_keys | table_distinct_trees | shell_0 | shell_1 | shell_2 | shell_3 | shell_4 | shell_5 | panel_beaten_names |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| high_depth_complexity | 192 | 216 | 36 | pass | 0.955029 | 0.965150 | 8 | 8 | 1.000000 | 1 | default-sah | 0.955029 | 1.063029 | 72 | 0.846421 | 0.962599 | 0.974147 | 0.954171 | 0.963929 | nearest | 288 | 36 | 10 | 0.977341 | 0.951680 | 0.891717 | 0.940834 | 0.977802 | 0.992714 | default-sah;flatbvh-sah;tinybvh;bvh-index;uniform-grid;rtree;pca-oriented;lbvh |
| elongated_diagonal | 260 | 216 | 36 | pass | 0.994153 | 0.996220 | 6 | 8 | 0.750000 | 3 | tinybvh | 1.026653 | 1.000000 | 25 | 0.992796 | 0.994059 | 0.996136 | 0.994393 | 0.996377 | nearest | 288 | 36 | 11 | 0.992214 | 0.993951 | 0.995564 | 0.997364 | 1.000735 | 1.000161 | default-sah;flatbvh-sah;uniform-grid;rtree;pca-oriented;lbvh |
| ellipsoid_cluster | 720 | 216 | 36 | pass | 0.961448 | 0.966175 | 8 | 8 | 1.000000 | 1 | tinybvh | 0.967337 | 0.993115 | 70 | 0.951051 | 0.957958 | 0.962555 | 0.961582 | 0.966348 | nearest | 288 | 36 | 13 | 0.950217 | 0.967915 | 0.966538 | 0.980033 | 0.990075 | 0.996710 | default-sah;flatbvh-sah;tinybvh;bvh-index;uniform-grid;rtree;pca-oriented;lbvh |
| curved_torus | 768 | 216 | 36 | fail | 1.004484 | 1.007810 | 5 | 8 | 0.625000 | 4 | uniform-grid | 1.131306 | 1.000059 | 126 | 0.995901 | 1.014920 | 1.017888 | 1.004441 | 1.007757 | nearest | 288 | 36 | 17 | 1.006522 | 1.004354 | 1.000641 | 1.000505 | 1.000608 | 1.000961 | flatbvh-sah;tinybvh;rtree;pca-oriented;lbvh |
| suzane_lvl_1 | 1968 | 216 | 36 | pass | 0.954995 | 0.963223 | 7 | 8 | 0.875000 | 2 | uniform-grid | 1.248431 | 0.989355 | 130 | 0.940573 | 0.956660 | 0.965401 | 0.955146 | 0.963382 | nearest | 288 | 36 | 23 | 0.935736 | 0.966761 | 0.980170 | 0.987473 | 0.994392 | 1.000281 | default-sah;flatbvh-sah;tinybvh;bvh-index;rtree;pca-oriented;lbvh |
| bunny | 4968 | 216 | 36 | pass | 0.995872 | 0.997649 | 6 | 8 | 0.750000 | 3 | tinybvh | 1.006725 | 0.999529 | 73 | 0.986567 | 0.998943 | 1.001639 | 0.995890 | 0.997724 | nearest | 288 | 36 | 39 | 0.996258 | 0.992882 | 0.999733 | 0.999257 | 0.999230 | 1.001489 | default-sah;flatbvh-sah;uniform-grid;rtree;pca-oriented;lbvh |
| dragon_res4 | 11102 | 216 | 36 | pass | 0.973109 | 0.979207 | 8 | 8 | 1.000000 | 1 | bvh-index | 0.985743 | 0.975925 | 18 | 0.968622 | 0.973100 | 0.978414 | 0.973219 | 0.979281 | nearest | 288 | 36 | 32 | 0.966488 | 0.975684 | 0.982525 | 0.987100 | 0.990579 | 0.998641 | default-sah;flatbvh-sah;tinybvh;bvh-index;uniform-grid;rtree;pca-oriented;lbvh |
| dragon_res3 | 47794 | 216 | 36 | pass | 0.987253 | 0.990390 | 8 | 8 | 1.000000 | 1 | bvh-index | 0.999402 | 0.984643 | 19 | 0.980063 | 0.984647 | 0.987320 | 0.987518 | 0.990714 | nearest | 288 | 36 | 29 | 0.982778 | 0.989537 | 0.993998 | 0.996842 | 0.994897 | 1.001262 | default-sah;flatbvh-sah;tinybvh;bvh-index;uniform-grid;rtree;pca-oriented;lbvh |
| crytek_sponza | 262000 | 216 | 36 | pass | 0.918663 | 0.922034 | 6 | 8 | 0.750000 | 3 | uniform-grid | 1.809687 | 0.919210 | 83 | 0.917424 | 0.919210 | 0.922880 | 0.918675 | 0.922056 | nearest | 288 | 36 | 10 | 0.905814 | 0.927683 | 0.933594 | 0.945169 | 0.967955 | 0.984744 | default-sah;flatbvh-sah;tinybvh;rtree;pca-oriented;lbvh |

Gated arm: table keyed by (cube cell, band), bands shell 0 | shell 1 | shells 2-5. `direction_only` is idea 57's form (cube cell only); `six_band` is keyed by cell and each of the six shells. `constant` is the best training constant; `oracle` the cheapest finite candidate per view. `shell_0` .. `shell_5` are the gated arm's pooled ratios per shell on the cap. Reported, never gated.

## Reported, not gated: interleaved split

The gated recipe refitted on the interleaved training rows (parts.train + parts.val) and scored on its interleaved held-out rows (parts.test). Not gated.

| mesh | train views | held-out views | gated / SAH [95 % CI] | best constant / SAH [95 % CI] | fill rule |
|---|---:|---:|---:|---:|---|
| high_depth_complexity | 1296 | 144 | 0.9604 [0.9292, 0.9851] | 1.0000 [1.0000, 1.0000] | nearest |
| elongated_diagonal | 1296 | 144 | 0.9923 [0.9867, 0.9968] | 1.0000 [1.0000, 1.0000] | nearest |
| ellipsoid_cluster | 1296 | 144 | 0.9597 [0.9562, 0.9634] | 0.9841 [0.9806, 0.9875] | nearest |
| curved_torus | 1296 | 144 | 0.9786 [0.9658, 0.9892] | 1.0000 [1.0000, 1.0000] | constant |
| suzane_lvl_1 | 1296 | 144 | 0.9707 [0.9638, 0.9771] | 0.9844 [0.9793, 0.9888] | nearest |
| bunny | 1296 | 144 | 0.9903 [0.9842, 0.9962] | 1.0008 [0.9995, 1.0023] | nearest |
| dragon_res4 | 1296 | 144 | 0.9674 [0.9597, 0.9746] | 0.9792 [0.9727, 0.9853] | nearest |
| dragon_res3 | 1296 | 144 | 0.9817 [0.9770, 0.9859] | 0.9917 [0.9865, 0.9975] | constant |
| crytek_sponza | 1296 | 144 | 0.9335 [0.9199, 0.9546] | 0.9393 [0.9285, 0.9532] | nearest |

## Not charged

- Lookup: one array index per view. Table: 288 entries x 8 bytes = 2304 bytes. Fit: from training rows, not timed. No model, no tool, no inference.

## Skipped meshes

- none

## What this does not say

- Counted cost only (Ct 1.0, Ci 1.2); nothing is timed. Panel comparison is on jitter 0.
- Sponza views are exterior only.
- The table is fitted and filled on training views only; the cap is scored once per arm.
- Quick runs measure the three cheapest meshes; their result is a wiring check, not a result.
