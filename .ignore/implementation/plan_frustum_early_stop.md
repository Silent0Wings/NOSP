# Plan: a frustum test that stops early on tree nodes fully inside the view (idea 120)

**Plan Status:** PLANNED 2026-11-13. Implementation only; the gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Folder: `playground/120_frustum_early_stop/`. Backlog entry: to be added by the main session as a speculative entry, not yet in `.ignore/todo/todo.md`.

**Source:** the main session's list of 2026-11-13 (the "spatial x picks" list, `.ignore/ideas_spatial_x_picks_2026-11-13.md`, pick 15): a frustum test that stops early on nodes fully in view. Owner's line: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X". This idea cuts node box tests (frustum culling) and uses camera views.

## 1. Why

A hierarchical frustum walk tests every reached node's box against the six view planes (Ericson, *Real-Time Collision Detection*, ch. 7). A node whose box is fully inside the view needs no test for its children, and that stop is exact. A network that reads the camera position and look direction can say, before any test, that a node is surely inside the view; those nodes are accepted with no box test at all. The gain is the test cost that is left; the cost of a wrong accept is extra kept groups (overdraw), reported and not gated.

## 2. Gate (PROPOSED; not yet confirmed by the owner)

Proposed by the main session 2026-11-13, not declared by the owner. The owner confirms or changes it by multiple choice before any run (repo rule: ambiguities go to AskUserQuestion).

> for every size tier of idea 95 (T100k, T250k, T500k) where meshes apply, on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8) with their camera orientations from split_orientations, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the frustum walk with the learned early stop (a node whose keep_prob is at least tau_hi is accepted as fully inside without a box test, and a node whose box is fully inside accepts its subtree) / the same pooled sum for the standard hierarchical frustum walk (every reached node's box tested against the six planes) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the hierarchical walk timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, or if a tier has fewer than 3 meshes, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness (extra kept groups, missed kept groups) are reported only.

Baseline: the standard hierarchical frustum walk over the same tree (Ericson 2005, ch. 7; positive and negative vertex tests), timed on the same views in the same rounds. CPU only, so the renderer is not part of the gate (no GPU is timed).

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses through idea 96's flow, loaded by path as idea 97 does; idea 100's tree (`node_core.build_tree`) over idea 79's groups; idea 100's `train_node_net` and `predict_keep` (ONNX); idea 93's `pooled_core` for the per-tier pooled median and joint CI; idea 92's bootstrap constants (K, BAR).

### 3.1 Data and tree (per mesh, pure)

- Leaves are idea 79's groups (idea 95's prepare folder `07_prepare/<mesh>/groups.*`, file name to confirm). Each group has a centroid (for the topology) and the bounds of its triangles (for the boxes). The walk tests triangle bounds, so the boxes are conservative.
- `build_tree` (idea 100, unchanged) gives the topology; `bound_boxes(left, right, group, group_lo, group_hi)` gives each node's box bottom-up (leaf: its group's bounds; inner: union of the children).
- The tree file (`tree.bin`, layout in 3.4) is read by the tool.

### 3.2 Views (per mesh, seeded)

- Held-out far cap views: idea 96's `cap_far_rows` of the mesh, eye positions from the poses file, look direction = the direction to the rig centre jittered by `split_orientations(forwards, 20 degrees, seed 20261121)`.
- Training views: `split_train_cameras` (a uniform direction, a uniform radius in [1, 3] unit radii, seed 20261122), look directions jittered with seed 20261123. Their labels are `classify_nodes(...) == INSIDE` (a node whose box lies fully inside the view).
- View planes: `view_proj` (OpenGL, fovy 60 degrees, aspect of idea 95's image, near 0.05 and far 10 unit radii) then `frustum_planes` (Gribb and Hartmann). Stored as float32 (V, 6, 4).
- Synthetic content: the meshes lack training views and look directions, so they come from the seeded `split_*` functions above (repo rule 9). Nothing else is synthetic: the meshes, poses and groups are idea 95's and idea 96's.

### 3.3 The walk (C++ tool and the pure reference)

- The baseline `hier`: from the root, every reached node's box is classified (Outside, Intersect, Inside); an Outside node drops its subtree; every other node's children are reached; a reached leaf that is not Outside keeps its group. Box tests counted.
- `exact` (the exact early stop): as `hier`, but an Inside node accepts its subtree (every leaf under it kept, no further test). Exact: the kept set equals `hier`'s.
- `net_seedS` (the learned early stop): as `exact`, plus a node whose keep probability is at least `tau_hi` is accepted with no box test. Can keep groups outside the view (extra kept groups); can never drop a group that `hier` keeps (checked by the tool: missed groups must be 0).
- Probabilities per view: `predict_keep` of the network on the held-out view features (float32 (V, N), row-major), computed offline in the flow and read by the tool.

### 3.4 Network, threshold and binary files

- Network: idea 100's `train_node_net` (MLP, three hidden layers of 256, Adam, full batch, early stop on a held-out tenth of the training views), seeds 1337, 2024, 7; features are 8 floats per view: unit(camera - rig) (3), log(|camera - rig| / unit_radius) (1), bias (1), the unit look direction (3). Labels: INSIDE per node (multi-label, BCE with a positive weight). Not retrained here by any worker.
- Threshold `tau_hi` per seed: `choose_accept_tau(probs, inside, budget 0.001)` on the held-out training rows (the rows the early stop of training did not fit): the lowest tau whose accepted nodes are wrong (not fully inside) for at most 0.1 % of the accepted nodes; inf when none qualifies.
- `tree.bin`: int32 N; then left, right, group (int32, N each); then box_min and box_max (float32, (N, 3) row-major each). Little endian. Size 4 + 36 N bytes.
- `planes.bin`: float32 (V, 6, 4) row-major, 24 values per view: n_x, n_y, n_z, d per plane, planes in the order left, right, bottom, top, near, far.
- `probs_seedS.bin`: float32 (V, N) row-major, keep probability per view and node.

### 3.5 Tool CLI and output CSV (`nosp_x120_frustum_early_stop`, CPU only, no GL)

- `--self-check`: the walk on a three-node tree, by hand (expected counts in the source). Exit 0 on pass.
- `--tree FILE --planes FILE [--probs NAME=PATH]... --arm NAME=KIND ... --out PREFIX [--warmup W] [--repeats R] [--walks K] [--order-seed S]`. KIND: `hier`, `exact`, or `learned:PROBSNAME:TAUHI`.
- Timing: per view, each arm's walk is run `K` times per timed sample (default 256), `R` timed samples after `W` warm-up samples; the order of the arms is a seeded shuffle per (view, sample) (SplitMix64, order seed 20261120). Each sample is the mean walk time in ns.
- Output `PREFIX_walk.csv`: `#` header lines (tool, order_seed, warmup, repeats, walks, nodes, groups, views, power, sink), then the columns `view,arm,box_tests,accepted_nodes,kept_groups,extra_groups,missed_groups,cpu_ns_median,cpu_ns_min`. The counts come from one untimed walk per arm; extra and missed are counted against the `hier` walk of the same view.

### 3.6 The flow (`scripts/run_flow.py`)

- Stages: `source` (pins, idea 96's inputs and check outputs read), `tool` (pin, `--self-check`), `tree` (3.1), `views` (3.2), `train` (3.4, three seeds), `probs` (3.4: ONNX per view, timed; tau_hi), `timing` (3.5 per mesh; header and rows checked; missed groups must be 0 or the run stops), `score` (per tier: idea 93's pooled median, joint CI, A/A control of `hier_b` over `hier`), `summary` (GateSpec decide, `gate_summary.md`).
- `configs/frustum_early_stop.json`: all pins empty, `tool_sha256` empty, `unit_radius` null. An empty pin ends the run INCOMPLETE at the source stage.
- `tests/test_frustum_early_stop.py`: pure tests only (gate verbatim in this plan, gate spec consistency, frustum math on a view, the walk semantics on a three-node tree, the threshold on a hand case, the binary layouts, the stage list, the no-push_back rule of the walk).

### 3.7 Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/120_frustum_early_stop/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x120_frustum_early_stop.cpp`, `cpp/src/x120_walk.hpp`, `cpp/src/x120_io.hpp`, `cpp/src/x120_io.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/frustum_early_stop_core.py`, `scripts/run_flow.py`, `configs/frustum_early_stop.json`, `tests/test_frustum_early_stop.py`, `run_all.bat`, `README.md` |

Written by the main session's implementation pass on 2026-11-13. The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 4. Limits

- The denominator is the standard hierarchical walk. The exact early stop (`exact`) is reported next to it, so the learned share of the gain is visible.
- CPU time of a walk, hot and in cache, repeated on one view. A real frame's walk is colder and interleaved with other work; the number is a floor on the walk's cost, not a frame time.
- A wrong accept is overdraw, not a visible error by itself; the frame cost of the extra groups is not timed here (no draw is timed; idea 92's draw tool would be needed for that).
- The network sees the camera and the look direction only. A moving object, a changed mesh or a new light needs new views, labels and training.
- The threshold is calibrated on held-out training views of the same mesh; a new mesh needs its own tree, views and network.

## 5. TODO(main session), before the first run

- `read_groups` (`run_flow.py`): read idea 79's prepare groups and their triangle bounds from idea 95's `07_prepare/<mesh>/groups.*`. The file name is to be confirmed in idea 79's `nosp_x79_buckets.cpp` prepare mode.
- `view_cameras` (`run_flow.py`): confirm idea 95's `05_costs/<mesh>/poses.csv` layout (this reads `view, eye_x, eye_y, eye_z`).
- `unit_radius` (config): idea 95's unit radius.
- `train_node_net` (idea 100's `train_nodes.py`) asserts 5 features (`N_FEATURES = 5`); this idea feeds 8. Generalise idea 100's width in its module, or pass the width in. Not edited here.
- The tool does not check AC power (idea 97 has `PowerStatusWin`); add it or record the host state.
- The order rule (seeded shuffle per view and sample) is this idea's own; confirm it against idea 80's rule.
- `tree_stage` uses idea 100's `build_tree` for topology; confirm its use with the triangle-bounded boxes (3.1).
- Fill the pins and `tool_sha256` after reading each file and building the tool.

## 6. Execution log

2026-11-13: planned; implementation only (no build, no run, no training, no git). The gate is PROPOSED; the owner has not confirmed it. Files written: section 3.7.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 120 is written, nothing built or run.
> 
> **Files** (all under `C:\Users\Gica\Github_Clones\NOSP-\`):
> - `.ignore\implementation\plan_frustum_early_stop.md`
> - `playground\120_frustum_early_stop\`: `cpp\src\` (main tool, `x120_walk.hpp`, `x120_io.hpp/.cpp`), `cpp\CMakeLists.txt`, `cpp\build_tool.bat`, `scripts\frustum_early_stop_core.py`, `scripts\run_flow.py`, `configs\frustum_early_stop.json`, `tests\test_frustum_early_stop.py`, `run_all.bat`, `README.md`
> 
> **Gate (PROPOSED):** learned early-stop CPU time over the standard hierarchical frustum walk, per size tier, worst of 3 seeds; median ratio < 1 and bootstrap CI upper < 1; A/A half-width ≤ 0.5 %.
> 
> **TODO(main session):**
> - `read_groups` (idea 79 groups and triangle bounds): stubbed, so the flow stops INCOMPLETE.
> - `view_cameras` poses layout and `unit_radius`.
> - Idea 100's `train_node_net` asserts 5 features; this needs 8.
> - AC power check missing.
> - Pins and `tool_sha256` left empty.
> - Owner must confirm the gate.
