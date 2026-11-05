# Idea 13: Gate D depth audit (full)

Gate: for every seed x split: Model 5's pooled realized cost on the held-out poses, on the pruned pair subset at the knee with its memory stated, is at least 0.5 % below both Phase 1 Model 4 and Model 4 at the best fixed rungs, with <= 1 switch per cell on the jitter path and inference < 0.1 ms on CPU. Pre-check (Gate D): depth is worth learning only if 1 - C(a)/C(b) >= 1 % on >= 2 depth levels of a workload; if neither workload clears it, fixed per-algorithm best rungs suffice and the flow ends FAIL before training  
PROVISIONAL: the owner has not confirmed the gate.

Collection: variant whole-view, 6144 poses, 6 levels, 64^2 rays, 11 pair slots (bruteforce, flatbvh-sah-d4, flatbvh-sah-d6, flatbvh-sah-d8, flatbvh-sah-d10, flatbvh-sah-d12, pca-oriented-d4, pca-oriented-d6, pca-oriented-d8, pca-oriented-d10, pca-oriented-d12), 511912 bytes cached; SAH = flatbvh-sah-d12, 90072 bytes.

**Pre-check outcome: suffices** 

## W_ray

Rule: **fixed rungs suffice** (0 level(s) reach 1 %, 2 needed; pooled never counts). Best fixed rungs: flatbvh-sah-d12, pca-oriented-d12. Best fixed pair: flatbvh-sah-d12.

| level | radius x | cells | (a) pair oracle | (b) best fixed rungs | (c) default rungs | (d) best fixed pair | SAH | 1-a/b % | 1-a/c % | (a) vs SAH % | (b) vs SAH % | (c) vs SAH % | (d) vs SAH % |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.4 | 1024 | 170346730.0 | 170346730.0 | 170346730.0 | 170346730.0 | 170346730.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 1 | 0.6 | 1024 | 117478886.0 | 117478886.0 | 117478886.0 | 117478886.0 | 117478886.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 2 | 1 | 1024 | 42906198.8 | 42906198.8 | 42906198.8 | 42906198.8 | 42906198.8 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 3 | 2 | 1024 | 13472287.2 | 13472287.2 | 13472287.2 | 13472287.2 | 13472287.2 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 4 | 4 | 1024 | 6478250.4 | 6478250.4 | 6478250.4 | 6478250.4 | 6478250.4 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 5 | 8 | 1024 | 4769262.0 | 4769332.0 | 4769332.0 | 4769332.0 | 4769332.0 | 0.001 | 0.001 | 0.001 | 0.000 | 0.000 | 0.000 |
| pooled |  | 6144 | 355451614.4 | 355451684.4 | 355451684.4 | 355451684.4 | 355451684.4 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |

(e) depth spread, pooled: entrant 0 0.00 %, entrant 3 0.50 %, entrant 8 0.00 %

Boundary rule (end rung wins on > 5 % of cells):

| entrant | first rung | share | last built rung | share at ladder top | top saturated | low fires | high fires |
|---:|---:|---:|---:|---:|---|---|---|
| 3 | 4 | 0.00 % | 12 | 0.00 % | True | False | False |
| 8 | 4 | 0.00 % | 12 | 0.00 % | True | False | False |

## W_cull

Rule: **fixed rungs suffice** (1 level(s) reach 1 %, 2 needed; pooled never counts). Best fixed rungs: flatbvh-sah-d4, pca-oriented-d4. Best fixed pair: bruteforce.

| level | radius x | cells | (a) pair oracle | (b) best fixed rungs | (c) default rungs | (d) best fixed pair | SAH | 1-a/b % | 1-a/c % | (a) vs SAH % | (b) vs SAH % | (c) vs SAH % | (d) vs SAH % |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.4 | 1024 | 4765400.0 | 5088256.0 | 5032707.0 | 5088256.0 | 5476163.0 | 6.345 | 5.311 | 12.979 | 7.084 | 8.098 | 7.084 |
| 1 | 0.6 | 1024 | 5088256.0 | 5088256.0 | 5088256.0 | 5088256.0 | 6873206.0 | 0.000 | 0.000 | 25.970 | 25.970 | 25.970 | 25.970 |
| 2 | 1 | 1024 | 5088256.0 | 5088256.0 | 5088256.0 | 5088256.0 | 6884352.0 | 0.000 | 0.000 | 26.090 | 26.090 | 26.090 | 26.090 |
| 3 | 2 | 1024 | 5088256.0 | 5088256.0 | 5088256.0 | 5088256.0 | 6884352.0 | 0.000 | 0.000 | 26.090 | 26.090 | 26.090 | 26.090 |
| 4 | 4 | 1024 | 5088256.0 | 5088256.0 | 5088256.0 | 5088256.0 | 6884352.0 | 0.000 | 0.000 | 26.090 | 26.090 | 26.090 | 26.090 |
| 5 | 8 | 1024 | 5088256.0 | 5088256.0 | 5088256.0 | 5088256.0 | 6884352.0 | 0.000 | 0.000 | 26.090 | 26.090 | 26.090 | 26.090 |
| pooled |  | 6144 | 30206680.0 | 30529536.0 | 30473987.0 | 30529536.0 | 39886777.0 | 1.058 | 0.877 | 24.269 | 23.460 | 23.599 | 23.460 |

Note: pooled (b) costs more than (c). Each entrant's fixed rung minimises that entrant alone, not the per-cell argmin across entrants, so handing (b)'s rungs to Phase 1 would not improve its oracle here.

(e) depth spread, pooled: entrant 0 0.00 %, entrant 3 14.86 %, entrant 8 14.10 %

Boundary rule (end rung wins on > 5 % of cells):

| entrant | first rung | share | last built rung | share at ladder top | top saturated | low fires | high fires |
|---:|---:|---:|---:|---:|---|---|---|
| 3 | 4 | 85.14 % | 12 | 0.00 % | True | True | False |
| 8 | 4 | 85.90 % | 12 | 0.00 % | True | True | False |

Most `1 - C(a)/C(b)` could reach per level with any added rung (cn + co x visible against BruteForce): level 0 26.505 %, level 1 0.461 %, level 2 0.000 %, level 3 0.000 %, level 4 0.000 %, level 5 0.000 %

## Default rungs against idea 10

Status: match. 
- bruteforce = bruteforce: identical
- flatbvh-sah-d12 = flatbvh-sah-leaf8: identical
- pca-oriented-d12 = pca-oriented: identical
- W_ray: pair oracle against idea 10's whole bucket oracle (it also holds leaf sizes 4 and 16): -5.890 %
- W_cull: pair oracle against idea 10's whole bucket oracle (it also holds leaf sizes 4 and 16): 0.223 %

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
| 11_partitioner_gradient_mesh_chunks | FAIL | 2026-11-05T01:45:50+00:00 | {'netGainPct_pooled_k2_W_cull': 0.827412} |
| 12_partitioner_gradient_frustum_cells | FAIL | 2026-11-02T20:36:00+00:00 | {'bestPooledNetGainPct_W_ray': -14.0011, 'bestPooledNetGainPct_W_cull': -77.1615} |
| 25_partitioner_gradient_frustum_cells_exact_depth | FAIL | 2026-11-02T23:39:15+00:00 | {'bestPooledNetGainPct_W_ray': -13.6294, 'bestPooledNetGainPct_W_cull': -78.5471} |
| 39_recursive_node_wise_adaptive_depth | FAIL | 2026-11-04T16:34:50+00:00 | {'precheck_oracle_gain_pct': 0.5659} |
| 52_frustum_cell_node_wise | FAIL | 2026-11-04T22:06:15+00:00 | {'precheck_best_net_gain_pct': -11.2772, 'precheck_best_oracle_vs_sah_pct': -7.5087} |
