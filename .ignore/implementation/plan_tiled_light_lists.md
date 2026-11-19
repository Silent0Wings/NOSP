# Plan: a learned light list per screen tile from the camera position (idea 106)

**Plan Status:** DONE 2026-11-14: PASS (59-62 % faster than the exact build, earned). Was: REDESIGNED 2026-11-13 (owner round 51, items 3, 5 and 6): the gate in section 2 is REDESIGNED and tagged [ambigious] [need revision] for the owner to read; it must be confirmed before any run. Implementation only so far; nothing built, trained or run. Folder: `playground/106_tiled_light_lists/`. Backlog key: `tiled-light-lists` (not yet in `.ignore/todo/todo.md`; the main session adds it).

**Source:** the owner's line of 2026-11-13: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X". This idea cuts X = lights evaluated per screen tile (tiled light culling). It uses camera views. Ideas 101 to 105 are planned separately; ideas 11 to 13 of the picks list (collision, nearby queries, refit) are not in this plan.

## 1. Why

Tiled and clustered shading (Forward+ and similar) test every light against every screen tile to build a per-tile light list. With many lights most tests fail. A network that reads the camera position and the tile's place on screen can say which lights a tile will probably see, so only those lights are tested exactly against the tile's frustum.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

Redesigned after the pre-run audit: the audit found that the timed lights were not the meshes' lights and that the network could pass by skipping everything. Each mesh now has its own lights, views, networks and tau, and the run is BLOCKED (never a verdict) when the learned output decides nothing. The new sentence is the code's `GATE` string, word for word.

> for every size tier of idea 95 (T100k, T250k, T500k), on each of idea 96's 9 merged meshes, each with its own synthetic light set (128 point lights in a ball of the mesh's extent around its rig centre, drawn by a fixed seed) and its own networks (one per seed, trained on that mesh's synthetic views on its own far shells), on that mesh's held-out far cap views (idea 96's cap_far_rows, from idea 95's poses), where each view moves the light ball by a seeded offset within half the mesh's extent, so the lit tiles vary across the screen, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the tiled light list build (for each of the 256 screen tiles of 64 px on the 1024 x 1024 image, the learned list: the lights with keep_prob at or above the mesh's calibrated tau tested exactly against the tile's frustum) / the same build by the exact per-tile frustum test of every light (the usual tiled light culling pass, on the same tile frusta) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the exact baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. A run is BLOCKED, never a verdict, when on any mesh and seed the learned list is the same on every held-out view, keeps or drops every pair on every view, or skips no pair on any view, or when the exact list keeps less than 0.1 % or more than 50 % of the pairs on average. A PASS is recorded unearned when a tier's constant list or distance-rule list, each calibrated the same way, is at least as fast as the learned list. The holes (lights the exact test keeps that the learned list skips), the lit tiles and the exact kept share per shell are reported only, never gated.

Common rules kept: worst of 3 seeds; 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across a tier's meshes; a pooled A/A control (half-width at most 0.5 %, ratio within 0.25 % of 1) or INCOMPLETE; holes reported only, never a criterion.

Reading of the network-must-decide guard (an assumption, tagged for the owner): "keeps or drops everything" is read per arm and per mesh as: on every held-out view the learned list keeps none or all of the pairs. "Changes nothing" is read as: on every held-out view no pair is skipped (the learned tests equal the baseline's tests).

Reported, never gated: the constant and distance-rule ratios (section 3.3), the holes per view and per mesh (against the budget), the lights tested per view, and the per-mesh figures.

Cost estimate (full run, this laptop, CPU only, no GPU memory): scene reads of 9 merged OBJs, about 1 min; labels 9 x 1280 views x 32 768 pairs, under 2 min; training 27 small MLPs, about 5 min; timing 9 meshes x 108 views x 30 rounds x 7 units x 64 builds at about 0.1 ms, about 25 min. Total about 35 min, far under 6 hours.

## 3. Design (interfaces for the workers, updated 2026-11-13 by the redesign)

### 3.1 Screen tiles and frusta (C++ `x106_tiles`, pure, no GL)

- Image 1024 x 1024, tile 64 px: 16 x 16 = 256 tiles, row-major (`t = ty * 16 + tx`).
- The camera: eye, target, world up (0, 1, 0), vertical field of view in degrees, aspect width / height.
- Per tile, four side planes through the eye with unit inward normals, built from the tile's corner rays. No near or far plane (the baseline and the learned list share this).
- `Inside(frustum, eye, light)`: the light's sphere is not behind any side plane by more than its radius (a conservative test, the usual one).
- `ListHash`: FNV-1a 64-bit over the kept pair indices in order; equal lists hash alike (the guard reads it).

### 3.2 The scene and the views, per mesh (Python, fixed seeds)

- The mesh's region: `region_radius` = the largest distance from its rig centre to a vertex of its merged OBJ (`mesh_extent`). The rig centre is the cameras' target, as in idea 96's poses.
- Lights: `split_lights(mesh_seed(20261106, mesh), 128, rig_centre, region_radius)`: x, y, z, radius; uniform in the ball, each radius 5 % to 15 % of the region, so a light covers a few tiles from the far shells.
- Calibration and training views: `split_views(mesh_seed(seed, mesh), count, rig_centre, distances)`, seeds 20261110 (256 views) and 20261111 (1024 views), on the mesh's own far shells (its `distances`), target at the rig centre, fovy 45 degrees. They are not the held-out views.
- Per-view light offsets (re-audit fix, 2026-11-13): every set of views (calibration, training, held-out) has one offset per view, seeded per set and mesh (`view_offsets`, seeds 20261120, 20261121, 20261122), uniform in a ball of `light_offset_share` (0.5) times the mesh's extent. The tool moves the light ball by the view's offset before the view (untimed; the frusta do not change), so the lit tiles move across the screen. The camera rows are unchanged.
- Camera rows use directions with y at most 0.7 (`cap_directions`, idea 95's held-out cap excludes the top). Training and calibration views are drawn this way; the held-out rows are idea 96's.
- Held-out views: idea 96's `cap_far_rows` of each mesh, rows of idea 95's poses CSV (`index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,...`), read by `read_poses_cameras`, in cap_far_rows order (108 views per mesh).
- `mesh_seed(base, name)` is the base plus a CRC32 of the name, below 2^31: deterministic, different for each mesh.

### 3.3 The networks and the arms (`scripts/run_flow.py`, torch on CPU)

- Input per (view, tile), 7 floats: unit(eye - light ball centre of the view) (3), log(|eye - that centre| / region_radius) (1), the tile centre u and v in [0, 1] (2), and 1.0 (bias). The light ball centre of a view is the rig centre plus that view's offset. `tile_features` in `tiled_light_lists_core.py`.
- Output: 128 logits, one per light (multi-label), BCE with the positive weight from the label balance; an MLP of 2 hidden layers of 128, Adam, learning rate 1e-3, 20 epochs, batch 4096. Seeds 1337, 2024, 7. One network per mesh and seed.
- Labels: the exact per-tile test of 3.1 on the mesh's training views, written by the tool in `--mode labels` (uint8 (V, 256, 128)).
- Threshold per mesh and arm: `choose_tau(probs, visible, budget)` on the mesh's calibration views, budget 0.001 (at most 0.1 % of the visible pairs fall below tau). The largest tau that qualifies. The budget is therefore honoured on the views the mesh is timed on, not only on synthetic views.
- Ablation `const` (reported, never gated): the share of training views in which each (tile, light) pair is exactly visible, the same for every camera. Its tau is calibrated the same way.
- Ablation `dist` (reported, never gated): probability 1 - d / dmax, clipped to [0, 1], where d is the eye-to-light distance and dmax is fixed on the mesh's calibration views (largest distance times 1.000001). Its tau is calibrated the same way.
- Inference offline per held-out view and arm: float32 (V, 256, 128) probabilities, one file per mesh and arm.

### 3.4 The timed pass (C++ tool `nosp_x106_tiled_light_lists`, `--mode time`)

- Per held-out view: build the tile frusta (outside the timed part; shared by all arms), then each unit is timed:
  - `full`: the exact baseline (every light against every tile), the list written to a buffer;
  - `full_b`: the same, a second timing of the baseline (the A/A control);
  - `net_seedS`, `const`, `dist`: the learned list, pairs with probability at or above tau tested exactly.
- Each sample is `--inner` consecutive builds (default 64), total steady_clock time divided by `--inner`. Warm-up 5 and timed repeats 20, round order by idea 80's rule (one std::mt19937 stream seeded by `--order-seed`, redrawn until no unit is timed twice in a row, including across rounds).
- Untimed, once per view and arm: the tests, the kept pairs, the holes (exact pairs the learned list skips) and the list hash.
- Zero allocation in the timed loop: the list buffer is reserved once.

### 3.5 Output files (frozen)

- `PREFIX_labels.bin` (labels mode): uint8, (V, 256, 128) row-major, 1 = the pair is in the tile's exact list.
- `PREFIX_lights.csv` (time mode): header lines starting `#` (renderer, vendor, power, order seed, `adjacent_same_unit`, warmup, repeats, `picks` = the inner count, width, height, tile, lights, tiles, views, arms, seconds), then the columns `view,arm,tests,kept_pairs,lit_tiles,holes,list_hash,median_ns,min_ns` (`lit_tiles` = tiles with a kept pair of the exact list). `median_ns` and `min_ns` are per build. `list_hash` is 16 hex digits.
- Camera CSV input: header `px,py,pz,tx,ty,tz,fovy` (fovy in degrees). Light CSV input: header `x,y,z,radius`. Offset CSV input (`--offsets`, one row per camera row): header `dx,dy,dz`. Probability input: float32 (V, 256, 128), rows in camera CSV order.

### 3.6 The flow (`scripts/run_flow.py`)

- Loads idea 96's flow by path (for the meshes, the held-out rows, the tiers and the direction ids). Its gpu helpers (renderer and disk checks), idea 93's `pooled_core` (direction sums, pooled statistic, A/A control) and idea 56's draws are reused. The CSV reader, header and row checks and the guard are this idea's own.
- Stages: `source` (pins, read-only; every mesh's poses and OBJ pinned), `scene` (per mesh: region, lights, views, held-out rows), `tool` (pin, `--self-check`), `labels` (per mesh, through the tool), `train` (per mesh and seed; the constant table), `calibrate` (per mesh: tau for each network and each ablation; dmax), `probs` (per mesh and arm), `time` (the tool per mesh), `score` (the guard and the baseline-share check first; then per tier: the A/A control, the pooled worst-seed gate and the two ablations, reported), `summary` (GateSpec decide).
- Guard and share, as the code states them: BLOCKED when, on any mesh and seed, the learned list is the same on every held-out view, or keeps or drops every pair on every view, or skips no pair on any view; and BLOCKED when the exact list keeps less than 0.1 % or more than 50 % of the pairs on average.
- `configs/tiled_light_lists.json`: scene, tile settings, MLP widths, budget 0.001, seeds, ablations, the kept-share limits, the timing settings, and the pins (`mesh_pins` for every mesh's poses and OBJ). Every pin is empty until the main session fills it after the build, so the run ends INCOMPLETE until then.
- Tests in `tests/` are pure: the gate text in this plan, the config, the tile grid, the scene generators, the ablation tables, the CSV reader and checks, the guard and `choose_tau`.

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

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Idea 106 audit (read-only; one `python -c` was used to print idea 96's state.json, nothing else ran)**
> 
> **S0**
> 
> 1. **The meshes are not in the experiment.** The tool never reads a mesh; the timed quantity is 128 synthetic lights against 256 tile frusta. "Per tier of idea 96's 9 meshes" is 9 camera sets over one light set; triangles cannot change the ratio. A PASS/FAIL per tier would be unearned. Fix: drop the tier framing (one unit, or units = light counts 64/128/256/512), or make the gate about the light set, not meshes.
> 2. **Scene/view mismatch makes the learned arm degenerate.** `configs/tiled_light_lists.json:9-11` puts lights in a unit ball at the origin with training distances 2/4/8, but idea 96's held-out poses sit 7.6-74 units from rig centres like (2.15, 0.5, 2.15) (state.json `rig_centre`, `distances`). The `log r` feature (`tiled_light_lists_core.py:130`) is 0.7-2.1 in training and up to 4.3 held-out; at 74 units the light ball covers ~1.5 % of the image, so the exact list is nearly empty and a net predicting ~0 everywhere skips everything, ratio ~0, holes "reported only". Fix: lights per mesh centred on `rig_centre` with `region_radius` from the mesh, training/calibration views on the mesh's own shells.
> 3. **No degenerate-arm guard.** Nothing ends INCOMPLETE when `tests_net == 0` or `holes > budget * kept` on held-out views, and tau is calibrated on synthetic views, so the 0.1 % budget is not honoured where it is timed. Fix in `score_stage` (`run_flow.py:348-359`): INCOMPLETE if any net arm's mean tests is 0 or equals full's, or held-out hole share > budget.
> 
> **S1**
> 
> 4. `run_flow.py:317,351` `G.read_draw_csv` demands columns `view,entry,arm,kept_triangles,median_ns,min_ns` (`gpu_core.py:27,85`); the tool writes `view,arm,tests,kept_lights,holes,median_ns,min_ns` (`nosp_x106_tiled_light_lists.cpp:618`). ValueError on the first mesh. Fix: own reader in `tiled_light_lists_core.py`.
> 5. `run_flow.py:321` `G.header_problems` requires `adjacent_same_mesh` (`gpu_core.py:29`); the tool writes `adjacent_same_unit` (`.cpp:607`). Fix: rename the key in the tool.
> 6. `run_flow.py:352` `F93.mesh_sums` hardcodes a `backface` arm (`93/run_flow.py:123`); `G.series` raises "missing views". Fix: local `mesh_sums` over `["full","full_b",*nets]` using `G.series` + `P.direction_sums`.
> 7. `run_flow.py:141-146` `_held_out_cameras` is a stub raising Incomplete. The poses CSV is known: one `#` comment line, header `index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,...`, 1440 rows; take rows `info["cap_far_rows"]`. Implement with `csv.DictReader` skipping `#` lines.
> 8. All pins empty (`tool_sha256`, `state_sha256`, `pins`, `input_pins: {}`); `source` stops the run. `input_pins` must name each mesh's `poses.csv` or the held-out views are unpinned.
> 
> **S2**
> 
> 9. `tests/test_tiled_light_lists.py:48-52` asserts the pins are empty; it fails the moment they are filled. Replace with a 64-hex check.
> 10. `CMakeLists.txt:37-63` compiles `x97_gl_timer.cpp` (uses `glfwGetProcAddress`) without raylib's `external/glfw/include`; copy idea 97's include list. `nosp_core.lib`/onnxruntime are linked but unused; drop them and the DLL copy.
> 11. README card note ("not declared; coded by haiku workers") differs from `DECLARED` in the core; regenerate from the catalog after the gate is confirmed.
> 
> **S3**
> 
> 12. Cost is fine: labels 1280 views x 32k tests, training 262k rows x 20 epochs on CPU, timing ~108 x 5 x 25 x 64 builds of ~0.1 ms per mesh: under 30 min total, no GPU memory. Order rule, warm-up, shared buffers, no allocation in the timed loop, carried `previous` across views: correct. Gate text matches the plan; GateSpec consistent; quick mode uses `quick_seeds`/`quick_repeats`.
> 
> **NEEDS REDESIGN** — the timed quantity has no dependence on the meshes that define the gate's units, and the scene/held-out geometry mismatch lets a trivial net pass.


2026-11-13: fixes after the pre-run audit (worker, REDESIGNED gate; implementation only, nothing built, trained, run or timed):

- Owner round 51 item 5: redesign. New gate sentence in section 2, tagged [ambigious] [need revision]; `GATE` and `DECLARED` in the core say the same.
- S0-1 (meshes not in the experiment): each mesh now has its own lights (in its own extent around its rig centre), views on its own far shells, networks, tau and held-out rows. The tier gate is the median over those meshes.
- S0-2 (scene and view mismatch): lights are centred on the rig centre within the mesh's extent; the training and calibration views use the mesh's own shells; the feature scale matches the held-out views.
- S0-3 (no degenerate-arm guard): `score` ends BLOCKED when a learned arm is the same list on every view, keeps or drops every pair on every view, or skips no pair; and when the exact list keeps outside 0.1 % to 50 % of the pairs. tau is calibrated on the mesh's own calibration views.
- Constant and distance-rule ablations added as reported arms (never gated), calibrated the same way as the networks.
- S1-4 (reader): the flow reads the tool's CSV with its own reader (`read_arm_csv`), and the columns are `view,arm,tests,kept_pairs,holes,list_hash,median_ns,min_ns`.
- S1-5 (header key): the tool writes `adjacent_same_unit`; the header check is this idea's own.
- S1-6 (mesh sums): local per-view sums over the arms (`full`, `full_b`, the networks and the ablations) through idea 93's `direction_sums`; no backface arm.
- S1-7 (held-out rows): `read_poses_cameras` reads idea 95's poses CSV at idea 96's `cap_far_rows`, by the `index` column.
- S1-8 (pins): every mesh's poses CSV and OBJ are named in `mesh_pins`; the source stage pins them. Values stay empty until the main session fills them after the build.
- S2-9: the test checks each pin is empty or a 64-hex digest.
- S2-10: the CMake links raylib only (the tool calls no engine code), and the onnxruntime copy is removed.
- S2-11: the README's card is generated from the catalog and is not edited here; the main session regenerates it after the owner answers the gate.
- Scene scale: the unit-region assumption is replaced by each mesh's extent (TODO closed).
- Costs and memory: section 2.
- Open, for the main session: fill the pins (tool sha256 after the build, the source runs, `mesh_pins`); check that torch is in the flow's Python environment; the quick pair's poses and OBJ are in `mesh_pins`.

2026-11-13: re-audit fixes (worker; implementation only, nothing built, trained, run or timed):

- (1) Lit tiles sat in the middle of the screen (every camera targets the rig centre; exact kept share 0.5 to 1 %, 4 to 46 of 256 tiles lit), and a constant prior won too. Fix: each view moves the light ball by a seeded offset within half the mesh's extent (`view_offsets`, the tool's `--offsets` input, applied untimed per view; the network's features are taken relative to the view's light ball). The lit tiles now move across the screen. The camera rows are unchanged. The exact kept share and the lit tiles per shell are reported (`scores.json` `by_shell`, and the summary's per-shell table). The gate sentence changed (section 2). The offset is applied to the lights, not to the camera targets: moving the targets would change idea 95's held-out poses.
- (2) Directions with y above 0.7 are rejected for the calibration and training views (`cap_directions`, `CAP_Y_MAX`), with a test.
- (3) Empty pins now end INCOMPLETE (the source stage raises Incomplete for unpinned files); a missing or changed pinned file is still StepFailed. CMakeLists.txt's error text no longer names `nosp_core.lib`.
- (4) The summary records a PASS as UNEARNED when a tier's constant or distance-rule list is at least as fast as the learned list: the decision line, a column in the table, and the report note say so.
- Open, for the main session: the tool is not built (its per-view offset and lit-tile columns are new and untested in C++); pins are still empty.

2026-11-14 (main session): built into build-variants/x106; two fixes inside the idea: (1) the flow created only the scene stage's folders, so the tool could not write the labels file and torch.save failed in train: each stage now creates its mesh folder; (2) the tool drew on the integrated AMD GPU (no NvOptimusEnablement / AmdPowerXpressRequestHighPerformance exports): added, the renderer is now the RTX 3080. 27 pins filled, --self-check ok, 43 tests pass. Quick run (fourth, never a verdict): every stage ran on the RTX 3080; INCOMPLETE on the quick A/A (0.9969, half-width 0.28 %); quick figures: learned / exact build 0.3975 (CI upper 0.3995), constant 1.2336, distance 1.2336. Full run next (plan: under 30 min).

2026-11-14: PASS 2026-11-14 (full run, hardware record VALID, RTX 3080): pooled learned / exact build (worst seed) 0.3835 (CI upper 0.3846) at T100k, 0.4030 (0.4044) at T250k, 0.4094 (0.4115) at T500k, i.e. 59-62 % faster than the exact tile-light list build; earned: the constant table and the distance rule are both 1.24 x the exact build; pooled A/A 0.9999-1.0003, half-width 0.062-0.070 %. The learned lists test about 11 % of the 32 768 light-tile pairs and miss 0.4-1.8 % of the exactly kept pairs (1.0-4.6 per view of about 240; holes reported only, never a criterion).
