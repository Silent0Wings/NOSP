# Plan: idea 181, n orientation trees: one tree per camera-facing region of the same mesh

Date: 2026-11-25. Status: PLAN ONLY. Nothing built, nothing run. Gate PROPOSED, not confirmed.
Folder (to create at build time): `playground/181_orientation_trees/`. Outputs: `playground/_output/181_orientation_trees/`.
Tool: `nosp_x181_orient_trees` (builder + chooser), built into `build-variants/x181/`. Traces by CALLING idea 182's tracer.
Build order: idea 182 first (`plan_182_gpu_tracer_remeasure.md`). 181 starts when 182's picture checks pass.
Plain English. Every time below is an estimate until the quick run measures it.

## Goal

Owner's idea, verbatim: "what if we create n trees for the same mesh? and optimised the camera facing area into a traversal
optimised tree that is aware of which orientation will need a spatial split; we either train a model to do this or cache it
and use knn."

So: split the sphere of view directions into n regions. For each region build one tree, offline, that holds only the
triangles a camera in that region can see, with its splits chosen for that view direction. At run time pick the tree of the
nearest region (a table lookup) and trace camera rays through it on the GPU. Judged in real milliseconds, everything counted.

## What exists today, and how 181 differs (checked in the repo)

- Winner 14 picks, per view, between whole STRUCTURE TYPES (BVH, grid, R-tree ...), each built once over the whole mesh. Its
  gate is structural; the per-view gain (5.7 %) is in-sample and in cost units (`winning_ideas/14_.../README.md:15,119,122`).
- Winners 75 / 81 keep up to 153 whole-mesh trees that differ ONLY in the root plane (two bvh-index subtrees joined under an
  axis plane) and pick one per view by a nearest-neighbour lookup on recorded costs. Gain 2 to 7 % at the median; 17 to 564
  MB per mesh; CPU only (`winning_ideas/75_.../README.md:38,60,69`, `GRADUATION.md:8`). Idea 83 cut that to 8 trees.
- 181 is different in three ways: (1) each tree holds only the triangles seen from its region, so it is smaller and
  shallower; (2) every split in the tree, not only the root, is chosen for that region's ray directions, with triangle
  cutting (true spatial splits) where it pays; (3) it is built for and measured on the GPU tracer.
- Same as 75: several trees per mesh, a nearest-neighbour pick. That part is proven and is reused by idea, not rebuilt blind.
- No GPU tracer exists in the repo (see plan 182's premise check). Winners 145 / 149 store which mesh PARTS are hidden per
  camera cell, for the 9 tier meshes on far views only. Bunny and the dragons have no such data.
- Word check: "SpatialSplit" in our engine means a split plane. Here "spatial split" means cutting a triangle's box between
  two children (the SBVH method). The engine has no such builder; tinybvh's `BuildHQ` has one (`tiny_bvh.h:65,181`).

## Honest expectation

A good tree walked front to back already skips most hidden triangles: the ray stops at the first hit. So removing hidden
triangles saves less than their share suggests. The gain must come from tighter and shallower trees, fewer box tests near
silhouettes, and a fixed near-to-far child order per tree (no per-node sign test in the shader). Guess: 5 to 20 % on closed,
dense meshes, less on the bunny. Step 1 measures the ceiling on the CPU count in minutes, before any GPU work.

## Design

Regions:
- n directions spread evenly on the sphere (6 = cube faces, 14, 26, 62). A view belongs to the nearest direction.
- Distance shells only if step 1 shows the visible set changes with distance by more than a set share (start 10 %): then 2
  shells (near: 0.4 to 1 radii, far: 2 to 8). Default: one shell.

(a) Which triangles go into a region's tree:
- Seen set: trace the full tree from K build views inside the region widened by a margin (K = 32, margin = the hysteresis
  band + a quarter of the region spacing), at 2048 x 2048, with 182's tracer; a triangle hit by any ray is kept.
- Safety: also keep front-facing neighbours (one ring) of kept triangles, to cover sub-pixel and border misses.
- Tier meshes: winner 149's stored hidden-part answers are READ as a second opinion (parts both sources call hidden); never
  the only source. A triangle the stored data hides but the trace saw is kept.
- Wrongly missing triangles are measured on held-out views (wrong pixels against the full tree, share and worst view) and
  shown in screenshots. Reported only, never a pass condition.

(b) How a region's tree is split (three candidate methods, cheapest first):
- M1 "direction-aware cost, cached" (recommended default). The usual cost rule weights a box by its surface area (rays from
  everywhere). For a region the rays come from a narrow cone, so weight a box by its area as SEEN from the region (projected
  area, averaged over the region's corners). Triangle cutting is tried at each node and kept when this cost drops. Children are
  stored near-first for the region. All offline, per mesh; the answer is the tree itself. No model.
- M2 "offline try-all per region". Build a handful of candidates per region (M1, plain SAH on the seen set, tinybvh's
  spatial-split tree on the seen set, 2 leaf sizes) and keep the one with the lowest counted cost on the region's build views.
  The winner per region is cached; run time is the same lookup. This is the owner's "cache it and use knn" option.
- M3 "learned chooser" (not built unless needed). Only useful to skip the try-all for a NEW mesh. It would call a tree
  winner's model unchanged (56's classifier for the root plane) and be judged on build time. Out of the first build.

Layout: nodes separate per tree; one shared triangle buffer; each tree has its own id list (longer where triangles are
cut). All n trees stay on the GPU in one node buffer. Memory per mesh and n is reported (nodes, id lists, shared triangles).

Chooser at run time (CPU, its answer is used by the host): nearest region = n dot products, or a small direction table.
Estimate under 0.1 microsecond, counted in the frame. Hysteresis: stay on the current tree until the camera is more than the
band (start 3 degrees) inside another region. A switch is one buffer offset; measured.

Fallbacks: the full tree is always resident. It is used for shadow and bounce rays, for a camera inside the mesh's box, and
when a region has no tree. Limit, stated up front: the gain is for camera rays only.

## Baselines (fairness is a requirement)

- B1: one whole-mesh tree from tinybvh `BuildHQ` (SAH with spatial splits), traced by the same shader.
- B2: one whole-mesh tree from OUR builder with the plain surface-area rule and triangle cutting on: the same code as the
  region trees, so builder quality is equal. The gate's baseline is the better of B1 and B2 per mesh.
- Ablations (reported): seen set only with the plain rule; whole mesh with the direction-aware rule (n whole-mesh trees).
  These say which half of the idea carries the gain.
- Winner 75's pick and idea 83's 8-tree library on bunny, dragon_res3 and dragon_res4 (the meshes they recorded), traced by
  182; winner 14's best binary structure per view where recorded. Reported beside, same views.
- A/A: two copies of the baseline tree.

## What is reused

By call only (pinned sha256, never edited):
- Idea 182's tool: tracer, counting mode, timing mode, screenshots, fair-timing rules. Tree files in 182's format.
- Engine builders through `build/nosp_core.lib`; tinybvh for B1; the CPU counted kernel for the second arm.
- Winner 149's networks and stored answers (read), idea 95/96's 9 tier meshes, `external/3d/` bunny and dragon_res1..4,
  idea 72's pose generator settings.
By copy into the new folder: idea 76's nearest-neighbour lookup rule (for M2's pick table), idea 80's bootstrap maths.

## New files (all inside `playground/181_orientation_trees/`)

- `README.md`, `run_all.bat`, `configs/gate.yaml` (status: PROPOSED), `configs/orient.json` (n sweep, margins, pins)
- `cpp/` (`nosp_x181_orient_trees.cpp`: seen-set reader, direction-aware builder with triangle cutting, tree writer,
  chooser with hysteresis, `--self-check`); no shader of its own
- `scripts/run_flow.py`, `scripts/regions.py`, `scripts/seen_set.py`, `scripts/choose_rule.py` (Python mirror of the
  chooser), `scripts/report.py`, `scripts/gate_math.py`
- `tests/` (regions cover the sphere, chooser hysteresis, every kept triangle once per tree, cut triangles keep the picture,
  fallback equals the full tree, gate maths, pins)

## Steps

1. Ceiling check, CPU count only, minutes, no GPU: on bunny and dragon_res4, n = 6 and 26, build plain-SAH trees over the
   exact seen set and count tests on held-out views against the whole-mesh tree. Early stop lives here.
2. Regions, seen set (through 182's tracer), safety ring; wrong-pixel measure and screenshots.
3. The direction-aware builder with triangle cutting; self-checks; B2 from the same code.
4. Chooser, hysteresis, all trees resident; tool picks equal the Python rule on 3 paths.
5. M2 try-all per region. Tuning views only: n, margin, band, leaf size. Frozen before held-out timing.
6. Flow, tests, pins, README, integrity static, screenshots stage. Stop: runs are queued for the owner's OK.

## Meshes, views and how n is chosen

- Meshes (14): bunny, dragon_res1..4, the 9 tier meshes (T100k, T250k, T500k x 3).
- Views: build views (32 per region) make the trees; 24 tuning views pick the settings; 256 held-out views per mesh (random
  directions, 3 distances, a seed never used for building) are timed. A slow orbit path (64 frames, 0.5 degrees per frame,
  crossing borders) measures switches and hysteresis.
- n: sweep 6 / 14 / 26 / 62 on the tuning views. Pick the smallest n whose time is within 1 % of the best. Report, per n:
  time ratio, wrong pixels, memory, build time. The gate uses the picked n only.
- Cost guess: a region sees about half the triangles, so n trees cost about n / 2 whole trees of nodes: at 500k triangles
  about 15 MB per whole tree, so about 200 MB at n = 26. Build: n + 2 trees and n x 32 seen-set frames per mesh, offline.

## Measurement

- Primary arm: GPU frame time of camera rays at 1920 x 1080 on 182's tracer, chooser and switch inside the timed frame.
- Second arm: CPU time, one thread, the uncounted kernel (as idea 80). Third: counted box and triangle tests.
- Cost breakdown, mandatory in the report, per mesh and arm: box tests, triangle tests, tree switch, upload (once), chooser,
  plus memory and offline build time. Timing rules are 182's (warm-up, timer queries, p50 / p95 / p99, shuffled arms, A/A,
  quiet machine, no git or sessions, cooldown 50 min after about 2 h unless below 47 C).
- Screenshots on every rendering run: region tree against full tree on 3 views per mesh class, at a region border, and the
  worst wrong-pixel view; a difference image; read before accepting.

## Training and inference: where, and time estimates

| piece | device | estimate |
|---|---|---|
| training | none in M1 and M2 | 0 |
| M3 (if ever opened) | training on the GPU only; inference at build time on the CPU, where the builder uses it, time counted | not planned |
| seen set, tree build, try-all | offline: GPU traces + CPU builder | rough guess 1 to 10 min per mesh at n = 26 |
| chooser | CPU (host uses the answer) | under 0.1 microsecond per frame, counted |
| trace | GPU compute (182) | rough guess 0.3 to 3 ms per 1080p frame |

## Quick and full runs (not started; queued for the owner)

- Quick (`run_all.bat --quick`, about 15 min, timeout 30 min, stall watch 5 min): bunny and dragon_res4, n = 6 and 26, M1,
  24 held-out views, 5 timed rounds, screenshots. Wiring and the full-run estimate. Never a verdict.
- Full (`run_all.bat`, rough estimate 3 to 4 h: n sweep and builds about 1.5 h, timing about 1.5 h; timeout 2 x the quick
  run's projection, stall watch 10 min): 14 meshes, 256 held-out views, all arms. One cooldown after about 2 h of GPU work.

## Proposed gate (PROPOSED; the owner picks one)

Common: RTX 3080, AC power, A/A within 0.25 % of 1 with half-width at most 0.5 %, else INCOMPLETE; 256 held-out views; 95 %
bootstrap range over whole views; chooser and switch counted; n and settings frozen on tuning views; wrong pixels, memory
and build time reported only.

- (A) RECOMMENDED: "Faster on the GPU than one good tree". For every mesh class (bunny + dragons; T100k; T250k; T500k): the
  median over the class's meshes of GPU frame time (orientation trees / the better of B1 and B2) is below 1 and its upper
  end is below 1. CPU time and counted tests are reported, not gated.
- (B) "Clearly faster". (A), and the median gain over all 14 meshes is at least 5 %, with no mesh slower (lower end above 1).
- (C) "Faster on both devices". (A), and the same ratio on the CPU arm has its upper end below 1 per class.
- (D) "Measurement only": no pass or fail; the n sweep and the two ablations are the result.

Why (A): it is the owner's question (does the picture get made faster on the GPU), against a baseline of equal builder
quality. If step 1 shows a ceiling under 5 %, I will say so and recommend (D) before anything is timed.

## Risks

- Wrong model (source 1): no model in the first build; the builder's cost rule is checked against counted tests in step 1.
- Thin data (source 2): the seen set comes from 32 views per region; too few leaves holes. Measured; K is raised if needed.
- Slow format (source 3): region trees use 182's node layout unchanged; cut triangles lengthen id lists (reported).
- CPU inference for GPU work (source 4): none. The only run-time decision is a table lookup whose answer the host uses.
- The baseline already skips hidden triangles; the gain may be a few percent (see Honest expectation).
- Holes at region borders and thin features. Reported only, but a picture with visible holes would make the idea
  unusable in practice; the report says so plainly if it happens.
- Memory grows with n; the smallest-n rule and idea 83's result (8 trees kept most of 75's gain) argue for a small n.
- Depends on 182. If 182's tracer is not exact, 181 waits.

## What would make me stop early

- Step 1: the counted ceiling (exact seen set, n = 26) is under 5 % on both bunny and dragon_res4. Ask the owner: (D) or rest.
- Step 2: wrong pixels above 1 % on held-out views after the safety ring and K = 64.
- Step 3: B2 (our whole-mesh builder) is more than 3 % slower than B1 (tinybvh): our builder is not good enough to be a fair
  base; fix it or build the region trees with tinybvh on the seen set instead.
- Quick run: region trees slower than the baseline on both meshes at n = 26.

## Build effort

About 2.5 worker days after 182: ceiling check and regions (half a day), seen set and builder with triangle cutting (1 day),
chooser, try-all and tuning (half a day), flow, tests, pins, README (half a day). Then the quick run (15 min) and, on the
owner's OK, the full run (3 to 4 h).
