# Idea 13: Gate D depth audit (quick)

Gate: for every seed x split: Model 5's pooled realized cost on the held-out poses, on the pruned pair subset at the knee with its memory stated, is at least 0.5 % below both Phase 1 Model 4 and Model 4 at the best fixed rungs, with <= 1 switch per cell on the jitter path and inference < 0.1 ms on CPU. Pre-check (Gate D): depth is worth learning only if 1 - C(a)/C(b) >= 1 % on >= 2 depth levels of a workload; if neither workload clears it, fixed per-algorithm best rungs suffice and the flow ends FAIL before training  
PROVISIONAL: the owner has not confirmed the gate.

Collection: variant whole-view, 32 poses, 2 levels, 16^2 rays, 11 pair slots (bruteforce, flatbvh-sah-d4, flatbvh-sah-d6, flatbvh-sah-d8, flatbvh-sah-d10, flatbvh-sah-d12, pca-oriented-d4, pca-oriented-d6, pca-oriented-d8, pca-oriented-d10, pca-oriented-d12), 511912 bytes cached; SAH = flatbvh-sah-d12, 90072 bytes.

**Pre-check outcome: undetermined** (unresolved on ['W_ray'])

## W_ray

Rule: **fixed rungs suffice** (0 level(s) reach 1 %, 2 needed; pooled never counts). Best fixed rungs: flatbvh-sah-d12, pca-oriented-d12. Best fixed pair: flatbvh-sah-d12.

| level | radius x | cells | (a) pair oracle | (b) best fixed rungs | (c) default rungs | (d) best fixed pair | SAH | 1-a/b % | 1-a/c % | (a) vs SAH % | (b) vs SAH % | (c) vs SAH % | (d) vs SAH % |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.4 | 16 | 165821.2 | 165821.2 | 165821.2 | 165821.2 | 165821.2 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 1 | 8 | 16 | 4192.0 | 4192.0 | 4192.0 | 4202.0 | 4202.0 | 0.000 | 0.000 | 0.238 | 0.238 | 0.238 | 0.000 |
| pooled |  | 32 | 170013.2 | 170013.2 | 170013.2 | 170023.2 | 170023.2 | 0.000 | 0.000 | 0.006 | 0.006 | 0.006 | 0.000 |

(e) depth spread, pooled: entrant 0 0.00 %, entrant 3 0.00 %, entrant 8 0.00 %

Boundary rule (end rung wins on > 5 % of cells):

| entrant | first rung | share | last built rung | share at ladder top | top saturated | low fires | high fires |
|---:|---:|---:|---:|---:|---|---|---|
| 3 | 4 | 43.75 % | 12 | 0.00 % | True | True | False |
| 8 | 4 | 40.62 % | 12 | 0.00 % | True | True | False |

## W_cull

Rule: **fixed rungs suffice** (1 level(s) reach 1 %, 2 needed; pooled never counts). Best fixed rungs: flatbvh-sah-d6, pca-oriented-d4. Best fixed pair: bruteforce.

| level | radius x | cells | (a) pair oracle | (b) best fixed rungs | (c) default rungs | (d) best fixed pair | SAH | 1-a/b % | 1-a/c % | (a) vs SAH % | (b) vs SAH % | (c) vs SAH % | (d) vs SAH % |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.4 | 16 | 74648.0 | 77368.0 | 78783.0 | 79504.0 | 85055.0 | 3.516 | 5.249 | 12.236 | 9.038 | 7.374 | 6.526 |
| 1 | 8 | 16 | 79504.0 | 79504.0 | 79504.0 | 79504.0 | 107568.0 | 0.000 | 0.000 | 26.090 | 26.090 | 26.090 | 26.090 |
| pooled |  | 32 | 154152.0 | 156872.0 | 158287.0 | 159008.0 | 192623.0 | 1.734 | 2.612 | 19.972 | 18.560 | 17.825 | 17.451 |

(e) depth spread, pooled: entrant 0 0.00 %, entrant 3 87.50 %, entrant 8 37.50 %

Boundary rule (end rung wins on > 5 % of cells):

| entrant | first rung | share | last built rung | share at ladder top | top saturated | low fires | high fires |
|---:|---:|---:|---:|---:|---|---|---|
| 3 | 4 | 53.12 % | 12 | 0.00 % | True | True | False |
| 8 | 4 | 62.50 % | 12 | 0.00 % | True | True | False |

Most `1 - C(a)/C(b)` could reach per level with any added rung (cn + co x visible against BruteForce): level 0 27.309 %, level 1 0.000 %

## Default rungs against idea 10

Status: match. 
- bruteforce = bruteforce: identical
- flatbvh-sah-d12 = flatbvh-sah-leaf8: identical
- pca-oriented-d12 = pca-oriented: identical
- W_ray: pair oracle against idea 10's whole bucket oracle (it also holds leaf sizes 4 and 16): -6.126 %
- W_cull: pair oracle against idea 10's whole bucket oracle (it also holds leaf sizes 4 and 16): 0.521 %

## Entrants not measured

- bvh-index: vendored node set has no read-only accessor yet (plan_per_view_structure_selection.md Stage 1 Item 3); not substituted, not scored
- tinybvh: vendored node set has no read-only accessor yet (plan_per_view_structure_selection.md Stage 1 Item 3); not substituted, not scored
- octree: attcs/OrthoTree parks stucked boxes on INTERNAL nodes; CountedTree has no way to carry primitives on an internal node, so an export would have to invent children the library does not have
- uniform-grid: the sparse hash stores no per-cell box (it is derived, and the adapter pads it at query time) and exposes no root, so there is nothing to count cells against
- kdtree: indexicon kd builds node regions from the full-float-range default narrowed only by cuts at primitive CENTRES, so node regions are not primitive bounds and an exported tree could not answer rays correctly; unsound to export, not merely unreachable
- rtree: vendored node set has no read-only accessor yet (plan_per_view_structure_selection.md Stage 1 Item 3); not substituted, not scored
- nosp-oracle: view-dependent: built per pose, never cacheable, so never a label
- quadtree: 2-D structure; neither W_ray nor W_cull is 2-D

## Context, not this idea's measurement

| idea | verdict | finished | recorded metrics |
|---|---|---|---|
| 10_partitioner_gradient_whole_view | FAIL | 2026-11-02T19:58:41+00:00 | {'netGainPct_pooled_W_ray': 0.0, 'netGainPct_pooled_W_cull': 0.836207} |
| 11_partitioner_gradient_mesh_chunks | FAIL | 2026-11-02T20:00:12+00:00 | {'netGainPct_pooled_k2_W_cull': 0.827412} |
| 12_partitioner_gradient_frustum_cells | FAIL | 2026-11-02T20:36:00+00:00 | {'bestPooledNetGainPct_W_ray': -14.0011, 'bestPooledNetGainPct_W_cull': -77.1615} |
| 25_partitioner_gradient_frustum_cells_exact_depth | FAIL | 2026-11-02T23:39:15+00:00 | {'bestPooledNetGainPct_W_ray': -13.6294, 'bestPooledNetGainPct_W_cull': -78.5471} |
| 39_recursive_node_wise_adaptive_depth | FAIL | 2026-11-04T16:34:50+00:00 | {'precheck_oracle_gain_pct': 0.5659} |
| 52_frustum_cell_node_wise | FAIL | 2026-11-04T22:06:15+00:00 | {'precheck_best_net_gain_pct': -11.2772, 'precheck_best_oracle_vs_sah_pct': -7.5087} |
