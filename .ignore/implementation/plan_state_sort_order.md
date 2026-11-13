# Plan: a material and state sort learned together with the draw order (idea 112)

**Plan Status:** PLANNED 2026-11-13. Implementation only; the gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Backlog: `state-sort-order` (speculative, to be added on the owner's yes). Folder: `playground/112_state_sort_order/`.

**Source:** the owner's request of 2026-11-13 for the line "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X", with X = render-state switches plus overdraw. Ideas 101 to 105 are planned separately; this idea is one of the 15 picks of `.ignore/ideas_spatial_x_picks_2026-11-13.md` (pick 7).

## 1. Why

A renderer sorts its draws to cut state switches (shader and texture binds) and overdraw (a pixel shaded twice, once by a far group and once by a near one). The usual engine sort orders by material first, which removes binds but ignores depth, and front-to-back sorting cuts overdraw but breaks the material runs. This idea learns one sort key per group and view that trades the two, from the camera position and the group's own features, so one network gives the order for a view without a per-frame search.

## 2. Gate (PROPOSED; not yet confirmed by the owner)

Proposed by the main session on 2026-11-13. The owner confirms or changes it by multiple choice before any run (no run before that). Once confirmed, it is copied here word for word and the declaration line changes to "declared by the owner".

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the synthetic material and texture ids of section 3.2 with idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the mesh's draw set in the learned order (the network's sort key per view, state switches counted, not timed separately) / that of the state sort (the same draw set sorted by shader, then texture, front to back within each state) < 1, the median over the tier's meshes, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (the state sort timed twice, on two separate uploads of the mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness (pixel differences against the state sort) are reported only.

Reported, never gated: state switches per view (learned and state sort), the ONNX inference time per view (CPU), kept triangles, and the pixel differences against the state sort on the held-out views.

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses through idea 96's flow, loaded by path as idea 97 does (`scripts/run_flow.py`, not edited); the draw set of a view is the kept groups of idea 92's exact back-face and ball-veto arm at the camera position (radius 0), and the groups are idea 79's groups in the leaf order of idea 100's tree (`playground/100_occlusion_node_pruning/scripts/node_core.py`, `build_tree`, read by path); idea 93's `pooled_core` for the per-tier pooled median and joint CI; idea 92's timing recipe (N = 512 draws per query, warm-up 5, 20 timed rounds, idea 80's order rule with order seed 20261112); the RTX 3080 with idea 92's power, renderer and order-rule checks.

### 3.1 The draw set and the orders (per view)

- Draw set `S(v)`: the groups kept by idea 92's exact back-face and ball-veto arm at view v. Both arms draw exactly `S(v)`; only the order differs.
- State sort (the baseline, the usual engine key): `S(v)` sorted by shader id, then texture id, then camera distance front to back; ties by group index. Pure: `state_sort_order` in `scripts/state_sort_order_core.py`.
- Learned order: `S(v)` sorted by the network's key per group (ascending; ties by group index).

### 3.2 Synthetic scene content (deterministic)

The meshes have no materials. `split_materials(groups, shaders=6, textures=32, seed)` draws a shader id and a texture id per group from `numpy.random.default_rng([seed, mesh_index])` with the seed of `configs/state_sort_order.json` (`state_seed` 20261112). Lights, probes, instances and moving objects are not drawn by this idea; the textures are 16 x 16 checkers built by the tool from the texture id, and a state switch is a change of shader or texture id between consecutive draws (the tool binds the shader and the texture at each switch, inside the timed block).

### 3.3 Labels (pure, `scripts/state_sort_order_core.py`)

- The tool's `--mode depth` writes, per training pose (idea 79's train split, the rows idea 100 uses), the closest-hit distance of each group: `PREFIX_depth.bin`, float32 (V, G), `inf` for a group not hit by any ray (`--rays` 128 per side, as idea 100's labels).
- `oracle_order(depth, shader, texture, window)`: visible groups sorted by depth; a window opens at the nearest unassigned group d0 and takes every unassigned group with depth at most d0 + window (window 0.05 of the unit radius, config); inside a window the groups are stably sorted by (shader, texture). Invisible groups follow in index order. The result is a rank per group.
- Target: `rank / (G - 1)` per (view, group), float32; a regression target.

### 3.4 The network (`scripts/state_sort_order_core.py` for the features, `run_flow.py` for the trainer)

- Features per (view, group), 10 floats, `pair_features`: the 5 camera floats of idea 100's `camera_features` (unit direction, log distance to the rig, bias), then log(camera-to-centroid distance / unit radius), the dot of the group normal with the view direction, shader id / (S - 1), texture id / (K - 1), and log1p(triangles) / 10.
- Model: MLP, 3 hidden layers of 128 (config), ReLU, one output (the key), MSE on the target, Adam, early stop on a held-out tenth of the training poses; seeds 1337, 2024, 7 (config `train_seeds`). Trained on CPU with torch, as idea 100's `train_nodes.py` does (the trainer is a function of `run_flow.py`, TODO(main session) to confirm against that file).
- ONNX export: input "pairs" (batch, 10), output "key" (batch, 1). Inference per view in batches of G rows, offline, in the `orders` stage; the result is `PREFIX_keys_seedS.bin`, float32 (V, G), one row per held-out view in the order of the view rows file.

### 3.5 The tool (`nosp_x112_state_sort_order`, C++)

A copy of idea 97's tool (`playground/97_occlusion_pick_cost/cpp/`, its `x97_gl_timer` used by path) with these changes:

- arms `NAME=statesort` (the baseline) and `NAME=learned:PATH` (float32 (V, G) keys, row k for the k-th row of `--view-rows`); the tool builds the order of each arm for each view before the timed block, so no allocation runs inside a timed draw;
- `--state PATH`: int32 (G, 2), shader and texture id per group, as section 3.2 writes them;
- `--mode depth --poses CSV --out PREFIX` writes `PREFIX_depth.bin` (section 3.3) and nothing else;
- the timed block is one timer query per N = 512 draws of the ordered list, with a bind at each state switch;
- output `PREFIX_order.csv` with the columns `view,arm,draws,state_switches,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median,diff_pixels_vs_statesort`; `diff_pixels_vs_statesort` is the count of framebuffer pixels that differ from the state sort's frame of the same view (reported only).

### 3.6 The flow (`scripts/run_flow.py`)

Stages `source` (pins, idea 96's state and input files read, not re-run), `tool` (pin, `--self-check`), `labels` (`--mode depth` per mesh), `train` (3 seeds), `orders` (ONNX inference per view, keys written), `timing` (arms `statesort`, `statesort_b` (A/A), `learned_seedS`), `score` (per tier, idea 93's `pooled_core`), `summary` (the GateSpec decision and `gate_summary.md`). Config `configs/state_sort_order.json` with empty pins. Pure tests only in `tests/`.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/112_state_sort_order/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x112_state_sort_order.cpp`, `cpp/src/x112_order.hpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/state_sort_order_core.py`, `scripts/run_flow.py`, `configs/state_sort_order.json`, `tests/test_state_sort_order.py`, `run_all.bat`, `README.md` |

The main session then wires the TODO(main session) items, builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Limits

- The state ids are synthetic (section 3.2); a real scene's material count and bind cost are not measured here.
- The baseline is the usual engine key, but a renderer that already batches by material may see little gain; the gain must come from the learned trade-off with depth.
- The network sees the camera and one group's features, not the other groups in the view, so it cannot see a run it would have to build.
- Overdraw is measured through GPU time and the pixel count only; no per-pixel overdraw counter is read.
- One laptop (RTX 3080 Laptop), the timing is hot, as in ideas 92 and 97.

## 6. Execution log

2026-11-13: planned; implementation files written by two workers (C++ and Python) on implementation only (no build, no run, no training, no tests, no git). Every TODO(main session) is open until the main session reviews the files.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 112 is written as implementation only. Nothing was built, run, trained or tested.
> 
> Files:
> - `C:\Users\Gica\Github_Clones\NOSP-\.ignore\implementation\plan_state_sort_order.md`
> - `C:\Users\Gica\Github_Clones\NOSP-\playground\112_state_sort_order\` (`scripts/state_sort_order_core.py`, `scripts/run_flow.py`, `configs/state_sort_order.json`, `tests/test_state_sort_order.py`, `cpp/src/nosp_x112_state_sort_order.cpp`, `cpp/src/x112_order.hpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `run_all.bat`, `README.md`)
> 
> Gate (PROPOSED): per size tier, the median over meshes of learned-order GPU time divided by state-sort GPU time is below 1, with the 95 % CI upper below 1, and the A/A half-width at most 0.5 %.
> 
> TODOs (main session):
> - The tool's draw path and depth mode are stubs; wire them from idea 92 and idea 97.
> - Idea 96's outputs lack the per-mesh inputs the flow reads: groups, training and held-out camera positions, unit radius, mesh index.
> - Check the trainer against idea 100's `train_nodes.py`.
> - Check that `F93.mesh_sums` and `G.check_rows` accept the new arm names.
> - Pins and `tool_sha256` are empty, so the flow ends INCOMPLETE until filled.
