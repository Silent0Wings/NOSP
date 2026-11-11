# 89_view_culled_closed_meshes - gate summary (quick run)

gate: for every gated mesh among idea 72's 9 meshes and the 72 Objaverse meshes of ideas 78 and 85, at least 5 gated meshes, taking the worst of 3 seeds: on the held-out unseen directions (cap_holdout) at distance shells 2, 4 and 8: pooled cost of the network arm (the exact back-face triangles plus the groups the network calls hidden) / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost below bvh-index, below the better of the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each chosen on training views only) and below the exact back-face arm, and on every one of those views at most 10 % of the rays that hit the full mesh, on a 64 x 64 grid aimed at the mesh's bounding disc, land on a removed triangle. A mesh is gated when at least 50 % of its triangles are in closed components, read before any label run; a gated mesh whose exact back-face arm has holes above the larger of 0.1 % and one ray on a view is treated as open; every other mesh is reported beside the gate, and fewer than 5 gated meshes ends the run INCOMPLETE.

Gate declared before any code or run (plan_view_culled_closed_meshes.md section 2, owner round 35, 2026-11-10).

Decision: FAIL, 1/2 meshes pass (every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and ratio_vs_bvh_index < 1 and ratio_vs_best_fixed < 1 and ratio_vs_backface < 1 and worst_view_hole_share <= 0.1: 1/2 pass).

## Gate criteria per mesh (worst of the seeds; demoted meshes shown, not gated)

| mesh | triangles | closed share | ratio vs SAH | CI upper | panel beaten | ratio vs bvh-index | ratio vs best fixed | ratio vs back-face | worst hole share | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| curved_torus | 768 | 1.000000 | 0.927495 | 0.933318 | 1.000000 | 0.942567 | 0.942605 | 0.969424 | 0.067957 | pass |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | 379 | 0.000000 | 0.985118 | 0.988689 | 0.500000 | 1.000000 | 1.008579 | 1.000000 | 0.000000 | fail |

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
| curved_torus | 0.984009 | 0.956749 | 0.895125 | 0.928355 | 0.911658 | 0.927654 | 0.943441 | 0.999960 | 0.999960 | 1337: 0.927495 | 1.000000 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | 0.985118 | 0.985118 | 0.985118 | 0.985118 | 0.985118 | 0.985118 | 1.000000 | 0.990111 | 0.991494 | 1337: 0.985118 | 0.000000 |

## Precheck and parity (training views)

| mesh | measured vs plain | plain vs panel bvh-index (abs error) | default SAH vs sahCost (abs error) |
|---|---:|---:|---:|
| curved_torus | 0.973059 | 0.000e+00 | 4.793e-09 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | 1.000000 | 0.000e+00 | 0.000e+00 |

## Calibration ring per seed (reported, not gated)

| mesh | seed | ring AUC | removed fraction | best step | steps run | calibration failed |
|---|---:|---:|---:|---:|---:|---|
| curved_torus | 1337 | 0.988060 | 0.291667 | 50 | 50 | no |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | 1337 | n/a | n/a | n/a | 0 | yes |

## Views left out and rank among the panel (reported, not gated)

| mesh | seed | views left out (no hit ray) | rank among panel |
|---|---:|---:|---:|
| curved_torus | 1337 | 0 | 1 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | 1337 | 0 | 1 |

## Label stage (reported, not gated; wall-clock under the machine's load)

| mesh | label seconds | threads |
|---|---:|---:|
| curved_torus | 0.600000 | 16 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | 0.500000 | 16 |

## Interleaved split, far held rows (reported, not gated)

| mesh | rows | net vs SAH per seed |
|---|---:|---|
| curved_torus | 72 | 1337: 0.951707 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | 72 | 1337: 0.992473 |

## Tree size and holes (reported, not gated; cap_holdout, far shells)

Frustum culling clips nothing at shells 2, 4 and 8, so these columns are tree sizes, not culling. The normal-cone row uses the exact eye (radius 0) and reports no hole share.

| mesh | arm | kept triangles / plain | nodes / plain | mean hole share | worst hole share | fallback views | mean triangles removed per entry | mean build seconds (concurrent, not a cost) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| curved_torus | backface | 0.767337 | 0.769257 | 0.000009 | 0.000505 | 0 | 130.375000 | 0.000806 |
| curved_torus | lookup | 0.620238 | 0.631654 | 0.115795 | 0.222919 | 0 | 236.416667 | 0.000472 |
| curved_torus | margin | 0.608917 | 0.634354 | 0.004010 | 0.021414 | 0 | 269.375000 | 0.000541 |
| curved_torus | measured | 0.613776 | 0.631317 | 0.051206 | 0.113283 | 0 | 223.562500 | 0.000529 |
| curved_torus | net_seed1337 | 0.614499 | 0.644605 | 0.022138 | 0.067957 | 0 | 236.750000 | 0.000465 |
| curved_torus | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| curved_torus | view_exact | 0.494117 | 0.510883 | 0.000013 | 0.000505 | 0 | n/a | n/a |
| curved_torus | per-view normal cones (exact eye, radius 0) | 0.677566 | n/a | n/a | n/a | n/a | n/a | n/a |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | backface | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 108 | 0.000000 | 0.000000 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | lookup | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 108 | 0.000000 | 0.000000 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | margin | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 108 | 0.000000 | 0.000000 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | measured | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 108 | 0.000000 | 0.000000 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | net_seed1337 | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 108 | 0.000000 | 0.000000 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | view_exact | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 0 | n/a | n/a |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | per-view normal cones (exact eye, radius 0) | 1.000000 | n/a | n/a | n/a | n/a | n/a | n/a |

## Stress poses and scripted paths (reported, not gated)

| mesh | arm | stress worst hole share | path swaps | path fallback frames | path worst hole share | path cost (raw sum; no full-tree baseline) |
|---|---|---:|---:|---:|---:|---:|
| curved_torus | backface | 0.000688 | 21 | 0 | 0.000630 | 4234511.212169 |
| curved_torus | lookup | 0.305122 | 21 | 0 | 0.244495 | 4180077.611551 |
| curved_torus | margin | 0.175926 | 21 | 0 | 0.100503 | 4133456.811188 |
| curved_torus | measured | 0.142732 | 21 | 0 | 0.054890 | 4207608.811918 |
| curved_torus | net_seed1337 | 0.089765 | 21 | 0 | 0.071069 | 4181593.211623 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | backface | 0.000000 | 21 | 0 | 0.000000 | 4740497.616534 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | lookup | 0.000000 | 21 | 0 | 0.000000 | 4740497.616534 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | margin | 0.000000 | 21 | 0 | 0.000000 | 4740497.616534 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | measured | 0.000000 | 21 | 0 | 0.000000 | 4740497.616534 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | net_seed1337 | 0.000000 | 21 | 0 | 0.000000 | 4740497.616534 |

## Arm bytes of the entry trees (not charged; rows that built a tree only; the shared full tree is not counted)

| mesh | entry-tree bytes by arm |
|---|---|
| curved_torus | backface 828984, lookup 701744, margin 660136, measured 717412, net_seed1337 703600 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 |  |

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
