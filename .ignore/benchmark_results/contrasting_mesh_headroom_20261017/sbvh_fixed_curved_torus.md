# tinybvh vs the project's SAH builder (curved_torus.obj.txt)

curved_torus.obj.txt (768 triangles), 64 OrbitRig views, 64^2 rays per view (GenerateRayGrid), every tree traced by the project's TraversalKernel; composite = Ct*boxTests + Ci*triTests (Ct 1, Ci 1.2), mean per view. tinybvh: jbikker/tinybvh 1.9.0 (external/tinybvh/VENDOR.md), converted by BuildTinyFlatBVH (children ordered low side first, as the kernel assumes). Hit/miss disagreements are counted against the project's SAH tree.

| tree | nodes | prim refs | FlatBVH layout | box tests | tri tests | composite | vs project SAH | hit/miss disagreements |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| project SAH (SplitConstrainedBuilder::BuildDefaultSAH) | 439 | 768 | None | 23261.9 | 4873.2 | 29109.8 | 1.0000 | 0 |
| tinybvh binned SAH (Build) | 831 | 768 | None | 27224.2 | 2742.3 | 30514.9 | 1.0483 | 0 |
| tinybvh SBVH (BuildHQ) | 831 | 1152 | PrimIndexCountMismatch | 27224.2 | 2742.3 | 30514.9 | 1.0483 | 0 |
| project SAH, children re-ordered low-first (diagnostic) | 439 | 768 | None | 23271.8 | 4925.6 | 29182.5 | 1.0025 | 0 |

SBVH duplicates triangle references across leaves (prim refs > triangles), so it cannot satisfy the FlatBVH leaf-partition clause; the kernel traces it correctly regardless (see the disagreement column).
