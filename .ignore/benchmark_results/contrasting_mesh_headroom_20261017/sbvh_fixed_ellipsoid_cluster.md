# tinybvh vs the project's SAH builder (ellipsoid_cluster.obj.txt)

ellipsoid_cluster.obj.txt (720 triangles), 64 OrbitRig views, 64^2 rays per view (GenerateRayGrid), every tree traced by the project's TraversalKernel; composite = Ct*boxTests + Ci*triTests (Ct 1, Ci 1.2), mean per view. tinybvh: jbikker/tinybvh 1.9.0 (external/tinybvh/VENDOR.md), converted by BuildTinyFlatBVH (children ordered low side first, as the kernel assumes). Hit/miss disagreements are counted against the project's SAH tree.

| tree | nodes | prim refs | FlatBVH layout | box tests | tri tests | composite | vs project SAH | hit/miss disagreements |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| project SAH (SplitConstrainedBuilder::BuildDefaultSAH) | 431 | 720 | None | 22322.8 | 4302.6 | 27485.9 | 1.0000 | 0 |
| tinybvh binned SAH (Build) | 703 | 720 | None | 23795.0 | 2502.2 | 26797.7 | 0.9750 | 0 |
| tinybvh SBVH (BuildHQ) | 703 | 1080 | PrimIndexCountMismatch | 23795.0 | 2502.2 | 26797.7 | 0.9750 | 0 |
| project SAH, children re-ordered low-first (diagnostic) | 431 | 720 | None | 22385.2 | 4369.6 | 27628.7 | 1.0052 | 0 |

SBVH duplicates triangle references across leaves (prim refs > triangles), so it cannot satisfy the FlatBVH leaf-partition clause; the kernel traces it correctly regardless (see the disagreement column).
