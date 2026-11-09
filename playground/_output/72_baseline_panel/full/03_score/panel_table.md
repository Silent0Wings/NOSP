# 72_baseline_panel (full run) panel table: pooled counted cost, ratio to the default SAH

A ratio below 1 is a cheaper counted cost than the default SAH tree on the same views and rays (config B for the default SAH, tinybvh, bvh-index, uniform-grid, rtree, pca-oriented and lbvh; config A for flatbvh-sah). Counted cost only: no timing. The best member is reported, never gated. `uniform-grid` is counted by a DDA, so its node tests are cell steps and not box tests.

| mesh | default-sah | flatbvh-sah | tinybvh | bvh-index | uniform-grid | rtree | pca-oriented | lbvh | octree | kdtree | best |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| high_depth_complexity | **1.000000** | 1.028854 | 1.000000 | 1.033991 | 6.161353 | 3.621197 | 2.069907 | 1.229499 | not measured | not measured | default-sah |
| elongated_diagonal | 1.000000 | 1.089572 | **0.970881** | 0.994174 | 1.526613 | 3.734413 | 1.135907 | 1.231396 | not measured | not measured | tinybvh |
| ellipsoid_cluster | 1.000000 | 1.090836 | **0.986321** | 0.992778 | 1.112170 | 5.013106 | 1.249260 | 1.045801 | not measured | not measured | tinybvh |
| curved_torus | 1.000000 | 1.104078 | 1.052728 | 0.967627 | **0.946575** | 3.950523 | 1.138378 | 1.111323 | not measured | not measured | uniform-grid |
| suzane_lvl_1 | 1.000000 | 1.064951 | 0.981424 | **0.973324** | 1.006175 | 6.881201 | 1.333987 | 1.079273 | not measured | not measured | bvh-index |
| bunny | 1.000000 | 1.059301 | 0.996948 | **0.987654** | 1.006959 | 5.878181 | 1.465722 | 1.132614 | not measured | not measured | bvh-index |
| dragon_res4 | 1.000000 | 1.052659 | 1.013038 | **0.984205** | 1.127407 | 6.079619 | 1.511498 | 1.173582 | not measured | not measured | bvh-index |
| dragon_res3 | 1.000000 | 1.290533 | 1.017423 | **0.983474** | 1.467432 | 6.640440 | 1.588618 | 1.197933 | not measured | not measured | bvh-index |
| crytek_sponza | 1.000000 | 1.775063 | 0.936549 | 0.937900 | **0.472490** | 9.801179 | 2.952910 | 1.642484 | not measured | not measured | uniform-grid |

## Not measured

- `octree`: not measured. nosp_structsel's reason: attcs/OrthoTree parks stucked boxes on INTERNAL nodes; CountedTree has no way to carry primitives on an internal node, so an export would have to invent children the library does not have
- `kdtree`: not measured. nosp_structsel's reason: indexicon kd builds node regions from the full-float-range default narrowed only by cuts at primitive CENTRES, so node regions are not primitive bounds and an exported tree could not answer rays correctly; unsound to export, not merely unreachable

## Skipped meshes

- rungholt: projected 117178 s exceeds 7200 s: panel 55200 s from crytek_sponza (2157.2 s for 262000 triangles) + datagen 61978 s from crytek_sponza (2422.1 s for 262000 triangles)
