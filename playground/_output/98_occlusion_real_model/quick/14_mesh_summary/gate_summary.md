# 98_occlusion_real_model - gate summary (quick run)

gate: for every gated mesh among idea 72's 9 meshes and the 72 Objaverse meshes of ideas 78 and 85, at least 5 gated meshes, taking the worst of 3 seeds: on the held-out unseen directions (cap_holdout) at distance shells 2, 4 and 8: pooled cost of the network arm (the exact back-face triangles plus the groups the network calls hidden) / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost below bvh-index, below the better of the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each chosen on training views only) and below the exact back-face arm, and on every one of those views at most 10 % of the rays that hit the full mesh, on a 64 x 64 grid aimed at the mesh's bounding disc, land on a removed triangle. A mesh is gated when at least 50 % of its triangles are in closed components, read before any label run; a gated mesh whose exact back-face arm has holes above the larger of 0.1 % and one ray on a view is treated as open; every other mesh is reported beside the gate, and fewer than 5 gated meshes ends the run INCOMPLETE.

Idea 89's per-mesh gate on idea 98's real model, reported only; idea 98 decides in its own summary (plan_occlusion_real_model.md section 2).

Decision: PASS, 1/1 meshes pass (every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and ratio_vs_bvh_index < 1 and ratio_vs_best_fixed < 1 and ratio_vs_backface < 1 and worst_view_hole_share <= 0.1: 1/1 pass).

## Gate criteria per mesh (worst of the seeds; demoted meshes shown, not gated)

| mesh | triangles | closed share | ratio vs SAH | CI upper | panel beaten | ratio vs bvh-index | ratio vs best fixed | ratio vs back-face | worst hole share | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| real_model | 290476 | 1.000000 | 0.937098 | 0.939823 | 1.000000 | 0.920411 | 0.937947 | 0.999747 | 0.001390 | pass |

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
| real_model | 1.018130 | 0.937336 | 0.918736 | 0.914085 | 0.893278 | 0.930313 | 0.897808 | 0.999095 | 0.984679 | 1337: 0.937098 | 1.000000 |

## Precheck and parity (training views)

| mesh | measured vs plain | plain vs panel bvh-index (abs error) | default SAH vs sahCost (abs error) |
|---|---:|---:|---:|
| real_model | 0.916725 | 0.000e+00 | 0.000e+00 |

## Calibration ring per seed (reported, not gated)

| mesh | seed | ring AUC | removed fraction | best step | steps run | calibration failed |
|---|---:|---:|---:|---:|---:|---|
| real_model | 1337 | 0.789671 | 0.074310 | 50 | 50 | no |

## Views left out and rank among the panel (reported, not gated)

| mesh | seed | views left out (no hit ray) | rank among panel |
|---|---:|---:|---:|
| real_model | 1337 | 0 | 1 |

## Label stage (reported, not gated; wall-clock under the machine's load)

| mesh | label seconds | threads |
|---|---:|---:|
| real_model | 1.600000 | 16 |

## Interleaved split, far held rows (reported, not gated)

| mesh | rows | net vs SAH per seed |
|---|---:|---|
| real_model | 72 | 1337: 0.991440 |

## Tree size and holes (reported, not gated; cap_holdout, far shells)

Frustum culling clips nothing at shells 2, 4 and 8, so these columns are tree sizes, not culling. The normal-cone row uses the exact eye (radius 0) and reports no hole share.

| mesh | arm | kept triangles / plain | nodes / plain | mean hole share | worst hole share | fallback views | mean triangles removed per entry | mean build seconds (concurrent, not a cost) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| real_model | backface | 0.978246 | 0.979257 | 0.000094 | 0.000703 | 0 | 74900.041667 | 0.373911 |
| real_model | lookup | 0.657531 | 0.659040 | 0.188556 | 0.398723 | 0 | 178011.166667 | 0.175868 |
| real_model | margin | 0.957791 | 0.958099 | 0.000619 | 0.004063 | 0 | 103696.906250 | 0.307617 |
| real_model | measured | 0.794271 | 0.795451 | 0.081276 | 0.439930 | 0 | 160803.135417 | 0.248300 |
| real_model | net_seed1337 | 0.975576 | 0.976516 | 0.000135 | 0.001390 | 0 | 95602.552083 | 0.350697 |
| real_model | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| real_model | view_exact | 0.918396 | 0.918695 | 0.000100 | 0.000703 | 0 | n/a | n/a |
| real_model | per-view normal cones (exact eye, radius 0) | 0.990089 | n/a | n/a | n/a | n/a | n/a | n/a |

## Stress poses and scripted paths (reported, not gated)

| mesh | arm | stress worst hole share | path swaps | path fallback frames | path worst hole share | path cost (raw sum; no full-tree baseline) |
|---|---|---:|---:|---:|---:|---:|
| real_model | backface | 0.002415 | 39 | 0 | 0.003155 | 4537589.609831 |
| real_model | lookup | 0.432744 | 39 | 0 | 0.139949 | 4492936.809454 |
| real_model | margin | 0.266667 | 39 | 0 | 0.041872 | 4526601.609744 |
| real_model | measured | 0.481675 | 39 | 0 | 0.091245 | 4501944.809527 |
| real_model | net_seed1337 | 0.147059 | 39 | 0 | 0.014194 | 4536444.009817 |

## Arm bytes of the entry trees (not charged; rows that built a tree only; the shared full tree is not counted)

| mesh | entry-tree bytes by arm |
|---|---|
| real_model | backface 633236048, lookup 330759936, margin 548583092, measured 381035900, net_seed1337 572455244 |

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
