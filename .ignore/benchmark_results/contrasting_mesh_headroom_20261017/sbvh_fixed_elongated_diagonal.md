# tinybvh vs the project's SAH builder (elongated_diagonal.obj.txt)

elongated_diagonal.obj.txt (260 triangles), 64 OrbitRig views, 64^2 rays per view (GenerateRayGrid), every tree traced by the project's TraversalKernel; composite = Ct*boxTests + Ci*triTests (Ct 1, Ci 1.2), mean per view. tinybvh: jbikker/tinybvh 1.9.0 (external/tinybvh/VENDOR.md), converted by BuildTinyFlatBVH (children ordered low side first, as the kernel assumes). Hit/miss disagreements are counted against the project's SAH tree.

| tree | nodes | prim refs | FlatBVH layout | box tests | tri tests | composite | vs project SAH | hit/miss disagreements |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| project SAH (SplitConstrainedBuilder::BuildDefaultSAH) | 195 | 260 | None | 11680.9 | 1466.9 | 13441.2 | 1.0000 | 0 |
| tinybvh binned SAH (Build) | 289 | 260 | None | 12103.0 | 798.5 | 13061.2 | 0.9717 | 0 |
| tinybvh SBVH (BuildHQ) | 295 | 390 | PrimIndexCountMismatch | 12113.1 | 794.1 | 13066.0 | 0.9721 | 0 |
| project SAH, children re-ordered low-first (diagnostic) | 195 | 260 | None | 11748.6 | 1501.0 | 13549.8 | 1.0081 | 0 |

SBVH duplicates triangle references across leaves (prim refs > triangles), so it cannot satisfy the FlatBVH leaf-partition clause; the kernel traces it correctly regardless (see the disagreement column).
