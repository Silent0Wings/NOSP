# 14_per_view_structure_selection - structure selection on the bunny

views: 192  
rays per view (header field raysPerView): 1024  
triangles: 4968  
traversal cost Ct = 1, intersection cost Ci = 1.2  
composite = Ct * nodeTests + Ci * triTests (lower is better).  
Means and medians use each entrant's own Ok views; the paired ratio uses the views where the entrant and `flatbvh-sah` are both Ok.

## Entrants

| id | entrant | status | config | Ok views | mean composite | median composite | paired ratio vs flatbvh-sah |
|---:|---|---|---|---:|---:|---:|---:|
| 0 | `bruteforce` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 192 | 2384856.8 | 1163536.0 | 164.643 (192 views) |
| 1 | `bvh-index` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 (madmann91: leaf clamped 1..15; common counted kernel, not native traversal) | 192 | 20746.4 | 7355.0 | 1.432 (192 views) |
| 2 | `tinybvh` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 (tinybvh: compile-time BVHBINS=8, own leaf policy, PartitionConfig ignored; common counted kernel, not native traversal) | 192 | 17449.2 | 6609.6 | 1.205 (192 views) |
| 3 | `flatbvh-sah` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 192 | 14485.0 | 6159.2 | 1.000 (192 views) |
| 4 | `octree` | Uncounted | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 0 | n/a | n/a | n/a (0 shared views) |
| 5 | `uniform-grid` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 cell=0.00607596757 (backend cell-size formula; multi-cell ray-tracing grid + counted DDA, not the sparse-hash centre layout) | 192 | 13782.5 | 5951.5 | 0.951 (192 views) |
| 6 | `kdtree` | Uncounted | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 0 | n/a | n/a | n/a (0 shared views) |
| 7 | `rtree` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 (indexicon R-tree: compile-time fanout, PartitionConfig ignored; common counted kernel, not native traversal) | 192 | 80458.6 | 33179.0 | 5.555 (192 views) |
| 8 | `pca-oriented` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 192 | 20670.2 | 8006.0 | 1.427 (192 views) |
| 9 | `nosp-oracle` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 (per-view best axis-family root, FlatBvhSah config below) | 192 | 14193.7 | 6030.8 | 0.980 (192 views) |
| 10 | `quadtree` | NotApplicable | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 0 | n/a | n/a | n/a (0 shared views) |

Entrants that are not Ok (each with its stated reason):

- `octree` (Uncounted): attcs/OrthoTree parks stucked boxes on INTERNAL nodes; CountedTree has no way to carry primitives on an internal node, so an export would have to invent children the library does not have
- `kdtree` (Uncounted): indexicon kd builds node regions from the full-float-range default narrowed only by cuts at primitive CENTRES, so node regions are not primitive bounds and an exported tree could not answer rays correctly; unsound to export, not merely unreachable
- `quadtree` (NotApplicable): 2-D structure; neither W_ray nor W_cull is 2-D

## Winner histogram

| entrant | winning views | share of views |
|---|---:|---:|
| `bruteforce` | 0 | 0.00 % |
| `bvh-index` | 1 | 0.52 % |
| `tinybvh` | 46 | 23.96 % |
| `flatbvh-sah` | 60 | 31.25 % |
| `octree` | 0 | 0.00 % |
| `uniform-grid` | 85 | 44.27 % |
| `kdtree` | 0 | 0.00 % |
| `rtree` | 0 | 0.00 % |
| `pca-oriented` | 0 | 0.00 % |
| `nosp-oracle` | 0 | 0.00 % |
| `quadtree` | 0 | 0.00 % |

Views whose winner is not Ok (no Ok entrant; excluded from the histogram): 0.

## View dependence

- global best (Ok on every view, lowest mean composite): `uniform-grid`
- view-dependence index (share of views whose winner is not the global best): 0.5573
- oracle gain of per-view choice over the global best (mean composite): 4.370 %

**Does the best structure change with the view? Yes: the winner differs from the global best (uniform-grid) on 55.73 % of views (view-dependence index 0.5573); choosing per view would cut mean composite cost by 4.370 % against that global best.**

## Grid variants

Diagnostics for the uniform grid only. Each variant's mean is over its own Ok views; the best sweep point is chosen by that mean.

| variant | cell size | role | Ok views | mean composite |
|---:|---:|---|---:|---:|
| 0 | 0.00303798 | backend cell size x 0.5 | 192 | 16560.0 |
| 1 | 0.00455698 | backend cell size x 0.75 | 192 | 14065.6 |
| 2 | 0.00607597 | backend cell size x 1 | 192 | 13782.5 |
| 3 | 0.00911395 | backend cell size x 1.5 | 192 | 16538.5 |
| 4 | 0.0121519 | backend cell size x 2 | 192 | 20992.0 |
| 5 | 0.00832936 | cube-root rule (diagnostic, not a sweep point) | 192 | 15397.1 |

Best sweep point (lowest mean composite): variant 2, cell size 0.00607597 (backend cell size x 1); sweep variants 0 to 4.
