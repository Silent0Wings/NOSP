# Plan: adaptive froxel resolution per region from the camera position (idea 108)

**Plan Status:** DONE 2026-11-14: PASS, unearned (20 % faster than fixed froxels; constant and distance rules 3 % faster still). Was: REDESIGNED 2026-11-13 (re-audit: NEEDS REDESIGN, fixed in the same redesign) (owner round 51, item 5: "redesign: a baseline that does real work at the evaluated views, the network-must-decide guard, a constant or distance-rule ablation (reported), a real way for the learned arm to win; rewrite the gate if needed"). The redesigned gate in section 2 is tagged [ambigious] [need revision] for the owner to read before any run. A fable re-audit must find no S0 or S1 before the run. Backlog: `adaptive-froxels` (speculative, not yet added). Folder: `playground/108_adaptive_froxels/`.

**Source:** the owner's line of 2026-11-13: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X". This idea's X is the cost of the froxel grid used for fog and volumetric lighting. It is one of the 15 picks listed in `.ignore/ideas_spatial_x_picks_2026-11-13.md` (pick 3, "adaptive fog grid resolution"), and it uses camera views.

## 1. Why

Engines light fog and volumetric light in a froxel grid: a 3D grid in screen space (x, y) and view depth (z), filled by injecting light per froxel and then integrating along depth. The usual technique uses one resolution for the whole frustum, so a froxel is paid for even where the fog is flat and empty. A network that reads the camera position can say, per region of the scene, which of three resolutions is enough. Regions are the nodes of idea 100's tree over idea 79's groups, at a fixed depth, so the choice is per region and per camera position, not per frame of a fixed grid.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

Written by the main session under the owner's redesign answer (round 51, item 5). Tagged [ambigious] [need revision]: the owner reads this sentence before any run; it is declared in `scripts/adaptive_froxels_core.py` (GATE, word for word) and its status is printed in the summary.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the synthetic lights and fog volumes of seed 20261108 (the same for every mesh) and on idea 96's far cap views (the same for every arm), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over whole directions of the GPU time on the RTX 3080 of the froxel fog pass (light injection and integration, N = 64 passes per timer query, per pass) with the learned per-region tile levels / the same pass on the fixed uniform froxel grid of 160 x 90 x 64 (the usual engine technique) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. A learned map that is degenerate on any mesh and seed (the same map on every view, one level on every tile on every view, or no tile changed from the fixed grid on every view) ends the run INCOMPLETE, recorded BLOCKED, never a verdict. Per tier, a pooled A/A control (the fixed grid timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The constant-level and distance-rule arms, the image error against a 320 x 180 x 64 reference grid, the froxel count per view and the classifier's held-out accuracy are reported only.

The gate sentence is unchanged by the re-audit. The summary marks a PASS as unearned ("PASS unearned: an ablation is at least as fast in <tier>") when a constant or distance-rule arm's pooled median is at or below the learned arm's in any tier; the verdict itself is left as GateSpec computes it.

What changed from the PROPOSED gate, and why:
- The clause on camera paths of seed 20261108 is replaced by the far cap views of idea 96 (the same views for every arm). The old clause named functions the flow never called (audit S0 3).
- The degenerate-map guard is in the gate (owner round 51 item 3). It is read from the tool's per-row columns (`map_hash`, `tiles_level0..2`, `tiles_differ_from_fixed`), on every mesh and seed.
- The baseline stays the fixed 160 x 90 x 64 grid. The constant-level arm (the single level the training labels favour) and the distance rule are timed in the same rounds and reported as ratios to the fixed grid; they are never a denominator (owner round 51 item 3: reported).

## 3. Design (frozen interfaces for the workers)

### 3.1 Shared basis (reused by path, never copied)

- Meshes and poses: idea 96's 9 merged meshes, read from idea 96's finished run `state.json` (stages `inputs`, `check`) and idea 95's (`prepare`, `costs`), as idea 100 does. The poses are idea 95's `poses.csv` of each mesh (columns index, px, py, pz, tx, ty, tz, ux, uy, uz, fovy, comment lines skipped): the camera's eye, target, up and vertical fovy in degrees.
- Training rows: idea 79's `train_rows` (through idea 95's mesh source), split by `split_train_rows` into training and calibration. The held-out far cap views of idea 96 are never in either part (audit S2 8).
- Regions: idea 100's tree over idea 79's groups, `playground/100_occlusion_node_pruning/scripts/node_core.py` (`build_tree`, loaded by path). A region is a tree node at depth 4 (`TREE_DEPTH`); a leaf above depth 4 is its own region, a node below depth 4 belongs to the region of its ancestor at depth 4. Each region's bounding sphere is the centroid box of its root node (idea 100's `box_min`, `box_max`): centre at the box middle, radius half the box diagonal.
- Unit radius and rig centre: idea 95's `prepare` stage (`unit_radius`) and idea 96's `rig_centre`. The scene content and the network's features use the unit radius (audit S2 9).
- Statistics: idea 93's `pooled_core` (`pooled_median_ci`, `pooled_control`), idea 92's bootstrap draws (`split_bootstrap_draws`) and CI constants, through idea 96's flow as idea 100 does.
- Timing recipe: idea 92's recipe, the timing query of idea 97 (`x97_gl_timer`, compiled by path), GL_TIME_ELAPSED around N = 64 whole passes per query, warm-up 5 and 20 timed rounds, idea 80's order rule (a random order per round, no arm twice in a row, also across rounds), order seed 20261308, the RTX 3080 check and the AC power check of idea 92 (`PowerStatusWin` by path).
- Scene content: synthetic and seeded (repo rule 9): `split_lights` (8 point lights) and `split_fog_volumes` (3 boxes, density 0.3 to 1.5), generated around the rig centre within the unit radius, written as `scene.txt` for the tool.

### 3.2 Screen tiles, levels, the mapping from regions, and the arms

- The screen is cut into 10 x 5 tiles, the same at every level. Tile t = row * 10 + column, row 0 at the top.
- Levels (LEVEL_SCALE 0.5, 1.0, 2.0 in x and y, depth slices 64): level 0 is 80 x 45 x 64, level 1 is 160 x 90 x 64, level 2 is 320 x 180 x 64. A tile at level l is (W_l / 10) x (H_l / 5) cells times 64 slices: 4608, 18432 and 73728 froxels.
- Region to tile (plan 3.2, the answer to audit S0 1): a region covers the tiles its projected bounding sphere touches from the pose's camera (`tile_coverage`: a conservative bound; a sphere that reaches the near plane covers every tile). A tile takes the FINEST level of the regions covering it; a tile covered by no region takes level 0 (UNCOVERED_LEVEL) in the learned, constant and distance arms alike (re-audit S0-2: a tile nothing sees costs the least). The fixed baseline stays at level 1 everywhere. So a region's level is applied to every tile it covers, and a tile is never coarser than any region that asks for detail there.
- Arms: `fixed` (every tile at level 1: the baseline named in the gate); `fixed_b` (the same arm timed again, the A/A control); `reference` (every tile at level 2, image error only, timed like the others); `learned_seedS` for S in 1337, 2024, 7 (the network's region levels mapped to tiles); `constant` (the level the training labels favour most, sent through the same tile mapping as the network, so uncovered tiles are level 0; reported); `distance` (a region takes level 2 when its centre is within the training median camera-to-region distance, else level 0, mapped to tiles as the network; reported).
- How the learned arm can win (the owner asks for a real way): a region whose fog is flat or away from the camera is labelled level 0 (a quarter of the level-1 cost per covered tile); the network learns which camera positions see such regions. The fog density range (0.3 to 1.5) is set so that resolution changes the transmittance: with a thin fog every region labels level 0 and the network decides nothing (the guard then ends the run).

### 3.3 Labels and the network (`scripts/adaptive_froxels_core.py`, numpy only)

- Tile errors (from the tool, labels mode): for each training or calibration pose row, the mean absolute difference of the transmittance channel between level l (all tiles at l) and the reference (all tiles at 2), per tile and level: float32 (rows, 50, 3).
- Region labels: a region's error per level is the mean of its covered tiles' errors; the label is the cheapest level within `eps` (config 0.02, raised from 0.002 by the re-audit: at 0.002 every fog-silhouette tile labels level 2 and the learned arm cannot win), else level 2; a region that covers no tile in a view gets level 0 (it draws nothing, so its level does not matter). Label counts per shell are reported for the training rows.
- Input per pose, 5 floats: unit(camera - rig), log(|camera - rig| / unit radius), and 1.0 (`camera_features`, the layout of idea 100).
- Model: a softmax per region over the 3 levels, a linear map from the 5 inputs to R * 3 logits, fitted by `fit_softmax` (cross-entropy, full-batch gradient descent, 2000 steps, learning rate 0.1, L2 1e-4, initial weights from `default_rng(seed)`, scale 0.01). Seeds 1337, 2024, 7.
- Output for a held-out far cap view: `predict_levels` per region, then `tile_levels` with that view's coverage: the tile map (uint8, views x 50), row k for row k of the view rows file.
- Constant map: `mode_level` over the covered (training view, region) pairs, every region set to that level, then `tile_levels` (like for like with the learned arm). Distance map: `median_distance` over the training pairs, then `distance_tiles`. Calibration accuracy is taken over covered (view, region) pairs only (`masked_accuracy`).

### 3.4 Degenerate-map guard (owner round 51 item 3)

- `map_problems` reads one learned arm's rows (the tool writes `map_hash` (FNV-1a of the 50 tile levels), `tiles_level0..2`, `tiles_differ_from_fixed` per (view, arm)). The arm is degenerate, and the run ends `Incomplete("BLOCKED: degenerate learned map ...")`, when on every view: (a) the map hash is one value (the same map on every view), or (b) one level holds every tile, or (c) no tile differs from level 1. Checked on every mesh and every seed. The constant and distance arms are checked the same way and reported.

### 3.5 Tool `nosp_x108_adaptive_froxels` (C++, `cpp/`)

- Modes `--mode timing` and `--mode labels`, and `--self-check` (no GL). Flags: `--scene TXT`, `--poses CSV`, `--view-rows TXT`, `--out PREFIX`, `--arm NAME=fixed|reference|map:PATH` (repeatable, a uint8 (views, 50) file), `--warmup N`, `--repeats N`, `--order-seed S`, `--allow-battery`, `--no-discrete`. The labels mode takes no timing flags.
- The froxel pass (GL 3.3 through raylib's rlgl): one RGBA32F atlas of 560 x 180 texels per slice (the three level grids side by side, `x108_levels.hpp`), 64 slices. Slice k is one batch of the 50 tile quads: each quad covers its tile's cells in the atlas, and its texture coordinates are the cells' NDC in the level grid, so a fragment knows its froxel ray. The fragment ray-marches its froxel: fog density from the boxes, light from the 8 point lights (smooth falloff to the range), transmittance and in-scatter accumulated from slice k-1 (sampled from its own texture, never the one being written).
- Every arm issues the same GL calls per slice (one flush, one FBO bind, the same uniforms); the arms differ only in the tiles' cells, so the timing does not favour an arm by its number of draw calls.
- Timing: N = 64 whole passes per GL_TIME_ELAPSED query (idea 97's `GpuDrawTimer`), read after `GlFinish`, reported per pass; the quad lists and the header are built before the timed loop; no allocation inside a timed loop. The order rule of 3.1. Untimed quality pass per view and arm: the last slice read back; image error per tile against the reference grid.
- Labels: per view, untimed passes at levels 2 (reference), 0 and 1; per tile, the mean absolute difference, written as `PREFIX_tile_error.bin` (float32, (rows, 50, 3)) and `PREFIX_labels_header.txt`.

- Timing CSV: `# key=value` header lines (renderer, vendor, order_seed, warmup, repeats, passes_per_query, power_start, power_end, allow_battery, no_discrete, adjacent_same_arm, views, arms), then the columns `view,arm,froxels,tiles_level0,tiles_level1,tiles_level2,tiles_differ_from_fixed,map_hash,gpu_ns_median,gpu_ns_min,cpu_ns_median,image_error_mean` (the Python core's `TIMING_COLUMNS`, checked by a test).
- Exit codes: 0 PASS, 1 ERROR, 2 usage or a missing input, 3 no AC power without `--allow-battery`.
- Re-audit 2 (S0-1) culling: rlgl enables CULL_FACE, so the tile triangles are drawn with backface culling off (`rlDisableBackfaceCulling` in Init).
- Re-audit 2 (S0-2) readback: glGetTexImage returns row 0 at the bottom; `TileErrors` flips the rows (atlas row = kAtlasHeight - 1 - y).
- Re-audit 2 (S0-3) timing: each view and arm's tiles are a static VAO and vertex buffer built before the timed loop (two triangles per tile); each slice is one `rlDrawVertexArray`. The per-froxel work is 8 depth sub-steps (fog and eight lights per sub-step). The timing stage is INCOMPLETE (BLOCKED) when the fixed arm's GPU time per pass is below 2 x its CPU time per pass.
- Shader binding (re-audit S0-1): the batch draws with `rlSetShader(program, locs)` (position and texcoord locations queried by name; vertexColor and matrices -1). Each uniform set follows `rlEnableShader(program)`, because `rlDrawRenderBatchActive` ends every flush with `glUseProgram(0)`. Blending is off after Init (S1-3); the default shader is restored on release.
- Not yet compiled or run: the GL path (shader link, `rlReadTexturePixels`, the attribute binding of the custom shader) is checked at the first build.

### 3.6 Flow (`scripts/run_flow.py`)

Stages: `source` (pins of idea 96's code and config, idea 100's node_core, idea 93's pooled_core, idea 96's and idea 95's state.json, idea 95's groups.csv per mesh; empty pins are INCOMPLETE), `tool` (pin, `--self-check`), `scene` (split_* content per mesh, scene.txt), `regions` (idea 100's tree per mesh, region spheres), `coverage` (tile coverage of every pose row), `labels` (the tool's tile errors on the training rows, region labels), `train` (3 seeds, `fit_softmax`, far cap view tile maps, constant and distance maps), `timing` (the tool on idea 96's far cap views, the eight arms), `score` (degenerate-map guard, per tier: pooled A/A control, pooled worst-seed median with its joint CI, constant and distance reported), `summary` (the gate, `GateSpec` with one row per tier, `gate_summary.md`).

Config: `configs/adaptive_froxels.json` (tool, timing recipe, seeds, eps 0.02, the scene sizes, empty pins and `tool_sha256`). Tests: `tests/test_adaptive_froxels.py` (pure only; no binary runs).

### 3.7 Cost estimate (not measured)

- Timing: 108 far cap views per mesh, 8 arms, 20 timed and 5 warm-up rounds, 64 passes per query. One pass is about 0.3 to 2 ms on the RTX 3080 laptop (the reference arm is the largest). Per mesh about 20 to 35 minutes; 9 meshes about 3 to 5 hours. This is above the 6-hour ceiling only if the reference arm is much slower than estimated; the first quick run measures it, and the full run is recorded BLOCKED with the measured estimate if it does not fit.
- Labels: about 1100 pose rows per mesh, three untimed passes each: minutes.
- Training: a few seconds per mesh (2000 full-batch steps on 5 inputs).
- Resident GPU memory: 64 atlas slices of 560 x 180 x 16 bytes, about 103 MB, plus the framebuffers. Well under 6 GB.

## 4. Limits

- The scene (lights, fog volumes, camera poses) is synthetic and seeded; a real game's fog and lights would change the numbers.
- The froxel pass does not read the mesh's geometry: the mesh enters through the rig centre, the unit radius, the region tree and the poses. A depth-tested fog would change the cost.
- The network reads only the camera position; it does not see the lights or the fog, so a moved light needs new labels and training.
- The levels are fixed (three x-y scales, constant depth slices, 10 x 5 screen tiles); a finer depth split or other tile counts are not tested.
- The pass is timed hot (one view repeated, no other GL state between), a floor on a real frame's cost, as idea 97 notes.
- Image error and the labels use the transmittance channel only; a tile at level 0 may be visibly softer while the gate passes.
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

2026-11-13: pre-run audit (fable, read-only), verbatim:

> Audit of idea 108 (`playground/108_adaptive_froxels/`, plan `.ignore/implementation/plan_adaptive_froxels.md`). Nothing was edited or run.
> 
> **S0 (verdict would be wrong or unearned)**
> 
> 1. `cpp/src/nosp_x108_adaptive_froxels.cpp:317-332` – the tool is a skeleton: no mesh load, no GL context, no froxel pass, no timer, no CSV, no `_error.bin`; every `--mode` exits 1. The whole measurement does not exist. More fundamentally the plan never says how a world-space tree node (region) maps onto a screen-space froxel grid: regions overlap the same froxel columns, so "level per region" has no defined meaning for a view-space grid. Fix: define the mapping (e.g. per froxel column, the finest level of any region whose projected bounds cover it) in plan 3.4 before any C++ is written.
> 2. No degenerate-arm guard (idea 101 pattern). Labels are "cheapest level within eps" (`adaptive_froxels_core.py:122`); with synthetic fog density ≤ 0.2 most regions will label level 0, so the learned arm becomes a uniform 80x45 grid and beats 160x90 trivially. `run_flow.py:319-376` never checks whether the learned levels differ from a constant map. Fix: add a `constant` arm (the single level the training labels favour most, chosen on training rows only) as a second denominator or an INCOMPLETE when learned == constant on > 95 % of (view, region) cells; add it to the gate text.
> 3. Gate text (`adaptive_froxels_core.py:35`) promises "camera paths of seed 20261108 (split_* functions)", but the flow uses idea 95's poses; `split_camera_paths` is never called. The declared gate describes data that is not used. Fix: drop the clause or use the function.
> 
> **S1 (must fix before any run)**
> 
> 4. `run_flow.py:100-114` – pose columns `cam_x/cam_y/cam_z` do not exist; idea 95's `poses.csv` has `index,px,py,pz,...` with `#` comment lines (`79_.../bucket_core.py:40`). `csv.DictReader` without skipping `#` lines also inflates `n_views` at `run_flow.py:222`, so `split_train_rows` and the `(rows, R, 3)` reshape at `:238` are wrong. Fix: copy idea 100's `read_poses` (`100_.../run_flow.py:121-132`).
> 5. `run_flow.py:117-121` – `load_group_centroids` raises `Incomplete`; the `regions` stage can never pass. Fix: read idea 95's prepare `groups.csv` (`group,removable,cx,cy,cz,triangles`) as idea 100's `read_groups` does, and pin each file.
> 6. `run_flow.py:304` – only `renderer` is checked; AC power (exit 3) is not mapped to `Incomplete` (idea 97 `run_flow.py:154`), `--allow-battery`/`--no-discrete`/`min_free_gb` from the config are never passed. The timing header keys (`order_seed`, `warmup`, `repeats`, `passes_per_query`) are not verified against the config.
> 7. `cpp/CMakeLists.txt:37-39` compiles `x97_gl_timer.cpp` and links raylib, but the .cpp includes neither; no GL context is created. Build may pass, nothing is timed.
> 
> **S2**
> 
> 8. Leakage: `run_flow.py:223` trains on every pose except `cap_far_rows`, so near-shell cap views sharing the held-out direction ids are in training. Use idea 79's `train_rows` as idea 100 does.
> 9. `run_flow.py:182` – lights and fog are scaled by `max(distances)` (the far shell), placing fog boxes far outside the mesh; `camera_features` uses the same radius while the plan says unit radius (idea 100 uses `info["unit_radius"]`).
> 10. Timing recipe (order rule, no arm twice across rounds, 64 passes/query, grids allocated outside the timed loop, warm-up, `glFinish`) exists only as a TODO comment at `.cpp:321`.
> 11. `tests/test_adaptive_froxels.py:196-199` only greps strings; it passes against the stub. Add a test that fails while `TODO(main session)` is in the .cpp or flow.
> 
> **S3**
> 
> 12. Cost estimate is fine: labels ≈ 1116 rows x 4 passes x 9 meshes (minutes); training trivial; timing 108 views x 6 arms x 25 rounds x 64 passes x 9 meshes ≈ 2-3 h; GPU memory < 100 MB.
> 13. `README.md:9` "Integrity check (2026-11-09)" predates the idea; gate text in core, plan and README match.
> 
> **NEEDS REDESIGN** – the froxel pass and the region-to-froxel mapping are undefined, and without a constant-level control the gate is passable by a network that outputs one level everywhere.

2026-11-13: fixes after the pre-run audit (worker), owner round 51 item 5 redesign (fable S0 and S1 items addressed):
- S0 1: the tool's froxel pass is written (GL 3.3 through rlgl, one atlas per slice, 10 x 5 screen tiles); the region-to-tile mapping is defined (plan 3.2: a tile takes the finest level of the regions covering it, uncovered tiles level 1).
- S0 2: the degenerate-map guard (BLOCKED, plan 3.4) and the constant and distance-rule arms (reported) are added; the gate names the guard.
- S0 3: the camera-path clause is gone from the gate; the flow uses idea 96's far cap views; split_camera_paths is removed.
- S1 4: pose columns are read as idea 79's poses.csv (eye, target, up, fovy, comment lines skipped).
- S1 5: idea 95's groups.csv is read (group, cx, cy, cz, triangles) and idea 100's tree and boxes give the regions; the groups.csv files are pinned in the config (empty until the main session pins them).
- S1 6: the AC power check (exit 3 mapped to INCOMPLETE), the renderer check and the header keys (order seed, warm-up, repeats, passes per query, adjacent arms) are checked.
- S1 7: the tool includes the GL timer and creates a hidden window with a context; power status compiled by path.
- S2 8: training rows are idea 79's train_rows, never the far cap views.
- S2 9: lights and fog use the unit radius; the depth range is written with the scene.
- S2 10: the timing recipe is in the tool (order rule, N = 64, quads built before the timed loop, GlFinish outside the window).
- S2 11: tests check the pure rules, the timing CSV columns against the tool's header, and that no TODO(main session) marker is left in the code.
- S3 12: cost estimate in plan 3.7 (about 3 to 5 hours, about 103 MB of atlas memory), not measured.
- Gate REDESIGNED (plan section 2), tagged [ambigious] [need revision]; not built, not run.
2026-11-13: re-audit (fable) NEEDS REDESIGN, fixed (worker): S0-1 the batch shader is now bound with rlSetShader and every uniform set follows rlEnableShader (rlDrawRenderBatchActive left program 0 bound); S0-2 uncovered tiles take level 0 in the learned, constant and distance arms, eps 0.02, label counts per shell reported; S1-3 blending off after Init; S1-4 the constant arm goes through tile_levels like the learned arm; S2-7 calibration accuracy over covered pairs only; S3-8 vertexColor location -1, PROPOSED text removed from run_all.bat and the tests, and the summary marks an unearned PASS. Gate sentence unchanged. Not built, not run.
2026-11-13: re-audit 2 (fable) READY AFTER FIXES, fixed (worker): S0-1 backface culling off after Init; S0-2 readback rows flipped to GL row order in TileErrors; S0-3 static VAO per view and arm built before timing, 8 depth sub-steps per froxel, timing INCOMPLETE when the fixed arm's GPU time per pass is below 2 x its CPU time; S1-4 network guard on predictions over covered pairs (BLOCKED); S2-5 fog density divided by the unit radius; S2-6 covered-tile froxel ratio reported as a proxy, with the constant comparison named as the real test in gate_summary; S3 sampler set explicitly (prevTex on unit 0), OrderRule::Reset removed, README and run_all.bat text. Unearned PASS is marked with the verdict kept. Gate sentence unchanged. Not built, not run.

2026-11-14 (main session): built into build-variants/x108 with the discrete-GPU exports added (the gate requires the RTX 3080 renderer); the config's group_pins were empty dicts: filled with idea 95's groups.csv paths (the 9 full meshes and the quick pair, as idea 121 pins them) and hashed; 20 pins, --self-check ok, 63 tests pass. Quick run (second, never a verdict): every stage ran, the CPU-paced guard held (fixed arm's GPU time at least 2 x its CPU time); quick figures: learned / fixed 0.7994 (CI upper 0.8022), constant 0.7739, distance 0.7737 (both faster than the network on the quick mesh: a PASS may be unearned), A/A 0.9982 (half-width 0.35 %). Timing 309 s for one mesh at 8 rounds; full estimate about 2.4 h (25 rounds, 9 meshes).

2026-11-14: PASS, UNEARNED 2026-11-14 (full run, hardware record VALID): pooled learned / fixed froxels (worst seed) 0.7967 (CI upper 0.7982) at T100k, 0.7984 (0.8001) at T250k, 0.7997 (0.8017) at T500k, i.e. about 20 % faster than the fixed froxel grid; but the constant level (0.7717-0.7736) and the distance rule (0.7720-0.7736) are about 3 % faster than the network in every tier, so the PASS is recorded unearned with the verdict kept (owner round 51 item 8): the gain comes from adapting the froxels, not from the network's choice. Pooled A/A 0.9981-0.9999, half-width 0.17-0.18 %.
