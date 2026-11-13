# Plan: adaptive froxel resolution per region from the camera position (idea 108)

**Plan Status:** PLANNED 2026-11-13. Implementation only; the gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Backlog: `adaptive-froxels` (speculative, not yet added). Folder: `playground/108_adaptive_froxels/`.

**Source:** the owner's line of 2026-11-13: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X". This idea's X is the cost of the froxel grid used for fog and volumetric lighting. It is one of the 15 picks listed in `.ignore/ideas_spatial_x_picks_2026-11-13.md` (pick 3, "adaptive fog grid resolution"), and it uses camera views.

## 1. Why

Engines light fog and volumetric light in a froxel grid: a 3D grid in screen space (x, y) and view depth (z), filled by injecting light per froxel and then integrating along depth. The usual technique uses one resolution for the whole frustum, so a froxel is paid for even where the fog is flat and empty. A network that reads the camera position can say, per region of the scene, which of three resolutions is enough. Regions are the nodes of idea 100's tree over idea 79's groups, at a fixed depth, so the choice is per region and per camera position, not per frame of a fixed grid.

## 2. Gate (PROPOSED 2026-11-13; the owner confirms or changes it by multiple choice before any run)

Written by the main session from the owner's request of 2026-11-13, in the style of the gates of ideas 96, 97 and 100. Not yet declared by the owner; the flow prints this status in its summary.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the synthetic lights, fog volumes and camera paths of seed 20261108 (idea 108's split_* functions, the same for every mesh), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over whole directions of the GPU time on the RTX 3080 of the froxel fog pass (light injection and integration, N = 64 passes per timer query) with the learned per-region froxel resolution / the same pass on the fixed uniform froxel grid of 160 x 90 x 64 (the usual engine technique) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the fixed grid timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image error against a 320 x 180 x 64 reference grid is reported only.

Reported, never gated: the mean absolute transmittance error against the reference grid per view, the froxel count per view (a cost proxy), the classifier's accuracy on the held-out rows, and the ONNX-free inference time per view (CPU, numpy).

## 3. Design (frozen interfaces for the workers)

### 3.1 Shared basis (reused by path, never copied)

- Meshes and poses: idea 96's 9 merged meshes, read from idea 96's finished run `state.json` (stages `inputs` and `check`), as idea 97 does. Poses are idea 95's cost poses (`poses.csv` of each mesh).
- Regions: idea 100's tree over idea 79's groups, `playground/100_occlusion_node_pruning/scripts/node_core.py` (`build_tree`), loaded by path. A region is a tree node at depth 4 (`TREE_DEPTH`); a leaf above depth 4 is its own region, a node below depth 4 belongs to the region of its ancestor at depth 4. `region_ids` (pure, in `adaptive_froxels_core.py`) gives each group its region.
- Statistics: idea 93's `pooled_core` (`direction_sums`, `pooled_median_ci`, `pooled_control`), idea 56's bootstrap draws and idea 73's CI constants, reached through idea 92's loaded flow as idea 97 does.
- Timing recipe: idea 92's tool and timer (idea 97's `x97_gl_timer` compiled by path), GL_TIME_ELAPSED around the N = 64 passes, warm-up 5 and 20 timed rounds, idea 80's order rule with order seed 20261308, the RTX 3080 and AC power checks of idea 92.
- Scene content: synthetic and deterministic, from idea 108's functions `split_lights`, `split_fog_volumes`, `split_camera_paths` and `split_train_rows`, all seeded (repo rule 9). They are generated once per mesh from the mesh's rig centre and distances, and written as JSON for the tool.

### 3.2 Arms and baseline

- `fixed`: the uniform grid 160 x 90 x 64 for the whole frustum. The baseline, named in the gate.
- `fixed_b`: the same arm timed again (the A/A control).
- `learned_seedS` for S in 1337, 2024, 7: each region takes its level (0, 1 or 2) from the network's output; level scale 0.5, 1.0 or 2.0 in x and y (`LEVEL_SCALE`), depth slices fixed at 64.
- `reference`: every region at level 2 (320 x 180 x 64). Used for image error only; never a denominator.

### 3.3 Labels and the network (`scripts/adaptive_froxels_core.py`, numpy only)

- Labels, per training pose and region: the cheapest level whose mean absolute transmittance error against `reference` is at most `eps` (config 0.002); if no level qualifies, level 2. The tool writes `PREFIX_error.bin`: float32 (views, R, 3), row-major, the error of each level per region.
- Training rows: every pose of the mesh's cost run that is not a held-out far cap view (`split_train_rows`, seed 20261108, held-out rows from idea 96's `cap_far_rows`).
- Input per pose, 5 floats: unit(camera - rig), log(|camera - rig| / unit radius), and 1.0 (`camera_features`, the same layout as idea 100's).
- Model: a softmax per region over the 3 levels, a linear map from the 5 inputs to R * 3 logits, fitted by `fit_softmax` (cross-entropy, full-batch gradient descent, 2000 steps, learning rate 0.1, L2 1e-4, initial weights from `default_rng(seed)`, scale 0.01). Seeds 1337, 2024, 7.
- Output of the network for a held-out pose: `predict_levels` (argmax per region), written as uint8 (views, R), row k for row k of the held-out view rows file.

### 3.4 Tool `nosp_x108_adaptive_froxels` (C++, `cpp/`)

- Modes `--mode timing` and `--mode labels`. Common flags: `--mesh OBJ`, `--scene JSON`, `--regions FILE` (int32 per group region id, R regions), `--poses CSV`, `--view-rows FILE`, `--out PREFIX`, `--width W`, `--height H`, `--fovy F`, `--warmup W`, `--repeats R`, `--order-seed S`, `--eps E`, `--arm NAME=fixed|reference|learned:PATH` (repeatable; `PATH` a uint8 (views, R) file), `--self-check`, `--allow-battery`, `--no-discrete`.
- Timing mode writes `PREFIX_timing.csv`, columns in this order: `view,arm,froxels,gpu_ns_median,gpu_ns_min,cpu_ns_median,image_error_mean`. Each (view, arm) is one row; `#` lines carry the header (renderer, order seed, warm-up, repeats, picks per query = 64).
- Labels mode writes `PREFIX_error.bin` (float32 (views, R, 3)) and `PREFIX_labels_header.txt`.
- Exit codes 0 PASS, 1 ERROR, 2 usage or missing input, 3 no AC power (as idea 92).
- Froxel passes are not written yet in this skeleton (see the TODOs in the .cpp).

### 3.5 Flow (`scripts/run_flow.py`)

Stages: `source` (pins of idea 96's state and config, empty until pinned), `tool` (pin, `--self-check`), `scene` (split_* content per mesh, JSON), `regions` (idea 100's tree per mesh, region ids), `labels` (tool `--mode labels` on the training rows), `train` (3 seeds, `fit_softmax`, held-out levels written), `timing` (tool `--mode timing` on idea 96's far cap views, arms as 3.2), `score` (per tier: pooled A/A control and pooled worst-seed median with its joint CI, via idea 93's `pooled_core`), `summary` (the gate, `GateSpec` with one row per tier, `gate_summary.md`).

Config: `configs/adaptive_froxels.json` (grid, levels, eps, seeds, steps, timing recipe, empty pins, `tool_sha256` empty).

Tests: `tests/test_adaptive_froxels.py` (pure only: `froxel_dims`, `region_ids` on a hand tree, `cheapest_levels`, `fit_softmax` on a separable set, `predict_levels`, `split_*` determinism and shapes, the gate text in this plan and `GATE_SPEC` consistency, filled pins match their files). No binary runs.

## 4. Limits

- The scene (lights, fog volumes, camera paths) is synthetic and deterministic; a real game's fog and lights would change the numbers.
- The network reads only the camera position; it does not see the lights or the fog, so a moved light needs new labels and training.
- The levels are fixed (three x-y scales, constant depth slices); a finer depth split is not tested.
- The pass is timed hot (one view repeated, no other GL state between), a floor on a real frame's cost, as idea 97 notes.
- Image error is reported only; a region at level 0 may be visibly softer while the gate passes.
- The denominator is the uniform grid, which an engine could also cut by a lower fixed resolution; that cheaper baseline is not in the gate and must be named if the owner wants it.

## 5. Execution log

2026-11-13: planned and implemented by one haiku worker (Python flow, core, tests, configs, C++ skeleton). Nothing built, run, trained or tested. The gate is PROPOSED and waits for the owner's multiple-choice confirmation. The TODO(main session) markers in the code list every assumption to confirm before a build.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 108 is written as files only. Nothing was built, run, or committed.
> 
> **Files**
> - `C:/Users/Gica/Github_Clones/NOSP-/.ignore/implementation/plan_adaptive_froxels.md`
> - `C:/Users/Gica/Github_Clones/NOSP-/playground/108_adaptive_froxels/` (scripts, configs, tests, cpp, run_all.bat, README.md)
> 
> **Gate (PROPOSED):** per size tier, learned per-region froxel GPU time over the fixed 160x90x64 grid, pooled median below 1 with the 95 % whole-direction CI upper below 1; A/A within 0.5 % and 0.25 %; image error reported only.
> 
> **TODO(main session)**
> - Tool: the froxel passes (plan 3.4); until written it exits 1.
> - Flow: `load_group_centroids` (idea 79 groups file) and the pose columns `cam_x/y/z`.
> - Pins: `configs/adaptive_froxels.json` and `tool_sha256` after the build.
> - Owner must confirm the gate before any run.
