# Plan: a learned light list per screen tile from the camera position (idea 106)

**Plan Status:** PLANNED 2026-11-13. Implementation only; the gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Folder: `playground/106_tiled_light_lists/`. Backlog key: `tiled-light-lists` (not yet in `.ignore/todo/todo.md`; the main session adds it).

**Source:** the owner's line of 2026-11-13: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X". This idea cuts X = lights evaluated per screen tile (tiled light culling). It uses camera views. Ideas 101 to 105 are planned separately; ideas 11 to 13 of the picks list (collision, nearby queries, refit) are not in this plan.

## 1. Why

Tiled and clustered shading (Forward+ and similar) test every light against every screen tile to build a per-tile light list. With many lights most tests fail. A network that reads the camera position and the tile's place on screen can say which lights a tile will probably see, so only those lights are tested exactly against the tile's frustum.

## 2. Gate (PROPOSED 2026-11-13; not yet confirmed by the owner)

Proposed by the main session. The owner confirms or changes it by multiple choice before any run; until then the flow's `summary` stage cannot give a verdict.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the tiled light list build (for each of the 256 screen tiles of 64 px on the 1024 x 1024 image, the learned list: the lights with keep_prob at or above tau tested exactly against the tile's frustum) / the same build by the exact per-tile frustum test of every light (the usual tiled light culling pass, on the same tile frusta) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the exact baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes (lights the exact test keeps that the learned list skips) are reported only, as image quality.

Reported, never gated: the lights tested per view, the holes per view, the network inference time per view (CPU, offline, not in the timed part), and the per-mesh figures.

## 3. Design (frozen interfaces for the workers)

### 3.1 Screen tiles and frusta (C++ `x106_tiles`, pure, no GL)

- Image 1024 x 1024, tile 64 px: 16 x 16 = 256 tiles, row-major (`t = ty * 16 + tx`).
- The camera: eye, target, world up (0, 1, 0), vertical field of view in degrees, aspect width / height.
- Per tile, four side planes through the eye with unit inward normals, built from the tile's corner rays. No near or far plane (the baseline and the learned list share this).
- `Inside(frustum, eye, light)`: the light's sphere is not behind any side plane by more than its radius (a conservative test, the usual one).

### 3.2 The scene and the views (Python, fixed seeds)

- Lights: `split_lights(seed, count=128, centre, region_radius)`, a float32 (128, 4) array of x, y, z, radius. The scene is one synthetic light set shared by all meshes (seed 20261106), inside a sphere of the configured radius around the scene centre. The meshes are normalised to a unit radius (idea 96's inputs; TODO(main session) confirm).
- Calibration and training views: `split_views(seed, count, centre, distances)` (seeds 20261110 for calibration, 20261111 for training, 1024 views of training): random directions, distances from the shells, target at the centre, fovy 45 degrees. They are not the held-out views.
- Held-out views: idea 96's `cap_far_rows` of each mesh (idea 89's cap_holdout at shells 2, 4 and 8), converted to the camera CSV below (TODO(main session): the reader of idea 96's nosp poses).

### 3.3 The network (`scripts/run_flow.py`, torch on CPU)

- Input per (view, tile), 7 floats: unit(eye - centre) (3), log(|eye - centre| / region_radius) (1), the tile centre u and v in [0, 1] (2), and 1.0 (bias). `tile_features` in `tiled_light_lists_core.py`.
- Output: 128 logits, one per light (multi-label), BCE with the positive weight from the label balance; an MLP of 2 hidden layers of 128 (config), Adam, learning rate 1e-3, 20 epochs, batch 4096. Seeds 1337, 2024, 7.
- Labels: the exact per-tile test of 3.1 on the training views, written by the tool in `--mode labels` (uint8 (V, 256, 128)).
- Threshold per seed: `choose_tau(probs, visible, budget)` on the calibration views, budget 0.001 (at most 0.1 % of the visible pairs fall below tau). The largest tau that qualifies.
- Inference offline per held-out view and seed: float32 (V, 256, 128) probabilities, one file per mesh and seed.

### 3.4 The timed pass (C++ tool `nosp_x106_tiled_light_lists`, `--mode time`)

- Per held-out view: build the tile frusta (outside the timed part; shared by all arms), then each unit is timed:
  - `full`: the exact baseline (every light against every tile), the list written to a buffer;
  - `full_b`: the same, a second timing of the baseline (the A/A control);
  - `net_seedS`: the learned list, lights with probability at or above tau tested exactly.
- Each sample is `--inner` consecutive builds (default 64), total steady_clock time divided by `--inner`. Warm-up 5 and timed repeats 20, round order by idea 80's rule (one std::mt19937 stream seeded by `--order-seed`, redrawn until no unit is timed twice in a row, including across rounds).
- Untimed, once per view and arm: the tests, the kept lights and the holes (exact pairs the learned list skips).
- Zero allocation in the timed loop: the list buffer is reserved once.

### 3.5 Output files (frozen)

- `PREFIX_labels.bin` (labels mode): uint8, (V, 256, 128) row-major, 1 = the light is in the tile's exact list.
- `PREFIX_lights.csv` (time mode), header lines starting `#` (renderer, order seed, warmup, repeats, picks = the inner count, width, height, tile, lights, tiles, views, seconds), then the columns `view,arm,tests,kept_lights,holes,median_ns,min_ns`. `median_ns` and `min_ns` are per build (the sample total divided by `--inner`).
- Camera CSV input: header `px,py,pz,tx,ty,tz,fovy` (fovy in degrees). Light CSV input: header `x,y,z,radius`. Probability input: float32 (V, 256, 128), rows in camera CSV order.

### 3.6 The flow (`scripts/run_flow.py`)

- Loads idea 96's flow by path as idea 97 does, for the meshes, the held-out cap views, the tiers and the direction ids.
- Stages: `source` (pins, read-only), `tool` (pin, `--self-check`), `labels` (calibration and training views through the tool), `train` (3 seeds), `calibrate` (tau per seed), `probs` (held-out views, per mesh and seed), `time` (the tool per mesh), `score` (per tier: idea 93's pooled_core, the learned arms over `full`, the A/A control of `full_b` over `full`), `summary` (GateSpec decide).
- `configs/tiled_light_lists.json`: scene, tile settings, MLP widths, budget 0.001, seeds, the timing settings and the pins. Every pin is empty, so the run ends INCOMPLETE until the main session fills them.
- Tests in `tests/` are pure: the gate text in this plan, the config, the tile grid, the tile reference test, `choose_tau` on a hand case and the stage list.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/106_tiled_light_lists/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x106_tiled_light_lists.cpp`, `cpp/src/x106_tiles.hpp`, `cpp/src/x106_tiles.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/tiled_light_lists_core.py`, `scripts/run_flow.py`, `configs/tiled_light_lists.json`, `tests/test_tiled_light_lists.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Limits

- The baseline is a CPU stand-in for GPU tiled light culling. The gain on a GPU pass is not measured here.
- The learned list is trained on one synthetic light set; a moved or changed light needs new labels and training.
- The timed part excludes the frusta build and the shading. The pass is a floor on a real frame's light culling, not a ceiling.
- The network sees only the camera and the tile, so it cannot know a light moved; this is the same limit as ideas 100 and 101.

## 6. Execution log

2026-11-13: planned; workers started on implementation only (no build, no run, no training).

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 106 is written under `playground/106_tiled_light_lists/` and the plan is in `.ignore/implementation/plan_tiled_light_lists.md`. Nothing was built, trained, run or tested.
> 
> **Gate (PROPOSED):** per size tier, the median over meshes of the pooled CPU build time of the learned list divided by the exact per-tile frustum test must be below 1, with the joint whole-direction CI upper below 1. The pooled A/A control must pass its half-width and ratio limits or the verdict is INCOMPLETE. Holes are reported only.
> 
> **TODOs (`TODO(main session)`):**
> - Fill the source pins and `tool_sha256` after the build.
> - `run_flow._held_out_cameras`: convert idea 96's held-out poses to the camera CSV. Until this is done the flow stops at `probs`.
> - Confirm the scene scale (unit region around the origin).
> - Check that idea 93's `mesh_sums` and idea 92's `G.net_arm` match the arm names `full`, `full_b`, `net_seedS`.
> - Check the header and renderer checks and that torch is in the flow's environment.
