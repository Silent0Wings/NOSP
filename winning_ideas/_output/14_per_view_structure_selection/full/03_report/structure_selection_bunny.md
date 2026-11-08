# 14_per_view_structure_selection - structure selection on the bunny

views: 6000  
rays per view (header field raysPerView): 4096  
triangles: 4968  
traversal cost Ct = 1, intersection cost Ci = 1.2  
composite = Ct * nodeTests + Ci * triTests (lower is better).  
Means and medians use each entrant's own Ok views; the paired ratio uses the views where the entrant and `flatbvh-sah` are both Ok.

## Entrants

| id | entrant | status | config | Ok views | mean composite | median composite | paired ratio vs flatbvh-sah |
|---:|---|---|---|---:|---:|---:|---:|
| 0 | `bruteforce` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 6000 | 9572814.1 | 4624336.2 | 165.448 (6000 views) |
| 1 | `bvh-index` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 (madmann91: leaf clamped 1..15; common counted kernel, not native traversal) | 6000 | 57088.2 | 23240.4 | 0.987 (6000 views) |
| 2 | `tinybvh` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 (tinybvh: compile-time BVHBINS=8, own leaf policy, PartitionConfig ignored; common counted kernel, not native traversal) | 6000 | 54466.0 | 22610.0 | 0.941 (6000 views) |
| 3 | `flatbvh-sah` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 6000 | 57860.0 | 23835.2 | 1.000 (6000 views) |
| 4 | `octree` | Uncounted | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 0 | n/a | n/a | n/a (0 shared views) |
| 5 | `uniform-grid` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 cell=0.00607596757 (backend cell-size formula; multi-cell ray-tracing grid + counted DDA, not the sparse-hash centre layout) | 6000 | 55004.2 | 22574.0 | 0.951 (6000 views) |
| 6 | `kdtree` | Uncounted | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 0 | n/a | n/a | n/a (0 shared views) |
| 7 | `rtree` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 (indexicon R-tree: compile-time fanout, PartitionConfig ignored; common counted kernel, not native traversal) | 6000 | 321045.9 | 128313.6 | 5.549 (6000 views) |
| 8 | `pca-oriented` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 6000 | 82863.5 | 29832.6 | 1.432 (6000 views) |
| 9 | `nosp-oracle` | Ok | bucket=8 depth=12 bins=16 ct=1 ci=1.2 (per-view best axis-family root, FlatBvhSah config below) | 6000 | 56930.8 | 23281.2 | 0.984 (6000 views) |
| 10 | `quadtree` | NotApplicable | bucket=8 depth=12 bins=16 ct=1 ci=1.2 | 0 | n/a | n/a | n/a (0 shared views) |

Entrants that are not Ok (each with its stated reason):

- `octree` (Uncounted): attcs/OrthoTree parks stucked boxes on INTERNAL nodes; CountedTree has no way to carry primitives on an internal node, so an export would have to invent children the library does not have
- `kdtree` (Uncounted): indexicon kd builds node regions from the full-float-range default narrowed only by cuts at primitive CENTRES, so node regions are not primitive bounds and an exported tree could not answer rays correctly; unsound to export, not merely unreachable
- `quadtree` (NotApplicable): 2-D structure; neither W_ray nor W_cull is 2-D

## Winner histogram

| entrant | winning views | share of views |
|---|---:|---:|
| `bruteforce` | 0 | 0.00 % |
| `bvh-index` | 128 | 2.13 % |
| `tinybvh` | 3627 | 60.45 % |
| `flatbvh-sah` | 116 | 1.93 % |
| `octree` | 0 | 0.00 % |
| `uniform-grid` | 2129 | 35.48 % |
| `kdtree` | 0 | 0.00 % |
| `rtree` | 0 | 0.00 % |
| `pca-oriented` | 0 | 0.00 % |
| `nosp-oracle` | 0 | 0.00 % |
| `quadtree` | 0 | 0.00 % |

Views whose winner is not Ok (no Ok entrant; excluded from the histogram): 0.

## View dependence

- global best (Ok on every view, lowest mean composite): `tinybvh`
- view-dependence index (share of views whose winner is not the global best): 0.3955
- oracle gain of per-view choice over the global best (mean composite): 5.693 %

**Does the best structure change with the view? Yes: the winner differs from the global best (tinybvh) on 39.55 % of views (view-dependence index 0.3955); choosing per view would cut mean composite cost by 5.693 % against that global best.**

## Grid variants

Diagnostics for the uniform grid only. Each variant's mean is over its own Ok views; the best sweep point is chosen by that mean.

| variant | cell size | role | Ok views | mean composite |
|---:|---:|---|---:|---:|
| 0 | 0.00303798 | backend cell size x 0.5 | 6000 | 66178.4 |
| 1 | 0.00455698 | backend cell size x 0.75 | 6000 | 56135.6 |
| 2 | 0.00607597 | backend cell size x 1 | 6000 | 55004.2 |
| 3 | 0.00911395 | backend cell size x 1.5 | 6000 | 65980.3 |
| 4 | 0.0121519 | backend cell size x 2 | 6000 | 83723.9 |
| 5 | 0.00832936 | cube-root rule (diagnostic, not a sweep point) | 6000 | 61385.8 |

Best sweep point (lowest mean composite): variant 2, cell size 0.00607597 (backend cell size x 1); sweep variants 0 to 4.
