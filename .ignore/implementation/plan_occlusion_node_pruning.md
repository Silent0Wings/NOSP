# Plan: a network that switches off tree nodes from the camera position (idea 100)

**Plan Status:** DONE 2026-11-13: PASS (owner round 50). Was PLANNED 2026-11-13. Implementation only (owner, 2026-11-13: "plan + worker but no build or running allowed, just coding"); queued after idea 99. The gate in section 2 was declared by the owner in round 50. Backlog: `occlusion-node-pruning`. Folder: `playground/100_occlusion_node_pruning/`.

**Source:** the owner's question of 2026-11-13: feed the camera position; train on the state of an already built spatial partition of a mesh plus occlusion data collected from N views, to predict which boxes to disable and so cut the search for the visible part of the mesh. Measure (owner's choice, "simplest"): fewer triangles drawn, GPU draw time as ideas 96 to 98.

## 1. Why

Ideas 79 to 98 switch off idea 79's flat triangle groups, decided once per view ball (96 balls). This idea builds a tree over those groups once per mesh, and a network maps the exact camera position to a keep or drop per tree node, so a dropped node removes its whole subtree in one test, and the answer is per position, not per ball.

## 2. Gate (declared by the owner in the goal of 2026-11-13, round 50, before any run)

Declared word for word by the owner (round 50); first written by the main session.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of the node-pruning network (its kept tree nodes' groups, then exact back-face culling at the view's camera position) / that of exact back-face culling at the camera position alone, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

Reported, never gated: nodes tested per view (the walk's cost), the ONNX inference time per view (CPU, Python, onnxruntime), kept triangles, holes on the held-out views (share of visible groups dropped), against idea 96's network kept mesh on the same views.

## 3. Design (frozen interfaces for the workers)

### 3.1 The tree (built once per mesh, pure, `scripts/node_core.py`)

- Leaves are idea 79's groups (its tool's prepare output: per group centroid, normal, cone, area, triangles; read from idea 95's prepare folder `07_prepare/<mesh>/groups.*`, the worker confirms the file name in `playground/79_view_culled_imposter_buckets/cpp/src/nosp_x79_buckets.cpp` prepare mode).
- `build_tree(centroids, triangles) -> Tree`: a binary tree, top-down median split of the group centroids along the longest axis of their box, until one group per leaf; nodes in breadth-first order, arrays `left`, `right` (-1 for a leaf), `group` (-1 for an inner node), `box_min`, `box_max`, `triangles` (summed). Deterministic (ties by group index).
- `node_labels(group_visible (V, G) bool, tree) -> (V, N) bool`: a node is visible on a pose when any group under it is.

### 3.2 The labels (C++, `x100` tool `--mode labels`)

- For each training pose (idea 85's poses of idea 95's run, the rows idea 79 trains on: its train split of cap and interleaved rows, the worker reads idea 79's labels and train stages for the split), cast `--rays` x `--rays` primary rays through the pose's camera (fovy of the pose) against the mesh (idea 79's closest-hit code in `x79_labels.cpp` / `x79_measure.cpp`, compiled by path), and mark each group hit by any ray. Output `PREFIX_visible.bin`: uint8 (V, G) row-major, and `PREFIX_rows.txt`: the pose rows in order. `--rays` 128 (config).

### 3.3 The network (`scripts/train_nodes.py`, torch on CPU, as idea 79's `train_masks.py`)

- Input per pose, 5 floats: unit(camera - rig) (3), log(|camera - rig| / unit_radius), and 1.0 (bias column) — camera position only, as the owner asked; no per-node features.
- Output: N logits, one per node (multi-label), BCE with positive weight from the label balance; an MLP of 3 hidden layers of 256 (config), Adam, early stop on a held-out tenth of the training poses; seeds 1337, 2024, 7.
- Threshold: per seed, `tau` = the largest value such that on the calibration poses at most `hole_budget` (config 0.001) of the visible groups would be dropped by the walk (3.4); a quantile rule written as a pure function `choose_tau(probs, labels, tree, budget)`.
- Export ONNX: input "camera" (batch, 5), output "keep_prob" (batch, N).

### 3.4 The walk and the masks (pure, `scripts/node_core.py`)

- `walk(keep_prob (N,), tau, tree) -> (kept_groups bool (G,), nodes_tested int)`: from the root, a node with keep_prob < tau drops its whole subtree; otherwise its children are tested; a kept leaf keeps its group.
- For each held-out view (idea 96's `cap_far_rows` of the mesh): inference at the view's camera position (offline, in the flow, ONNX), the walk, and the view's group-removal row written to `PREFIX_viewmask.bin`: uint8 (views, G), 1 = remove the group, in the order of the view rows file.

### 3.5 The draw (C++, `x100` tool `--mode draw`)

- A copy of idea 92's tool (`playground/92_gpu_draw_batched/cpp/`), with idea 79's sources by path, and one change: an arm `NAME=viewmask:PATH` reads a (views, G) removal file, row k for the k-th row of `--view-rows`, and its kept mesh for that view is: the row's groups removed, then `MarkBackfaceRemoval` at the camera position (ball radius 0), then `ApplyBallVeto` at the camera position (radius 0), as idea 92's `BuildPlan` does per entry. A new arm kind `NAME=backface_point` is exact back-face culling at the camera position (radius 0) with the ball veto. Everything else (N = 512 draws per query, the order rule, the A/A full and full_b, fresh uploads per view, the header) is idea 92's. Output columns as idea 92's `PREFIX_draw.csv`.

### 3.6 The flow (`scripts/run_flow.py`)

- Loads idea 96's flow by path (as idea 97 does) for the meshes, poses, idea 95's prepare and the draw entries. Stages: `source` (pins), `tool` (pin, `--self-check`), `tree` (3.1 per mesh), `labels` (3.2), `train` (3.3, 3 seeds), `masks` (3.4: inference timed per view, reported), `draw` (3.5: arms backface_point and one viewmask per seed), `score` (idea 95's per-tier pooled statistic with back-face_point as the denominator), `summary`.
- `configs/node_pruning.json`: rays 128, MLP widths, hole_budget 0.001, seeds, idea 92's draw settings with order seed 20261300, empty pins.
- `tests/test_node_pruning.py`: pure tests: the tree on a few points (every group in exactly one leaf, boxes contain their children), node_labels, walk (a dropped node removes its whole subtree; tau 0 keeps everything), choose_tau on a hand case, the gate text in this plan.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/100_occlusion_node_pruning/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x100_node_pruning.cpp`, `cpp/src/x100_gl_timer.hpp`, `cpp/src/x100_gl_timer.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/node_core.py`, `scripts/train_nodes.py`, `scripts/run_flow.py`, `configs/node_pruning.json`, `tests/test_node_pruning.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate, and only then runs.

## 5. Limits

- The denominator is exact back-face culling at the camera point, which a renderer can do on the GPU for free; the gain must come from occlusion the network finds.
- The network sees only the camera position, so a moving object or a changed mesh needs new labels and training.

## 6. Execution log

2026-11-13: Caveat found by a read-only review (2026-11-13): on T100k_1 seed 1337 the walk kept every group (tau 2.6e-6), ratio 1.0000, and seed 2024 kept 99.4 %; the T100k tier passed on the median of its 3 meshes. Beyond back-face, the network removes 1.3 % (T100k_1) to 45 % (T100k_3) of triangles. Only 8-33 % of groups are visible per held-out view while the network keeps 41-100 %: about 2-3x the gain is left. Causes: tau pinned near 0 by a 0.1 % group-hole budget on about 40 far calibration rows; 128 x 128 label rays miss small far groups; a centroid-median tree mixes each object's front and back. [ambigious] [need revision]

2026-11-13 (main session, round 50): built clean; self-check and 34 unit tests pass; pins filled. Quick run: every stage through the draw on the RTX 3080 (quick pair: 57 nodes, 36 microseconds of inference per view, no hole), INCOMPLETE on its one-mesh, 3-round A/A (3.1 % half-width), as a quick run may. Audit (fable, read-only): no S0. S1 fixed: a node visible on every fit pose (the root) had pos_weight 0 and an unconstrained logit, so a stray low probability could drop the whole mesh: pos_weight is now clipped to [1, 100]. S2 fixed: only removable groups count toward tau's hole budget and the reported holes and kept counts (a non-removable group is always drawn); the label grid is aimed at the mesh's bounding disc (idea 79's TightFovy), not the pose's full fovy, so far views label their visible groups; tau is calibrated on the held tenth's far-shell poses (the gated views are far), inside the training split. S3 fixed: the ONNX session is built before the timed inference loop. Inherited rules that can drop meshes or stop the run: pin mismatches, no AC power, the renderer, the free-disk limit, the 6 GB VRAM bound, a tier with fewer than 3 meshes, a failed A/A (all INCOMPLETE); none enforces holes (idea 89's demotion is not read).

2026-11-13: planned; workers started on implementation only (no build, no run, no training).
