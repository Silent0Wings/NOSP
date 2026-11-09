# 72_baseline_panel (quick run) panel table: pooled counted cost, ratio to the default SAH

A ratio below 1 is a cheaper counted cost than the default SAH tree on the same views and rays (config B for the default SAH, tinybvh, bvh-index, uniform-grid, rtree, pca-oriented and lbvh; config A for flatbvh-sah). Counted cost only: no timing. The best member is reported, never gated. `uniform-grid` is counted by a DDA, so its node tests are cell steps and not box tests.

| mesh | default-sah | flatbvh-sah | tinybvh | bvh-index | uniform-grid | rtree | pca-oriented | lbvh | octree | kdtree | best |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| high_depth_complexity | **1.000000** | 1.029122 | 1.000000 | 1.030484 | 6.140709 | 3.613501 | 2.080407 | 1.226287 | not measured | not measured | default-sah |
| elongated_diagonal | 1.000000 | 1.092666 | **0.965689** | 0.991413 | 1.468897 | 3.626980 | 1.136032 | 1.214895 | not measured | not measured | tinybvh |
| ellipsoid_cluster | 1.000000 | 1.091465 | **0.984472** | 0.991455 | 1.100374 | 4.994994 | 1.250125 | 1.049525 | not measured | not measured | tinybvh |

## Not measured

- `octree`: not measured. nosp_structsel's reason: attcs/OrthoTree parks stucked boxes on INTERNAL nodes; CountedTree has no way to carry primitives on an internal node, so an export would have to invent children the library does not have
- `kdtree`: not measured. nosp_structsel's reason: indexicon kd builds node regions from the full-float-range default narrowed only by cuts at primitive CENTRES, so node regions are not primitive bounds and an exported tree could not answer rays correctly; unsound to export, not merely unreachable

## Skipped meshes

- none
