# 95_occlusion_mesh_size_tiers - gate summary (quick run)

gate: for every gated mesh among idea 72's 9 meshes and the 72 Objaverse meshes of ideas 78 and 85, at least 5 gated meshes, taking the worst of 3 seeds: on the held-out unseen directions (cap_holdout) at distance shells 2, 4 and 8: pooled cost of the network arm (the exact back-face triangles plus the groups the network calls hidden) / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost below bvh-index, below the better of the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each chosen on training views only) and below the exact back-face arm, and on every one of those views at most 10 % of the rays that hit the full mesh, on a 64 x 64 grid aimed at the mesh's bounding disc, land on a removed triangle. A mesh is gated when at least 50 % of its triangles are in closed components, read before any label run; a gated mesh whose exact back-face arm has holes above the larger of 0.1 % and one ray on a view is treated as open; every other mesh is reported beside the gate, and fewer than 5 gated meshes ends the run INCOMPLETE.

Idea 89's per-mesh gate on idea 95's merged meshes, reported only; idea 95 decides per size tier in its own summary (plan_occlusion_mesh_size_tiers.md section 2).

Decision: PASS, 1/1 meshes pass (every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and ratio_vs_bvh_index < 1 and ratio_vs_best_fixed < 1 and ratio_vs_backface < 1 and worst_view_hole_share <= 0.1: 1/1 pass).

## Gate criteria per mesh (worst of the seeds; demoted meshes shown, not gated)

| mesh | triangles | closed share | ratio vs SAH | CI upper | panel beaten | ratio vs bvh-index | ratio vs best fixed | ratio vs back-face | worst hole share | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| quick_pair | 1160 | 1.000000 | 0.946302 | 0.949254 | 1.000000 | 0.971263 | 0.971263 | 0.988201 | 0.031792 | pass |

## Beside the gate and demoted meshes, with reasons

| mesh | status | reason |
|---|---|---|
| - | none | - |

## Beside the gate (reported, not gated; cap_holdout far views)

| mesh | closed share | plain vs SAH | backface vs SAH | view_exact vs SAH | backface worst hole share |
|---|---:|---:|---:|---:|---:|

## Reported arms per mesh (not gated; cap_holdout)

| mesh | plain vs SAH | backface vs SAH | view_exact vs SAH | measured vs SAH | lookup vs SAH | margin vs SAH | measured vs plain | constant plane vs SAH | static root vs bvh-index | net vs SAH per seed | closed triangle share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| quick_pair | 0.974300 | 0.957601 | 0.933492 | 0.941211 | 0.943672 | 0.953717 | 0.966038 | 1.000000 | 1.000000 | 1337: 0.946302 | 1.000000 |

## Precheck and parity (training views)

| mesh | measured vs plain | plain vs panel bvh-index (abs error) | default SAH vs sahCost (abs error) |
|---|---:|---:|---:|
| quick_pair | 0.973497 | 0.000e+00 | 0.000e+00 |

## Calibration ring per seed (reported, not gated)

| mesh | seed | ring AUC | removed fraction | best step | steps run | calibration failed |
|---|---:|---:|---:|---:|---:|---|
| quick_pair | 1337 | 0.986566 | 0.352490 | 50 | 50 | no |

## Views left out and rank among the panel (reported, not gated)

| mesh | seed | views left out (no hit ray) | rank among panel |
|---|---:|---:|---:|
| quick_pair | 1337 | 0 | 1 |

## Label stage (reported, not gated; wall-clock under the machine's load)

| mesh | label seconds | threads |
|---|---:|---:|
| quick_pair | 0.300000 | 16 |

## Interleaved split, far held rows (reported, not gated)

| mesh | rows | net vs SAH per seed |
|---|---:|---|
| quick_pair | 72 | 1337: 0.952467 |

## Tree size and holes (reported, not gated; cap_holdout, far shells)

Frustum culling clips nothing at shells 2, 4 and 8, so these columns are tree sizes, not culling. The normal-cone row uses the exact eye (radius 0) and reports no hole share.

| mesh | arm | kept triangles / plain | nodes / plain | mean hole share | worst hole share | fallback views | mean triangles removed per entry | mean build seconds (concurrent, not a cost) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| quick_pair | backface | 0.760672 | 0.738935 | 0.000000 | 0.000000 | 0 | 301.208333 | 0.000880 |
| quick_pair | lookup | 0.557878 | 0.535476 | 0.081210 | 0.243986 | 0 | 497.270833 | 0.000615 |
| quick_pair | margin | 0.683541 | 0.658030 | 0.001449 | 0.008357 | 0 | 382.937500 | 0.000731 |
| quick_pair | measured | 0.580779 | 0.559703 | 0.040784 | 0.221453 | 0 | 481.864583 | 0.000672 |
| quick_pair | net_seed1337 | 0.603193 | 0.582077 | 0.010379 | 0.031792 | 0 | 452.406250 | 0.000710 |
| quick_pair | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| quick_pair | view_exact | 0.507759 | 0.467525 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| quick_pair | per-view normal cones (exact eye, radius 0) | 0.843287 | n/a | n/a | n/a | n/a | n/a | n/a |

## Stress poses and scripted paths (reported, not gated)

| mesh | arm | stress worst hole share | path swaps | path fallback frames | path worst hole share | path cost (raw sum; no full-tree baseline) |
|---|---|---:|---:|---:|---:|---:|
| quick_pair | backface | 0.003300 | 39 | 0 | 0.000000 | 3629727.605285 |
| quick_pair | lookup | 0.470833 | 39 | 0 | 0.247312 | 3595051.204837 |
| quick_pair | margin | 0.084337 | 39 | 0 | 0.085409 | 3607834.004940 |
| quick_pair | measured | 0.253731 | 39 | 0 | 0.082524 | 3596095.604868 |
| quick_pair | net_seed1337 | 0.085502 | 39 | 0 | 0.055970 | 3593879.204829 |

## Arm bytes of the entry trees (not charged; rows that built a tree only; the shared full tree is not counted)

| mesh | entry-tree bytes by arm |
|---|---|
| quick_pair | backface 2417376, lookup 1870808, margin 2188472, measured 1911844, net_seed1337 1998276 |

## What this does not say

- Counted cost only. Nothing is timed. The label seconds are wall-clock under the machine's load and feed the skip rule alone.
- Camera rays only. Shadow and reflection rays start outside the balls and are not covered.
- The 96 trees per mesh and their fallback tree are not charged; the arm bytes count the entry trees that built a tree, not the shared full tree, and are reported only.
- Tree size, not culling: at shells 2, 4 and 8 the frustum clips nothing. The normal-cone row uses the exact eye and reports no hole share.
- The network's interleaved rows were part of its training.
- Not measured: break-even rays against default SAH, near shells 0.4, 0.6 and 1 (served by the fallback), and a full-tree baseline for the path cost, which is a raw sum.
- The entry lookup and the swap of a tree on leaving a ball are not timed (no per-exit cost).
- Stress poses sit at 0.9 x the ball radius only; rim poses between 0.9 and 1.0 are not sampled.
- A demoted gated mesh is treated as open and reported beside the gate; a mesh beside the gate has no labels and no network.
- Quick runs measure curved_torus only, with 16 directions per shell, and are never a verdict.
