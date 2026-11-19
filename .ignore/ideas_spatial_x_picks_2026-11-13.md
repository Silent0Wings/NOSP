# 15 candidate ideas: spatial partition + camera views, optimised for X (2026-11-13)

Not yet in the backlog; the owner confirms before any is added. Each one trains a small model on a tree built once plus data from many camera views. Ideas 101-105 (occlusion queries, node LOD, ray subtree skip, draw order, streaming) are already planned and not repeated here.

| # | Idea | Optimised for X | Uses camera views? |
|---|---|---|---|
| 1 | Learned light list per screen tile | lights evaluated per tile (tiled light culling) | yes |
| 2 | Learned depth slicing of the camera's clusters | empty or overfull light clusters (clustered shading) | yes |
| 3 | Adaptive froxel resolution per region | fog and volumetric lighting cost | yes |
| 4 | Shadow-caster culling from the light's view | triangles drawn into shadow maps | light views |
| 5 | Learned batching of tree nodes per camera region | draw calls (batching) | yes |
| 6 | Per-instance culling for many copies of one mesh (extends idea 37) | instances drawn (GPU instancing) | yes |
| 7 | Material and state sort learned together with draw order | state switches plus overdraw | yes |
| 8 | Texture mip residency predicted from the camera path | texture memory and streaming stalls (mipmapping) | yes |
| 9 | Mouse picking: test the likely-hit node first | picking ray cost | yes |
| 10 | Gameplay raycasts reusing idea 103's subtree skip | query ray cost | yes |
| 11 | Collision broad phase: learned pair pruning per region | candidate collision pairs | no, object motion |
| 12 | Nearby-object queries: learned search radius per cell | cells scanned (AI proximity) | no |
| 13 | Moving scenes: learned refit-or-rebuild per tree node | structure update cost | no |
| 14 | Reflection probe choice per region | probes sampled | yes |
| 15 | Frustum test early stop for nodes fully inside the view | box tests (frustum culling) | yes |

Recommended first: 1, 4, 5, 8 (closest to what is built, easiest to measure). 11-13 are a different line: they learn from object motion, not from camera views.
