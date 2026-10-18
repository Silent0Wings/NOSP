# tinybvh vs the project's SAH builder (high_depth_complexity.obj.txt)

high_depth_complexity.obj.txt (192 triangles), 64 OrbitRig views, 64^2 rays per view (GenerateRayGrid), every tree traced by the project's TraversalKernel; composite = Ct*boxTests + Ci*triTests (Ct 1, Ci 1.2), mean per view. tinybvh: jbikker/tinybvh 1.9.0 (external/tinybvh/VENDOR.md), converted by BuildTinyFlatBVH (children ordered low side first, as the kernel assumes). Hit/miss disagreements are counted against the project's SAH tree.

| tree | nodes | prim refs | FlatBVH layout | box tests | tri tests | composite | vs project SAH | hit/miss disagreements |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| project SAH (SplitConstrainedBuilder::BuildDefaultSAH) | 159 | 192 | None | 24492.7 | 5219.3 | 30755.9 | 1.0000 | 0 |
| tinybvh binned SAH (Build) | 159 | 192 | None | 24492.7 | 5219.3 | 30755.9 | 1.0000 | 0 |
| tinybvh SBVH (BuildHQ) | 159 | 288 | PrimIndexCountMismatch | 24492.7 | 5219.3 | 30755.9 | 1.0000 | 0 |
| project SAH, children re-ordered low-first (diagnostic) | 159 | 192 | None | 24492.7 | 5219.3 | 30755.9 | 1.0000 | 0 |

SBVH duplicates triangle references across leaves (prim refs > triangles), so it cannot satisfy the FlatBVH leaf-partition clause; the kernel traces it correctly regardless (see the disagreement column).
