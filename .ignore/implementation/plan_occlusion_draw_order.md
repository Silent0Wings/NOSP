# Plan: a learned draw order for early depth rejection (idea 104)

**Plan Status:** PLANNED 2026-11-13. Implementation only (owner, 2026-11-13: "no running, just coding"). The gate in section 2 was declared by the owner in round 50. Backlog: `occlusion-draw-order`. Folder: `playground/104_occlusion_draw_order/`.

**Source:** the owner's request of 2026-11-13: ideas that use spatial-partition data plus views from the camera to optimise X (occlusion queries, level of detail, ray tracing, draw order, streaming); "same flow, new sub agents, wire the new ideas, no running, just coding".

## 1. Why

With the depth test on, pixels behind what is already drawn are rejected before shading. Drawing the biggest occluders first rejects the most. A network that reads the camera position ranks tree nodes by how much they hide, and the groups are drawn in that order.

## 2. Gate (declared by the owner in the goal of 2026-11-13, round 50, before any run)

Declared word for word by the owner (round 50); first written by the main session.

> for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU time (N = 512 draws per timer query) of drawing all of the mesh's groups in the network's node order / in front-to-back order of the node boxes' nearest points, with a fragment shader of fixed cost (64 dependent arithmetic steps per pixel, so rejected pixels matter), < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (front-to-back drawn from two uploads) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Overdraw is reported.

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses through idea 96's flow, loaded by path as idea 97 does; idea 100's tree over idea 79's groups (`playground/100_occlusion_node_pruning/scripts/node_core.py`: `build_tree`, `node_labels`, `walk`, `camera_features`) and its per-pose ray-visibility labels (its tool's `--mode labels`); idea 93's pooled_core for the per-tier pooled median and joint CI; the RTX 3080 with idea 92's power, renderer and order-rule checks. Holes are reported only.

- Labels (`--mode labels`): per training pose, render the full mesh with a group-id attachment (a second colour attachment of the offscreen target, R32UI) and count per idea 100 tree node the final visible pixels of its groups (its occluder score); write (views, N) float32.
- Network: input idea 100's camera_features, output N scores (MSE on log1p(pixels)), trained like idea 100's trainer.
- Order: the flow computes per view a group order with a pure `order_groups(scores, tree)` (children by descending score, groups in leaf order); the baseline `front_to_back(tree, camera)` sorts by distance to each node box's nearest point, the same tree walk.
- Draw (`--mode draw`): per view and arm one index buffer holding every group in the arm's order (fresh upload per view as idea 92), a fixed-cost fragment shader (a GLSL loop of `shader_steps` dependent steps), GL_TIME_ELAPSED around N = 512 draws; arms `front_to_back`, `front_to_back_b`, `learned_seedS`; group orders per view as (views, G) int32 files from the flow (`--order NAME=PATH`); output idea 92's draw.csv columns plus `overdraw` (GL_SAMPLES_PASSED of a depth-only pass divided by covered pixels).
- Flow (`scripts/run_flow.py`): stages `source` (pins), `tool` (pin, `--self-check`), the idea's data stages, `train` where a network is trained (seeds 1337, 2024, 7, idea 100's trainer style), the timing stage, `score` (per tier, idea 93's pooled_core), `summary` (GateSpec decide). Config `configs/draw_order.json` with empty pins. Pure tests only in `tests/`.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/104_occlusion_draw_order/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x104_draw_order.cpp` (plus any `cpp/src/x104_*.hpp/.cpp` it needs), `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/order_core.py`, `scripts/run_flow.py`, `configs/draw_order.json`, `tests/test_draw_order.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Execution log

2026-11-13: implemented by two haiku workers (C++ and Python); nothing built, run or tested. The main session fixes every TODO(main session) and assumption below before any build (round 50).

Worker report (verbatim):

> Worker B wrote the six files for idea 104 in `C:\Users\Gica\Github_Clones\NOSP-\playground\104_occlusion_draw_order\`. Nothing was built, run, or tested. Files:
> - `scripts/order_core.py`
> - `scripts/run_flow.py`
> - `configs/draw_order.json`
> - `tests/test_draw_order.py`
> - `run_all.bat`
> - `README.md`
> 
> Stage list: `source, tool, tree, labels, train, orders, draw, score, summary`. `orders` is an extra stage between the data stages and `draw`.
> 
> Open items marked `TODO(main session)`:
> - **`train`**: the MSE regression trainer is not written. Idea 100's `train_nodes.py` is BCE, so it is not reused. This stage always ends INCOMPLETE, so no run gets past it.
> - **C++ CLI names** (guessed, not confirmed against the C++ worker): labels file `*_node_pixels.f32`, ONNX output name `score`, `--shader-steps`, and the `--mode labels` flags (no `--rays`).
> - **Draw output**: `*_draw.csv` (idea 96's naming), and `G.check_rows` is assumed to accept the new arm names and the extra `overdraw` column.
> - **Config values not fixed by the plan**: `order_seed` 20261104, the network settings copied from idea 100's trainer, and N = 512 (not passed to the tool; `draws` is recorded only).
> - **Pins**: all empty, and `tool_sha256` is empty.

Worker report (verbatim):

> Worker A is done: the C++ tool for idea 104 is written. Nothing was built, compiled or run.
> 
> **Files** (all under `playground/104_occlusion_draw_order/cpp/`):
> - `src/nosp_x104_draw_order.cpp`
> - `src/x104_draw_order.hpp` and `src/x104_draw_order.cpp` (pure helpers)
> - `src/x104_gl_timer.hpp` and `src/x104_gl_timer.cpp` (query objects for time and samples)
> - `CMakeLists.txt`, `build_tool.bat`
> 
> **CLI flags** (exact names):
> - Draw mode: `--mode draw` (default), `--mesh`, `--poses`, `--view-rows`, `--out`, `--width`, `--height`, `--fovy`, `--warmup`, `--repeats`, `--draws`, `--order-seed`, `--max-group`, `--shader-steps` (default 64), `--order NAME=PATH` (at least two), `--no-discrete`, `--allow-battery`.
> - Labels mode: `--mode labels`, with `--mesh`, `--poses`, `--view-rows`, `--out`, `--width`, `--height`, `--max-group`, `--node-of-group PATH`, `--nodes N`.
> - `--self-check`. Exit codes 0, 1, 2, 3 as idea 92.
> 
> **Output:**
> - `PREFIX_draw.csv`: `view,entry,arm,kept_triangles,median_ns,min_ns,overdraw`
> - `PREFIX_upload.csv`: `entry,arm,kept_triangles,upload_ns`
> - `PREFIX_cpu.csv`: `view,arm,cpu_ns`
> - `PREFIX_cover.csv`: `view,covered_pixels`
> - Labels: `PREFIX_group_pixels.bin` (float32, rows x G), `PREFIX_labels.bin` (float32, rows x N), `PREFIX_rows.txt`.
> 
> **Interface notes for the Python worker:**
> - Each `--order` file is int32 little-endian, shape rows x G, aligned to `--view-rows`.
> - Each per-view arm reports entry -2.
> - `--node-of-group` is G int32 values, each a node index or -1. The flow must write it from idea 100's tree with the same `--max-group`.
> 
> **Deviations from the plan:**
> - Labels use an RGB stamp in the RGBA8 target, not an R32UI attachment. This limits groups to 16,777,215.
> - `--order` arms do not use the bucket or back-face removal flags from idea 92.
> 
> **TODOs:** none left in code. The overdraw colour-mask path and the shader's loop unrolling are unverified until the first build.

2026-11-13: planned; workers started on implementation only (no build, no run, no training).

2026-11-13: CLI alignment by a haiku worker (flow side only; nothing built or run), report verbatim:

> Idea 104 flow edited to match the C++ tool's flags. Nothing built or run.
> 
> **Mismatches fixed (flow -> tool):**
> - Draw call used `G.tool_arguments` (idea 92). Replaced with an explicit list: `--poses`, `--view-rows`, `--out`, `--width`, `--height`, `--fovy`, `--warmup`, `--repeats`, `--draws 512` (was missing, required), `--order-seed`, `--max-group`, `--shader-steps`, `--order NAME=PATH`. `--allow-battery` only if config says so.
> - Labels call lacked `--node-of-group` and `--nodes` (both required). Added, plus `--width`/`--height`.
> - Labels output name `_node_pixels.f32` -> tool writes `_group_pixels.bin` (rows x G). The flow now sums per tree node itself (new `order_core.subtree_pixel_sums`), since the tool sums per leaf only.
> - `--mesh`: new `mesh_flags` guard. Idea 96's `mesh_args` must be exactly `--mesh PATH`, else the run stops.
> 
> **Not resolved:**
> - Idea 96's `mesh_args` shape is unverified (other idea's folder).
> - Draw CSV columns and header keys are checked by idea 87's `gpu_core`, which I could not read.
> - The flow's group count (groups.csv) must equal the tool's (max-group capped). Size checks catch a mismatch.
> - README "PROPOSED" wording not changed: it is outside the allowed folders.
> - I read the C++ source, read-only, to get the parser; I did not edit it.
> 
> **Config:** `order_seed` is 20261104, not null, so left as is.
> 
> **TODOs:** README wording; `train` stage still unwritten; main session to verify header keys and mesh_args on first run.
