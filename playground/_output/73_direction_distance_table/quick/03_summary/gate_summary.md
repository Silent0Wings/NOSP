# 73_direction_distance_table - gate summary (quick run)

gate: for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.

Gate declared before any code or run (plan_enhance_top_ideas.md, section 2; owner rounds 14 and 15).

**Result: PASS - 3/3 meshes pass** (every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and panel_beaten_fraction > 0.5: 3/3 pass)

## Per mesh, every reported column

| mesh | triangles | cap_views | cap_directions | gate | ratio_vs_sah | ci_upper | panel_beaten | panel_members | panel_beaten_fraction | rank_among_panel | best_member | ratio_vs_best_member | constant_vs_sah | constant_cell | oracle_vs_sah | direction_only_vs_sah | direction_only_ci_upper | six_band_vs_sah | six_band_ci_upper | fill_rule | table_keys | table_filled_keys | table_distinct_trees | shell_0 | shell_1 | shell_2 | shell_3 | shell_4 | shell_5 | panel_beaten_names |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| high_depth_complexity | 192 | 216 | 36 | pass | 0.955029 | 0.965150 | 8 | 8 | 1.000000 | 1 | default-sah | 0.955029 | 1.063029 | 72 | 0.846421 | 0.962599 | 0.974147 | 0.954171 | 0.963929 | nearest | 288 | 36 | 10 | 0.977341 | 0.951680 | 0.891717 | 0.940834 | 0.977802 | 0.992714 | default-sah;flatbvh-sah;tinybvh;bvh-index;uniform-grid;rtree;pca-oriented;lbvh |
| elongated_diagonal | 260 | 216 | 36 | pass | 0.994153 | 0.996220 | 6 | 8 | 0.750000 | 3 | tinybvh | 1.026653 | 1.000000 | 25 | 0.992796 | 0.994059 | 0.996136 | 0.994393 | 0.996377 | nearest | 288 | 36 | 11 | 0.992214 | 0.993951 | 0.995564 | 0.997364 | 1.000735 | 1.000161 | default-sah;flatbvh-sah;uniform-grid;rtree;pca-oriented;lbvh |
| ellipsoid_cluster | 720 | 216 | 36 | pass | 0.961448 | 0.966175 | 8 | 8 | 1.000000 | 1 | tinybvh | 0.967337 | 0.993115 | 70 | 0.951051 | 0.957958 | 0.962555 | 0.961582 | 0.966348 | nearest | 288 | 36 | 13 | 0.950217 | 0.967915 | 0.966538 | 0.980033 | 0.990075 | 0.996710 | default-sah;flatbvh-sah;tinybvh;bvh-index;uniform-grid;rtree;pca-oriented;lbvh |

Gated arm: table keyed by (cube cell, band), bands shell 0 | shell 1 | shells 2-5. `direction_only` is idea 57's form (cube cell only); `six_band` is keyed by cell and each of the six shells. `constant` is the best training constant; `oracle` the cheapest finite candidate per view. `shell_0` .. `shell_5` are the gated arm's pooled ratios per shell on the cap. Reported, never gated.

## Reported, not gated: interleaved split

The gated recipe refitted on the interleaved training rows (parts.train + parts.val) and scored on its interleaved held-out rows (parts.test). Not gated.

| mesh | train views | held-out views | gated / SAH [95 % CI] | best constant / SAH [95 % CI] | fill rule |
|---|---:|---:|---:|---:|---|
| high_depth_complexity | 1296 | 144 | 0.9604 [0.9292, 0.9851] | 1.0000 [1.0000, 1.0000] | nearest |
| elongated_diagonal | 1296 | 144 | 0.9923 [0.9867, 0.9968] | 1.0000 [1.0000, 1.0000] | nearest |
| ellipsoid_cluster | 1296 | 144 | 0.9597 [0.9562, 0.9634] | 0.9841 [0.9806, 0.9875] | nearest |

## Not charged

- Lookup: one array index per view. Table: 288 entries x 8 bytes = 2304 bytes. Fit: from training rows, not timed. No model, no tool, no inference.

## Skipped meshes

- none

## What this does not say

- Counted cost only (Ct 1.0, Ci 1.2); nothing is timed. Panel comparison is on jitter 0.
- Sponza views are exterior only.
- The table is fitted and filled on training views only; the cap is scored once per arm.
- Quick runs measure the three cheapest meshes; their result is a wiring check, not a result.
