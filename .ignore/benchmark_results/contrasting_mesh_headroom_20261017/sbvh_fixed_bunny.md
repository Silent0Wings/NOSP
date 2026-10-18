# tinybvh vs the project's SAH builder (bunny)

bunny (4968 triangles), 64 OrbitRig views, 64^2 rays per view (GenerateRayGrid), every tree traced by the project's TraversalKernel; composite = Ct*boxTests + Ci*triTests (Ct 1, Ci 1.2), mean per view. tinybvh: jbikker/tinybvh 1.9.0 (external/tinybvh/VENDOR.md), converted by BuildTinyFlatBVH (children ordered low side first, as the kernel assumes). Hit/miss disagreements are counted against the project's SAH tree.

| tree | nodes | prim refs | FlatBVH layout | box tests | tri tests | composite | vs project SAH | hit/miss disagreements |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| project SAH (SplitConstrainedBuilder::BuildDefaultSAH) | 3265 | 4968 | None | 33929.7 | 4841.3 | 39739.3 | 1.0000 | 0 |
| tinybvh binned SAH (Build) | 5577 | 4968 | None | 35977.9 | 2974.2 | 39547.0 | 0.9952 | 0 |
| tinybvh SBVH (BuildHQ) | 5737 | 7452 | PrimIndexCountMismatch | 35748.4 | 2967.4 | 39309.2 | 0.9892 | 0 |
| project SAH, children re-ordered low-first (diagnostic) | 3265 | 4968 | None | 34027.9 | 4884.2 | 39889.0 | 1.0038 | 0 |

SBVH duplicates triangle references across leaves (prim refs > triangles), so it cannot satisfy the FlatBVH leaf-partition clause; the kernel traces it correctly regardless (see the disagreement column).
