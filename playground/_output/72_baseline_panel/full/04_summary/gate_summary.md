# 72_baseline_panel - gate summary (full run)

gate: for every mesh measured, at least 8 meshes: every countable panel member has a counted cost on every view, on the same poses and rays; the default SAH tree counted here reproduces the dataset's sahCost (pooled ratio within 0.001 of 1, worst view within 0.01 of 1); and the LBVH tool's own flatbvh-sah column equals nosp_structsel's within 1e-6 of the pooled cost.

Gate declared before any code or run (plan_baseline_panel.md section 2; owner_decisions.md round 13).

| mesh | triangles | missing views | default SAH pooled error | default SAH worst-view error | tool vs structsel flatbvh-sah | gate | best member (reported) |
|---|---:|---:|---:|---:|---:|---|---|
| high_depth_complexity | 192 | 0 | 0.000000 | 0.000000 | 0.000e+00 | pass | default-sah |
| elongated_diagonal | 260 | 0 | 0.000000 | 0.000000 | 0.000e+00 | pass | tinybvh |
| ellipsoid_cluster | 720 | 0 | 0.000000 | 0.000000 | 0.000e+00 | pass | tinybvh |
| curved_torus | 768 | 0 | 0.000000 | 0.000000 | 0.000e+00 | pass | uniform-grid |
| suzane_lvl_1 | 1968 | 0 | 0.000000 | 0.000000 | 0.000e+00 | pass | bvh-index |
| bunny | 4968 | 0 | 0.000000 | 0.000000 | 0.000e+00 | pass | bvh-index |
| dragon_res4 | 11102 | 0 | 0.000000 | 0.000000 | 0.000e+00 | pass | bvh-index |
| dragon_res3 | 47794 | 0 | 0.000000 | 0.000000 | 0.000e+00 | pass | bvh-index |
| crytek_sponza | 262000 | 0 | 0.000000 | 0.000000 | 0.000e+00 | pass | uniform-grid |

Panel ratios to the default SAH are in `panel_table.md` and `panel_costs.csv` (stage 03_score).

## Skipped meshes

- rungholt: projected 117178 s exceeds 7200 s: panel 55200 s from crytek_sponza (2157.2 s for 262000 triangles) + datagen 61978 s from crytek_sponza (2422.1 s for 262000 triangles)

## What this does not say

- Counted cost only. No member is timed: spp_build_timer has no mesh option.
- octree and kdtree are not measured: nosp_structsel records them as Uncounted.
- Panel ratios are counted cost against the default SAH. They are not speed.
- Quick runs measure a few small meshes and are never a verdict.
