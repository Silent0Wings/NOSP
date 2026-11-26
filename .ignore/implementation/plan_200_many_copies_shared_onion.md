# Plan: idea 200, many copies of one mesh: one model, one shared onion cache of cell masks, batched misses

Status: PLAN DRAFT, 2026-11-26, from the owner's chat of that day. Nothing built, nothing run. The gate is NOT decided: it goes to the owner as a multiple choice before any timed build. Count first.

## Owner's idea
Take the winning hiding ideas (the model predicts which parts of the mesh to hide from the camera) and show that many
instances of the same mesh can share ONE model and ONE cached onion. One instance of the mesh lives on the GPU; the GPU
draws it hundreds of times or more at different positions. The cache stores what is to be hidden; every copy fills the
same cache and improves it over time.

## Owner's rules for this idea (2026-11-26)
- The hiding unit is the spatial-partition cell: the answer is an on/off mask over cells, one mask per copy.
- Not pixel perfect: with hundreds or thousands of meshes a small missing part is not a problem. Missing parts are
  reported, never gated.
- STATED LIMIT OF THE TEST: copies are moved, rotated and uniformly scaled. No stretch (non-uniform scale), no
  deformation; the result makes no claim about them. This sentence goes into the scope, the gate text and the book page.

## What exists
- 166: the scene (10, 40, 160 instanced objects, up to 38 million triangles, walk-through paths, per-object frustum and
  depth-pyramid baselines).
- 168 (winner): stored tables of winners 145 and 147, one table per mesh shared by every copy, looked up with the camera
  in the copy's own frame; no network. 169 (winner): the same for shadow-caster tables.
- 167: the onion caches of 160 and 165 plus the network on a miss, ONE CACHE PER OBJECT; its run is invalid. First task:
  read why, and how 166 draws its copies.
- 149 (winner): the owner's GPU-resident visibility network (occlusion, frustum, back-face).

## Design
- One mesh, one model, one onion cache per unique mesh. A cache entry = a view bucket (direction and distance as seen
  from the mesh) and the cell mask to hide from there (64 cells = 8 bytes).
- Per copy and frame: on-screen test, then the cache lookup with the camera in the copy's frame; a hit needs no network.
- All of a frame's misses go to the network in one batched GPU call; the answers are written to the shared cache.
- The tolerance for missing parts allows coarse buckets, hysteresis, and coarser buckets for far copies.
- Covered by the shared cache: parts hidden by the mesh itself and parts facing away. Not covered: a copy hidden behind
  a different object (scene layout): the scene's depth test handles it on top.

## Step 1: the count
On 166's scene at 10, 40, 160 (and more if the scene allows): shared-cache hit rate and network calls per frame against
copy count; share of visible cells wrongly hidden by copy count and distance. Go if the hit rate climbs with the count.

## Step 2 (gate by the owner's multiple choice)
Frame time against 166's baselines and against winner 168's tables; time by part (lookup, batched inference, draw list,
draw) with shares; inference on the CPU and on the GPU, batch 1 and batched.

## Survey of 2026-11-26 (facts that correct this plan)
- Idea 167 is invalid because its tool read another mesh's part table for every object; idea 171 is the corrected tool (PASS). Both keep ONE CACHE PER OBJECT. The shared cache per mesh and the batched misses are what is new here.
- Idea 166's scene has 9 unique meshes; at 160 objects each mesh has 17 or 18 copies. Copies are moved and rotated about the up axis; there is NO scaling at all. So the count adds single-mesh scenes (every object is T100k_1: 10, 40, 160 copies, and 640 if the layout allows).
- A mask is per part of at most 64 triangles: 1464 parts at T100k_1, about 3315 at T250k_1, about 6300 at T500k, so 183 to 790 bytes per cache entry, not the 8 bytes assumed above.
- Ground truth per part needs a GPU render (the x149 tool's labels mode); the count measures holes on a sample.
- Winner 149's own record: the network alone (V1) is slower than the whole mesh; the table (V3) wins by 36 to 52 %; the gain holds for a slow camera only (idea 163).
