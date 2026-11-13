# Plan: learned batching of tree nodes per camera region (idea 110)

**Plan Status:** PLANNED 2026-11-13. Implementation only; the gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Backlog: `learned-node-batching` (speculative, to be added on the owner's yes). Folder: `playground/110_learned_node_batching/`.

**Source:** the owner's line of 2026-11-13, "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X", with X = draw calls (batching). Picked from the assistant's list in `.ignore/ideas_spatial_x_picks_2026-11-13.md` (pick 5), "Learned batching of tree nodes per camera region", optimised for draw calls, uses camera views.

## 1. Why

Each draw call costs CPU time in the driver and a state change on the GPU. Engines batch the visible geometry of a spatial tree into a few draws, usually at a fixed tree depth. The cut that is best for one camera region (few visible groups in one place, many in another) is not the same everywhere. A network that reads the exact camera position predicts, per tree node, whether the node should be drawn as one batch from there, so batch sizes follow the view instead of a fixed level.

## 2. Gate (PROPOSED 2026-11-13; not yet confirmed by the owner)

Proposed by the main session for owner confirmation (multiple choice) before any run. Until the owner confirms it, no run is allowed.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU time on the RTX 3080 of the visible groups drawn in the batches of the learned cut (one draw call per batch; the batches are the stop nodes of the walk on the network's per-node batch probabilities from the camera position, split by synthetic material) / the pooled GPU time of the same visible groups drawn in fixed-depth batches (one draw call per tree node at depth 6 and material) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the fixed-depth batches timed twice, from two separate uploads) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness are reported only.

## 3. Design (frozen interfaces for the workers)

### 3.1 Shared basis and synthetic content

- Meshes, poses and held-out views: idea 96's 9 merged meshes (T100k, T250k, T500k) and their `cap_far_rows` (idea 89's cap_holdout, shells 2, 4, 8), through idea 96's flow, loaded by path as idea 97 does.
- Tree: idea 100's `build_tree` (`playground/100_occlusion_node_pruning/scripts/node_core.py`) over idea 79's groups (centroids and triangle counts from idea 95's prepare folder; the file name is a TODO for the main session).
- Visibility: idea 100's per-pose group labels (its tool's `--mode labels`, 128 rays per pose). Both arms draw exactly these visible groups, so the gate measures batching only.
- Synthetic material: the meshes carry no materials, so each group gets a material id from `split_materials(G, 4, 20261110)` (seeded `numpy.random.default_rng`). A draw batch never mixes materials, as a real state change would not.
- Network inputs: the camera features of idea 100 (`camera_features`, 5 floats). The training poses are idea 100's training rows.

### 3.2 The two batchings (pure, `scripts/learned_node_batching_core.py`)

- Baseline, fixed-depth batching (the usual engine technique for a spatial tree): every group is drawn under its ancestor at depth 6 (`ancestors_at_depth`), and each (node, material) pair of a view is one draw call (`batch_ids`).
- Learned cut: the network gives `batch_prob` per pose and node (ONNX input "camera" (batch, 5), output "batch_prob" (batch, N)). `learned_cover(batch_prob, tau, tree)` walks from the root: a node with `batch_prob >= tau` is a stop node and covers its whole subtree; a leaf always stops. Then `batch_ids` splits by (stop node, material). tau = 0.5, frozen.
- Training target (per pose and node, `cut_labels`): a node is a cut node when it holds 1 to `max_batch` (64) visible groups and its parent holds more. The cut nodes cover each visible group exactly once. Trained with BCE, idea 100's MLP style (3 hidden layers of 256), seeds 1337, 2024, 7, early stop on a tenth of the training poses.

### 3.3 The batch files (written by the flow, read by the tool)

- One int32 file per arm and mesh, `(views, G)` row-major, value = the draw batch id of the group in that view (dense per view), -1 = not drawn (hidden).
- Arms: `fixed` (fixed-depth batches), `fixed_b` (the same file, a separate upload: the A/A control), `learned_seedS` for S in 1337, 2024, 7.

### 3.4 The tool `nosp_x110_learned_node_batching` (C++, copy of idea 92's tool)

- Per view and arm: upload the kept mesh (the visible groups in batch order), then one draw call per batch id, inside one GPU timer query (`GL_TIME_ELAPSED`, idea 92's timer by path through idea 97's `x97_gl_timer`), N repeats, warm-up, idea 80's order rule, as idea 92's tool.
- Arg `--arm NAME=batches:PATH` reads the int32 file. Flags `--views V --groups G` give its shape.
- Output `PREFIX_draw.csv`, columns: `view,arm,draw_calls,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median`. Exit codes 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without `--allow-battery`.

### 3.5 The flow (`scripts/run_flow.py`)

- Stages: `source` (pins), `tool` (pin, `--self-check`), `tree` (idea 100's `build_tree` per mesh), `train` (3 seeds, pinned trainer command), `batches` (ONNX inference per view, timed and reported; the learned and fixed batch files), `timing` (the tool per mesh), `score` (per tier, idea 93's pooled_core: the A/A control and the pooled worst-seed median of learned / fixed with its joint CI), `summary` (GateSpec decide, one row per tier).
- Config `configs/learned_node_batching.json`: fixed depth 6, max batch 64, tau 0.5, 4 materials with seed 20261110, idea 92's draw settings with order seed 20261310, empty pins and `tool_sha256`.
- Pure tests only in `tests/test_learned_node_batching.py`.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/110_learned_node_batching/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x110_learned_node_batching.cpp`, `cpp/src/x110_batches.hpp`, `cpp/src/x110_batches.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/learned_node_batching_core.py`, `scripts/run_flow.py`, `configs/learned_node_batching.json`, `tests/test_learned_node_batching.py`, `run_all.bat`, `README.md` |

The main session then wires the TODOs, builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Limits

- Visibility is idea 100's label set for both arms and is not timed. A real frame pays for finding the visible groups, which both arms share, so the ratio is a fair comparison of batching only.
- The learned cut is trained on the reference cut rule of section 3.2, not on the GPU time. The network sees only the camera position, so a moving object or a changed mesh needs new labels and training.
- Materials are synthetic. The result depends on the driver's cost per draw call and per state change, which the synthetic materials only approximate.
- The fixed-depth baseline is one standard choice. A tuned depth per mesh would be a second baseline, not in this gate.

## 6. Execution log

2026-11-13: planned; one haiku worker wrote the Python and the C++ in one brief (implementation only: no build, no run, no training, no git). The main session fixes every TODO(main session) below before any build.

Open TODO(main session) items, as left by the worker:
- Idea 79's prepare file for the groups (name and columns) for `read_groups`; the tree stage ends INCOMPLETE until pinned.
- Idea 100's label output folder for `read_visible`, and the camera positions of the held-out views (`view_cameras`).
- The batching network trainer command (`train_cli`); empty ends the train stage INCOMPLETE.
- The per-mesh info keys the flow reads but idea 96 may not provide under these names: `unit_radius`, `train_cameras`, `groups` (the group count), `view_cameras`; and that `G.series` returns the per-view values in view order.
- The C++ mesh upload, draw loop, GPU timer and AC-power check: wired from idea 92's tool and idea 97's timer; until then the tool exits 2.
- All pins and `tool_sha256` are empty; filled only after the source runs are confirmed.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 110 is written (plan plus playground folder); nothing was built, run, trained or tested, and no git was used.
> 
> Files:
> - `C:\Users\Gica\Github_Clones\NOSP-\.ignore\implementation\plan_learned_node_batching.md`
> - `C:\Users\Gica\Github_Clones\NOSP-\playground\110_learned_node_batching\` (scripts, configs, cpp, tests, run_all.bat, README.md)
> 
> Gate (PROPOSED, in the plan and core): learned-cut batches / fixed-depth-6 batches, pooled per tier, worst of 3 seeds; CI upper < 1; A/A half-width ≤ 0.5 %, ratio within 0.25 % of 1; image quality reported only.
> 
> TODO(main session):
> - Groups file for `read_groups` (idea 79 prepare).
> - Idea 100 label reader `read_visible`.
> - Trainer command (`train_cli`).
> - Per-mesh info keys: `unit_radius`, `train_cameras`, `groups`, `view_cameras`; `G.series` order.
> - C++ mesh upload, draw loop, GPU timer and AC check (tool exits 2 until wired).
> - All pins and `tool_sha256` are empty.
