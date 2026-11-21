# Plan 175: scene combined (camera caches or tables + sun caster tables in one frame)

Status: PLAN ONLY. Pre-check: `.ignore/audit/precheck_175_scene_combined_2026-11-19.md` (verdict ROOM, estimated). Nothing is built. No run was made.
Folder (to create when the owner says go): `playground/175_scene_combined/`.
Parents (frozen winners, read and copy only): 171 (camera per-object caches), 168 (camera stored tables), 169 (sun caster tables). Scene: idea 166 (S10, S40, S160; nine meshes).

## What it is

One new idea that runs, in one frame, the passing scene methods together:
- Shadow pass (depth only, 4096 sun map): per object, the sun's table row (169 `t_sun`), no camera input.
- Camera pass (colour and depth, 1024): per object, the camera's visibility answer, either 171 onion4 (per-object cache with a GPU network on a miss) or 168 t145 (stored table by eye key).

Arms (one timed tool, shuffled rounds, A/A twins):

| arm | camera pass | shadow pass | role |
|---|---|---|---|
| plain | obj_frustum (CPU frustum, whole objects) | shadow_all | the baseline the gate beats |
| draw_all_both | draw_all | shadow_all | the weak baseline (the gate beats it too) |
| A | onion4 (171) | t_sun (169) | the candidate |
| B | t145 (168) | t_sun (169) | the candidate without cache upkeep or network |
| w171 | onion4 | shadow_all | single winner 171 alone (second comparison) |
| w168 | t145 | shadow_all | single winner 168 alone |
| w169 | obj_frustum | t_sun | single winner 169 alone |
| obj_frustum_b | obj_frustum (A/A twin of plain's camera) | | control |
| shadow_all_b | | shadow_all (A/A twin) | control |

Expected (pre-check, sums of stored rows, walk-through mix): A about 31 % (S10), 31 % (S40), 29 % (S160) against plain. B about 26 %, 25 %, 26 %. The sun pass is about 67 % to 78 % of plain.

## Shading (owner decision O1)

Recommended: both plain and combined shade with the same fragment shader that samples the 4096 sun depth map (with a depth bias, and a framebuffer-to-texture barrier after the sun pass). Cost is equal in every arm that shades, and it is inside the timed number. Without it the gate would time flat white only.

## Gate (PROPOSED, not declared; the owner confirms)

Whole combined frame time, every cost inside (camera decide and submit, sun decide and submit, cache upkeep, network dispatch on a miss, clears, barrier):
- below plain AND below draw_all_both, at S10, S40 and S160,
- on the walk-through mix (mix_1..mix_4),
- worst of 3 seeds (1337, 2024, 7), median below 1, and the 95 % upper end below 1 against each baseline,
- same device path (GPU, RTX 3080 via the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance exports; the flow checks the renderer),
- A/A controls steady (obj_frustum_b, shadow_all_b),
- wrongly hidden camera parts and wrongly dropped casters: reported only, never a criterion.

Second comparison (reported only): arm A (and B) against w171, w168, w169 per size, and the sum of the single gains against the whole.

Declared gate: NOT model-scored. The idea is a table and cache idea, so the integrity check needs the flag the way idea 147 declares it.

## Baselines and what is counted

- Each arm's time: `frame = max(GPU, submit) + decide`, per frame, with the GPU timer over the sample (as 171, 168, 169).
- The sun pass counts its own clear (`SubmitSunFrame` clears depth in the timed loop, as in 169), and the camera pass counts its own clear (as 171).
- Counted: sun table lookups and cell keys (host), camera cache checks and network dispatches on a miss (GPU), command-list draws (GPU), state switches between passes.
- Percentiles p50, p95, p99 per frame for each arm. Report p50 / p95 / p99 of decide time per frame.

## Build steps (each step has its own self-check; nothing is timed until all pass)

Source: copy the needed code into `playground/175_scene_combined/cpp/src/`. Pin the sha256 of every copied source file in `configs/` (the copy is read only from the winners).

1. Skeleton. New tool from 171's `cpp/` (GL layer `x149_gl`, math, shaders `misc.glsl`, CMake, `build_tool.bat`). Build only into `build-variants/x175/`, never the shared `build/`. Self-check: the 171 `selfcheck` still passes.
2. Sun path from 169: `MakeDepthTarget`, `MakeDepthProgram`, `BeginDepthPass`, `LoadSunWorld`, `DecideSunFrame` (t_sun and shadow_all only), `SubmitSunFrame`, `BuildSunCommands`, table reader.
   - Self-check S2a: `shadow_order`: each object drawn forward and reversed, 0 differing texels (169's SHADOW_ORDER_CHECK).
   - Self-check S2b: sun map of `shadow_all` equals `t_sun` map for every sun in the fixed set (169's SHADOW_CHECK, 0 differing).
   - Self-check S2c: mixed-scene check (169's MIXED_CHECK): every object's sun draws against its own mesh's table row, 0 differing object-frames, 9 meshes.
   - Self-check S2d (inject): `--inject-other-mesh 1` must FAIL the check. A check that passes with a wrong mesh is no check.
3. Camera path from 171 (onion4 and obj_frustum) and 168 (t145, table reader, `BuildTableRows`). Keep both, one per arm.
   - Self-check S3a: the camera image of each camera arm, with shading off, equals the parent tool's image for the same kept list (pixel compare, 0 differing).
   - Self-check S3b: 171's and 168's mixed-scene checks pass on the combined scene (9 meshes, 10 / 40 / 160 objects).
4. Combined frame loop. Order per frame: sun decide, sun submit (depth), then `BeginFrame` for the camera (it resets viewport, FBO, clears colour and depth), camera decide, camera submit, shading pass with the sun map bound.
   - Self-check S4a: the state after the sun pass is restored (viewport 1024, camera FBO, depth test LESS, cull back CCW). A camera image after a sun pass equals the image without it (pixel compare).
   - Self-check S4b: each draw binds its own mesh's VAO and command buffer. Inject a wrong buffer on purpose: the check fails.
   - Self-check S4c: draw counts per frame equal the list's own count: sun = objects (shadow_all) or non-empty rows (t_sun); camera = kept objects (obj_frustum) or the cache's command count (onion4) or the row's commands (t145). Compare with the list, not a formula.
   - Self-check S4d: the sun map covers every caster that shadows a visible point. Off-screen casters are drawn (the sun pass never uses the camera list). Test: a caster behind the camera that shadows a visible wall must show in the map.
5. Shared buffers (optional, not timed): one vertex buffer per mesh. Use it only if 169's group-ordered index order equals 171's `BuildMesh` order. Self-check S5: the index order equals across the two (same group counts, 1464 to 6889 per mesh).
6. Holes (reported only): drawn-pixel check of each camera arm against the exact reference, hidden-part and hidden-caster counts for the sun. Reported, never gated.

## Tests (pytest on this idea's tests only)

- `tests/test_static.py`: folder layout, README card, `configs/` pins (sha256 of the copied sources), no CPU network in the decide path (grep check), no shared build folder used.
- `tests/test_gate_math.py`: median, worst-of-seeds, 95 % upper end, A/A ratio, the second comparison's arithmetic, on fixed numbers.
- `tests/test_estimate.py`: the estimate stage (scaled from a quick run; a full run estimated over 3 hours says so loudly).
- `tests/test_reported_arms.py`: the arms list and the reported comparisons.
- `tests/test_flow_wiring.py`: the flow passes the right arm names to the tool; the renderer check.
- `tests/test_memory_budget.py`: the estimated GPU memory per size (the formulas of the pre-check: sun map 67.1 MB, onion4 caches 2.8 / 11.5 / 47.9 MB, table commands 11.8 MB and 10.1 MB) stays under a set budget on the 8 GB card.

## Pins

- Winner sources (171, 168, 169 cpp, shaders, scene and mesh tables) are pinned by sha256 (the mesh table and scene files by the layout hash, e.g. `c15597dfd5deff365c915ff9dfbee7d4b70234ba88de0bc9504e0968aa894682` for S160).
- The sun tables (`playground/_output/169_scene_shadow_tables/tables/*.sun.bin`) and the 168 tables (`.tbl`) are read as inputs by pinned sha256. Not regenerated in this idea.
- The network weights of 171 (onion4) are pinned by sha256 per mesh seed.
- Pins are filled with `.ignore/context/tools/pin_config.py`.

## Run shape

Quick run: S10, walk-through mix_1, one seed, all arms, 20 rounds with 5 warm-up. Estimated about 5 minutes. Checks the wiring, the A/A controls and the measured rates; full-run estimate comes from this quick run only.

Full run: S10, S40, S160 x walk-through mix_1..mix_4 x seeds 1337, 2024, 7 for all arms, plus the conditional sets (fast, slow, in_place) reported only. Estimated 15 to 20 minutes (the 171 estimate was 11.6 minutes for 81 runs; this idea has more arms per run). The estimate stage must state it. A full run estimated over 3 hours must say so loudly.

Commands: `playground/175_scene_combined/run_all.bat` (quick and full through `scripts/run_flow.py`, as the newest complete examples 146, 147 and 148).

## Minutes (estimate)

- Build and self-checks (steps 1 to 6): about 3 to 5 hours of work, of which build time is minutes.
- Tests: under 3 minutes per command.
- Quick run: about 5 minutes. Full run: about 15 to 20 minutes.

## Open points only the owner can decide (each with a recommendation)

- O1. Shading on or off. Recommendation: on, in every arm, same shader, depth bias and barrier counted.
- O2. Camera arms. Recommendation: A (onion4) and B (t145) both, plus the three single winners for the second comparison. Keep v3 out (767 MB at S160 with 64 slots).
- O3. Copy winner code into the new folder, with pinned hashes. Recommendation: yes. One process must run both passes; two winner tools per frame would not be one frame. Rule note: winners stay frozen, only read and copied.
- O4. Fixed sun at the gate; moving sun (0.1 and 1.0 deg per frame) reported only. Recommendation: as 169.
- O5. Walk-through mix only for the gate; fast, slow, in_place reported. Recommendation: as 171 and 168.
- O6. Test whether a moving sun needs a different sun table (169 showed the gain holds at 0.1 and 1.0 deg per frame). Recommendation: no change in this idea; report only.

## Catalog, todo and queue text (for the main session to merge)

- Catalog: id 175, family scene, one line: "scene combined: camera visibility (171 caches or 168 tables) and sun caster tables (169) in one frame, gate on the walk-through mix", parent ideas 171, 168, 169 (and 166 for the scene).
- Todo: "175 scene combined: build in playground/175_scene_combined (steps 1 to 6), then quick run, then full run (high priority, run)."
- Queue: "175 build: copy 171, 168, 169 sources with pins; self-checks S2a to S5; quick run after the checks pass."

## Not verified

- The combined frame is not built. Expected numbers are sums of separately measured passes.
- GPU overlap between the passes (or lack of it) is not measured.
- Shading cost (shadow sample, barrier, bias) is not measured in any of the three tools.
- The 169 seeds appear to change round order only (sun tables are one fixed set). Not confirmed in `run_flow.py`.
- GPU memory numbers are formula estimates, not driver readings.
- Run minutes are estimates from the 171 estimate, scaled.

## Build status (2026-11-19, tool of idea 175)

PARTLY BUILT (last passing step 1). Steps 2 to 5 are not built. Nothing timed. No flow run.

- Tool: `playground/175_scene_combined/cpp/` (CMake, `build_tool.bat`, output `build-variants/x175/bin/nosp_x175_scene_combined.exe`, sha256 `29a72df92b77f385a169a9a540d34e47a6318984b983b4277b6aec929faa5801`).
- Code base chosen: 171's tool (the camera caches, the GPU network, the scene and the mixed check). Idea 169's sun pass and idea 168's table arms are ported as whole copies in their own namespaces (`x169`, `x168`, files `src/x169_body.inc` and `src/x168_body.inc`, from the winners' sources, lines 81-2476 and 75-2863). Each copy keeps its own checks, exposed under `sun_*` and `tab_*` modes. The GL layer and shaders are the winners' (169 and 168 share them; the 169 GL layer is a superset of 171's, one added function). The sun-pass shaders live in `shaders/sun169/` and are generated as `nosp::x175sun`. The compile flags are 169's (`/arch:AVX2 /fp:precise`).
- Pins: `playground/175_scene_combined/configs/pins.json` (sha256 of every copied source, the inputs, the tool binary).
- Checks run (all on the RTX 3080 Laptop GPU, GL 4.3; logs in `playground/_output/175_scene_combined/checks/`):
  - `--mode selfcheck` (171 and the shared GL layer): `[x149] self-check ok`, exit 0.
  - `--mode scene_mixed_selfcheck` (171, onion4 with v3 and v2, S10, mix_1, 128 frames, zone 2, slots 64): `MIXED_CHECK differing=0 object_frames=2163 objects=6 arms=v3,v2,onion4 frames=128 min_frames=32`, exit 0. Per arm: v3, v2, onion4 differing=0.
  - `--mode sun_selfcheck` (169): self-check ok, exit 0.
  - S2a `--mode sun_shadow_selfcheck` (169, sun 222.3910,51.3306): `SHADOW_ORDER_CHECK objects=10 meshes=9 res=4096 side=37.2957 covered_texels=378178 differing_texels=0`.
  - S2b `--mode sun_shadow_pixels_selfcheck` (three sun directions of the flow): nine `SHADOW_CHECK` lines (shadow_all, grp_frustum_tuned, t_sun per sun), all `differing_texels_pct=0.0000`, `wrongly_dropped_groups_pct=0.0000`. Note: the plan wrote "t_sun equal to shadow_all"; here t_sun is also 0 against the full map, so the plan's wording holds.
  - S2c `--mode sun_mixed_selfcheck` (169, S10, mix_1, 32 frames): `MIXED_CHECK differing=0 objects=10 meshes=9 inject=0 count_mismatch=0`.
  - S2d inject (`--inject-other-mesh 1`): `MIXED_CHECK differing=10 objects=10 meshes=9 inject=1 count_mismatch=0`. The winner's convention: the inject run exits 0 when the injected draws differ (teeth). The plan wrote "must FAIL"; the printed count is the proof.
  - 168 `--mode tab_selfcheck`: self-check ok, exit 0.
  - 168 `--mode tab_table_selfcheck` (T100k_1 seed 1337 table, 108 views): `table self-check: keys 288, groups 1464, views 108, failures 0`.
  - 168 `--mode tab_rows_selfcheck` (S10): `table rows self-check: meshes 9, rows 2592, differing rows 0, differing GPU uploads 0, objects 10, ... failures 0`.
  - 168 `--mode tab_bins_selfcheck`: `table bins self-check: meshes 9, eyes per mesh 2000, blocks differing 0, GPU uploads differing 0, ..., range lists differing from the scalar re-implementation 0, ... dropped 0, failures 0`.
  - 168 `--mode tab_part_selfcheck --kind t145`: `scene part self-check t145: cases 20000, differing keys 0, differing rows 0`.
  - 168 `--mode tab_mixed_selfcheck` (S10, mix_1, 32 frames; arms t145 and t147, the winner's default): `MIXED_CHECK differing=0 draws=376 not_drawn=0 frames=32 meshes=9 placed_meshes=9 objects=10 arms=t145,t147 inject_other_mesh=0`. Inject (`--inject-other-mesh 1`): `differing=188`, exit 1 (the winner's convention: differences found).
  - 168 `--mode tab_drawn_pixels_selfcheck` (report only): `PIXEL_CHECK arm=t145 hidden_groups_pct=2.5318 hidden_pixels_pct=5.2084 frames=32`. Not a criterion.
- Smoke STATS (triangles per pass for plain, comb_a, comb_b): NOT PRODUCED. The combined arms, the combined frame loop and the stats writer do not exist yet.

Not built, not verified:
- Step 2: the shaded camera pass (one shader pair for all arms, diffuse plus one shadow lookup, the bias, the barrier) and `--mode shading_selfcheck`. Not written.
- Step 3: the timed combined mode `--mode scene` with the eight arms and `frame = max(gpu, submit) + decide` over both passes. Not written. The `--mode scene` that exists in the tool is 171's own scene mode (five arms of 171), not the combined mode. Do not use it as a result of idea 175.
- Step 4: `scene_mixed_selfcheck` per arm, `frame_pixels_selfcheck` (sun texels, screen pixels, holes) and `INDEPENDENCE_CHECK`. Not written. The mixed checks above cover the parts separately (171, 169, 168), not the combined frame.
- Step 5: the untimed stats (`--stats-out`) and the all-eight-arm smoke. Not written.
- The frame order (sun pass, then camera pass with state restore) and the S4 checks are not built.
- Tests (`tests/`), the flow, the README card, `run_all.bat`, the catalog and todo entries: not made (out of scope of the tool).
- The `tab_*` and `sun_*` modes are the winners' checks as copies; their timed modes (169 `scene`, 168 `scene`) are not exposed.

## Build status (2026-11-20, steps 2 and 3 of the tool)

build_175_tool: BUILT THROUGH STEP 3

Nothing timed for a result. The smoke timings in the smoke CSV are not results.

- Tool: `build-variants/x175/bin/nosp_x175_scene_combined.exe`, sha256 `77d90570568f41f7444ef4c9a5a2fb54f9330aa0aae163dda1af0933f7f09be5`. Built with `cmd //c "playground\175_scene_combined\cpp\build_tool.bat"` (exit 0). Pins updated in `configs/pins.json`.
- Logs: `playground/_output/175_scene_combined/checks/` (`s3_*.log` is the step 3 battery, `shading_selfcheck_s10.log`, `smoke_frame*`).

### Step 2: the shaded camera pass

- One program pair, `SHADE_VERT` and `SHADE_FRAG` in `cpp/shaders/misc.glsl` (a block appended; the earlier blocks are unchanged). Used by every arm.
- Diffuse: `0.15 + 0.85 * abs(n . sunDir) * lit`. The normal is the screen derivative of the world position (no normal buffer), so the lambert term is two-sided.
- Shadow lookup: ONE `sampler2DShadow` lookup into the sun depth map. Hardware comparison (`GL_COMPARE_REF_TO_TEXTURE`, `LEQUAL`), nearest taps, no PCF. Constant bias 0.0010 in depth-buffer units (0..1 over the sun's near..far). Untuned. Fragments outside the sun map are lit.
- `--mode shading_selfcheck` (S10, mix_1, 16 frames, sun 222.3910,51.3306, camera 1024):
  `SHADING_CHECK frustum_vs_all_differing_pixels=0 shadow_live_pixels=638212 sunmap_differing_texels=0` (exit 0).
  - (a) per-object frustum culling vs every object drawn: 0 differing pixels in 16 frames.
  - (b) lookup forced off vs on: 638212 pixels differ, so the lookup is live.
  - (c) the sun map of this tool's own draw loop vs idea 169's `DrawCasters` (all casters, 4096): 0 differing texels. Caveat: same math, different vertex buffers (this tool's welded buffers vs 169's grouped buffers). This shows the two buffers give one map; it is not an independent renderer.
  - Sun map coverage, 378178 texels, equals 169's own `SHADOW_ORDER_CHECK` figure for this sun.

### Step 3: the combined frame (`--mode frame`)

- One frame: the sun pass (depth only, 4096 map), then a framebuffer barrier, then `RestoreCameraState`, then the camera pass (shaded). The camera pass of every arm samples the sun map of its own sun pass.
- Arms, camera / sun: `plain` frustum / all; `plain_b` (A/A twin, identical code); `all_all` all / all; `comb_a` onion4 (171, network on a miss) / t_sun; `comb_b` t145 (168 table) / t_sun; `only_171` onion4 / all; `only_168` t145 / all; `only_169` frustum / t_sun. The sun pass never reads the camera list.
- Sun side: 169's `DecideSunFrame` (the row lookup per object in decide) and `SubmitSunFrame` (its own clear). Camera side: 171's `DecideCacheFrame` and `Runner::Decide`, with `RunCull` for onion4; 168's `EyeKey` for t145; frustum via `DecideKept`.
- Timing: per sample, `frames` consecutive path frames from empty caches. Per frame the host decides both passes (timed), then submits both (timed). One GPU timer query (`TIME_ELAPSED`) covers the sample's submits. `frame = max(gpu, submit) + decide`, per frame. The minimum is 32 frames per sample; `--smoke 1` lifts it for a smoke run, which is not a result.
- Rounds: warm-up, then repeats; arms shuffled with `--order-seed`; the plain twin pair runs adjacent, its order alternating by round.
- Per-draw bindings: every draw binds its own mesh's VAO and its own command and parameter buffers, in the pass that draws it.
- Indirect maximum count: t145 and t_sun use the row's own command count (the 168 fix). Onion4 uses the mesh's part count as the maximum; the list's real count is the GPU count in the parameter buffer (written by the cull), so the draw count equals the list's count. The host does not know it without a read-back.
- GL state the sun pass changes, restored before the camera pass by `RestoreCameraState`: framebuffer (sun map back to the camera target), viewport (4096 back to the camera size), depth test (on), depth function (LESS), depth mask (on), cull face (on, BACK), front face (CCW). Program: rebound by the camera pass. Vertex array and the indirect and parameter buffer bindings: rebound per draw. Colour mask: not touched by either pass.
- The sun pass clears depth (inside `SubmitSunFrame`). The camera pass clears colour and depth (inside `BeginCameraPass`).
- CSV columns: `round,phase,arm,frames,gpu_ns_per_frame,submit_ns_per_frame,decide_ns_per_frame,frame_ns,camera_objects_per_frame`. Per-pass GPU nanoseconds are LEFT OUT: a second timer pair was not measured (no benchmark is allowed in this step).
- Stats (`--stats-out`, untimed), per arm and per frame: the sun objects, groups and triangles; the camera objects, parts and triangles; network runs and cache hit rate (onion arms); table rows beyond the last band (table arms, `x168::gRowsBeyondLastBand`, the 8 R scale).
- Arguments: the 171 scene-mode set (`--scene --path --meshes --frames --warmup --repeats --order-seed --arms --out --stats-out --allow-battery`, plus the network settings), and `--sun AZ,EL`, `--res N` (camera square, default 1024), `--sun-res N` (default 4096), `--tables168 FILE` (168 mesh table: index, path, max group, rig, unit, table file), `--tables169 FILE` (169 mesh table, `meshes_sun_tables.txt`: the sun table is its last column), `--smoke 1`. One combined mesh list was NOT made: three tables, one per winner, each checked against the scene file's mesh paths.
- Inputs used: scene and path under `winning_ideas/_output/171_scene_visibility_caches_fixed/full/01_source/`; the 171 mesh table (networks) is `meshes_seed1337.txt` there; 168's tables are `winning_ideas/_output/168_scene_stored_tables/full/01_source/` (`meshes_seed1337.txt` and `tables/*.tbl`, read as the 168 flow exports them, not re-exported here); 169's sun tables are `playground/_output/169_scene_shadow_tables/tables/*.sun.bin`, through `full/01_source/meshes_sun_tables.txt`.
- Command line (the flow chooses the real values; this is the shape): `build-variants\x175\bin\nosp_x175_scene_combined.exe --mode frame --scene <S10.scene.txt> --path <S10.mix_1.path.txt> --meshes <171 meshes_seed1337.txt> --tables168 <168 meshes_seed1337.txt> --tables169 <169 meshes_sun_tables.txt> --sun 222.3910,51.3306 --res 1024 --frames <32 or more> --warmup <W> --repeats <R> --order-seed <S> --out <rows.csv> --stats-out <stats.csv>`

### Smoke (S10, mix_1, 8 frames, 1 repeat, warm-up 0, all eight arms): rows and stats written, exit 0

Per-frame averages over the 8 frames, from `smoke_frame_stats.csv`:

| arm | shadow triangles | camera triangles |
|---|---|---|
| plain | 2258561 | 1357045.5 |
| comb_a | 1471211 | 519799.5 |
| comb_b | 1471211 | 945162 |

Other arms: all_all 2258561 / 2258561; only_171 2258561 / 519799.5; only_168 2258561 / 945162; only_169 1471211 / 1357045.5. Network runs (comb_a, only_171): 0.75 per frame, hit rate 0.8636. Table rows beyond the last band: 0 for comb_b and only_168 in this walk.

### Self-checks rerun after step 3 (same build, all pass)

`selfcheck` ok; `sun_selfcheck` ok; `sun_shadow_selfcheck` 0 differing; `sun_shadow_pixels_selfcheck` 9 of 9 lines 0.0000 %; `sun_mixed_selfcheck` 0 differing, inject 10 differing (exit 0, the 169 convention); 171 `scene_mixed_selfcheck` (v3, v2, onion4) 0 differing; `tab_selfcheck` ok; `tab_rows_selfcheck` 0 differing; `tab_bins_selfcheck` 0 differing; `tab_mixed_selfcheck` 0 differing, inject 188 differing (exit 1, the 168 convention); `tab_drawn_pixels_selfcheck` report only (hidden groups 2.5318 %); `tab_part_selfcheck t145` 0 differing; `tab_table_selfcheck` 0 failures; `shading_selfcheck` as above.

### Not done, not verified

- The per-arm mixed-scene check, the frame-pixel check (sun texels, screen pixels, holes) and the independence check: not started (next worker).
- The state restore is not verified by a pixel test of a frame after a sun pass (step 4's S4a is not built).
- The shading bias is untuned; shadow acne and peter-panning were not looked at.
- The tool writes sample means, not p50 / p95 / p99 of decide per frame.
- Onion4 draw count: the maximum is the part count (an upper bound); the real count is the GPU's, see above.
- Smoke timings come from 8 frames with no warm-up: not a result, not compared with anything.
- Not timed for a result. No gate, flow, estimate, tests, catalog or todo entry was made.
- The 171 `--mode scene` code is unchanged (its `SubmitObject` and `DrawListMvp` were not edited; shaded copies were written instead), but it was not re-run.
- Memory: not measured.

## Build status (2026-11-20, step 4 of the tool)

build_175_tool: BUILT THROUGH STEP 4

Nothing timed. No flow run, no estimate, no gate, no catalog or todo entry. The smoke timings are not results.

- Tool: `build-variants/x175/bin/nosp_x175_scene_combined.exe`, sha256 `7831381190da68436fe7fe172717b956d0599ef7b21d58b35c820f195fe77868` (built with `cmd //c "playground\175_scene_combined\cpp\build_tool.bat"`, exit 0). Pins updated in `configs/pins.json` (own files and the binary).
- Code: `cpp/src/x175_frame.inc` (setup moved into `BuildFrameRig` and `MakeFrameArms`; the timed `RunFrameMode` loop is the step 3 loop unchanged; the four checks are appended). `cpp/src/nosp_x175_scene_combined.cpp`: `Scene::RunCull` takes an optional parts buffer (0 in the timed path), the check modes are dispatched, `--inject-cam` and `--inject-sun` are accepted. `cpp/shaders/misc.glsl`: the timed shading variant has the same code as in step 3; a `SHADE_MASK` variant (lit flag in r, n.l in g) is used by the bias check only.
- Logs and outputs: `playground/_output/175_scene_combined/checks/` (`final_*.out`, `bat_final_*`, `s4e_bias3.out`).

### 4a `--mode frame_mixed_selfcheck` (S10, mix_1, 32 frames, one sun)

Per frame and kept object: the camera list the arm drew equals the list the same method gives on the mesh alone (sorted commands; cache: fresh object state; table: solo table mesh; whole-object arms: the whole draw is logged and the kept flag equals the object's own frustum test). A t_sun draw uses its own mesh's buffers and reads back its own row.

```
FRAME_MIXED arm=plain camera_differing=0 casters_differing=0 object_frames=320
FRAME_MIXED arm=plain_b camera_differing=0 casters_differing=0 object_frames=320
FRAME_MIXED arm=all_all camera_differing=0 casters_differing=0 object_frames=320
FRAME_MIXED arm=comb_a camera_differing=0 casters_differing=0 object_frames=320
FRAME_MIXED arm=comb_b camera_differing=0 casters_differing=0 object_frames=320
FRAME_MIXED arm=only_171 camera_differing=0 casters_differing=0 object_frames=320
FRAME_MIXED arm=only_168 camera_differing=0 casters_differing=0 object_frames=320
FRAME_MIXED arm=only_169 camera_differing=0 casters_differing=0 object_frames=320
```

Teeth (each is a run flag; the binary is the same; a difference is the expected result):
- `--inject-cam 1 --arms comb_a`: `FRAME_MIXED arm=comb_a camera_differing=188 casters_differing=0 object_frames=320`
- `--inject-cam 2 --arms comb_b`: `FRAME_MIXED arm=comb_b camera_differing=188 casters_differing=0 object_frames=320`
- `--inject-sun 1 --arms comb_a,only_169`: comb_a casters_differing=320 and only_169 casters_differing=320 (of 320 object-frames each).

The arms without a table draw every group: counted by construction, not read back.

### 4b `--mode frame_pixels_selfcheck` (same frames)

Sun map against the map with every caster drawn; final image against all_all; camera-pass hidden parts and pixels against the exact per-object id-pass reference. Only the first three arms are criteria.

```
FRAME_CHECK arm=all_all sun_texels_differing_pct=0.0000 image_differing_pct=0.0000 hidden_parts_pct=0.0000 hidden_pixels_pct=0.0000
FRAME_CHECK arm=plain sun_texels_differing_pct=0.0000 image_differing_pct=0.0000 hidden_parts_pct=0.0000 hidden_pixels_pct=0.0000
FRAME_CHECK arm=plain_b sun_texels_differing_pct=0.0000 image_differing_pct=0.0000 hidden_parts_pct=0.0000 hidden_pixels_pct=0.0000
FRAME_CHECK arm=comb_a sun_texels_differing_pct=0.0000 image_differing_pct=0.0040 hidden_parts_pct=1.2054 hidden_pixels_pct=0.0890
FRAME_CHECK arm=comb_b sun_texels_differing_pct=0.0000 image_differing_pct=0.1755 hidden_parts_pct=2.5315 hidden_pixels_pct=5.2068
FRAME_CHECK arm=only_171 sun_texels_differing_pct=0.0000 image_differing_pct=0.0040 hidden_parts_pct=1.2054 hidden_pixels_pct=0.0890
FRAME_CHECK arm=only_168 sun_texels_differing_pct=0.0000 image_differing_pct=0.1755 hidden_parts_pct=2.5315 hidden_pixels_pct=5.2068
FRAME_CHECK arm=only_169 sun_texels_differing_pct=0.0000 image_differing_pct=0.0000 hidden_parts_pct=0.0000 hidden_pixels_pct=0.0000
FRAME_CHECK_UNMAPPED commands=0 frames=32
```

Plain, plain_b and all_all are all 0: the state restore between the passes and the shading are verified by pixels (the open point of `RestoreCameraState` is closed). The table arms' hidden figures agree with idea 168's own drawn-pixel report (2.53 % and 5.21 %). Their image difference is the network's and the table's own hides: reported only.

### 4c `--mode independence_selfcheck` (the path, and the same path with the view turned round)

```
INDEPENDENCE_ARM arm=comb_a differing=0 sun_map_differing_texels=0
INDEPENDENCE_ARM arm=comb_b differing=0 sun_map_differing_texels=0
INDEPENDENCE_ARM arm=only_169 differing=0 sun_map_differing_texels=0
INDEPENDENCE_CHECK differing=0 offscreen_casters_drawn=1356 offscreen_casters_missing=0 sun_map_differing_texels=0 frames=32
```

Offscreen means not kept by the camera's frustum in that frame. The turned path sees little of the scene, so most of these object-frames are offscreen. This is one camera change, not a sweep.

### 4d command buffer maximum (confirmed, no change)

Each object's command region holds exactly one command per part of its own mesh, and the draw count is that same number:
- `cmdBuf` size is `20 * partCount * slots` bytes: `nosp_x175_scene_combined.cpp:690-691` (`lists` = slots for the onion arm).
- The cull writes at most one command per part: `shaders/cull.comp:175` (`if (i >= partCount) return;`, one thread per part), and the slot index `5u * (cmdBase + atomicAdd(kept[counterSlot], 1u))` at `shaders/cull.comp:237-238`. The slot's count is cleared before every dispatch in `Scene::RunCull`.
- The draw uses `maxDraws = sc.partCount` at offset `20 * slot * partCount` (`x175_frame.inc`, `SubmitObjectShaded` and `DrawListShaded`). So the maximum is the object's own region and nothing beyond it can be drawn. The maximum is a bound; the real count is the GPU's count in the parameter buffer.

### 4e shadow bias (picture quality, all arms alike)

Measured on the all_all arm, S10, mix_1, 16 frames, with the mask program. A lit surface is a pixel whose visible side faces the sun. Acne = such pixels that are lit under the large reference (0.02) but shadowed at the bias, as a share of those pixels. Peter-panning = such pixels shadowed under the small reference (0.0001) but lit at the bias, as a share of those shadow pixels.

```
bias    acne_pct  peter_pct   (facing the sun)
0.0001  47.86     0.00        (small reference)
0.0005  29.69     36.24
0.0010  24.38     46.83       (current default)
0.0020  18.98     57.60
0.0040  15.09     65.36
0.0200  0.00      95.45       (large reference)
```

Over n.l > 0.3 only (diagnostic, grazing angles removed): 0.0005: 17.09 / 51.32; 0.0010: 15.52 / 55.21; 0.0040: 10.70 / 67.11.

BIAS_CHOSEN: none. No candidate (0.0005, 0.001, 0.002, 0.004) keeps both under 0.5 %. The default stays 0.0010 (unchanged). The sweep shows the trade-off is set by the bias unit, not by the shading.

Not verified, a hypothesis only: the sun depth pass culls back faces (idea 169's design, shared here). If the sun-facing side of some surfaces is a back face in the mesh's winding, the map holds the far side and the bias would have to cover the thickness. A constant bias in depth units may also be the wrong unit (world units or a slope-scaled bias may fit). Neither was tested.

### Earlier self-checks rerun on the final binary (`checks/bat_final_summary.txt`)

All exit 0 except the first run of `tab_table_selfcheck`, which failed on a missing `--out` prefix in my battery command (an argument error, not a tool failure). Rerun with `--out`: `table self-check: keys 288, groups 1464, views 108, failures 0`.

Results: selfcheck ok; sun_selfcheck ok; sun_shadow_selfcheck 0 differing texels; sun_shadow_pixels 9 of 9 lines 0.0000 %; sun_mixed 0 differing, inject 10 differing; scene_mixed171 (v3, v2, onion4) 0 differing, 64 frames; tab_selfcheck ok; tab_rows 0 differing rows and uploads; tab_bins 0 differing, failures 0; tab_part t145 0 differing keys and rows; tab_mixed 0 differing, inject 188 differing; tab_drawn_pixels (report only) hidden groups 2.5318 %, hidden pixels 5.2084 %; shading_selfcheck 0 differing pixels, 638212 shadow-live pixels, 0 sun-map texels differing.

### Smoke (S10, mix_1, 8 frames, 1 repeat, warm-up 0, eight arms, `--smoke 1`)

Rows and stats written, exit 0 (`checks/final_smoke_rows.csv`, `checks/final_smoke_stats.csv`). The stats match step 3: shadow triangles per frame plain 2258561, comb_a 1471211; camera triangles per frame plain 1357045.5, comb_a 519799.5, comb_b 945162. Timings are not results.

### Not done, not verified

- No timed run and no speed claim. The timed program's code is the step 3 code; the binary hash changed (the mask variant and the check flags were added).
- Plain, plain_b, all_all: the camera list is the logged whole draw plus the kept test per object, not a separate solo draw.
- The sun reference in 4b is the tool's own all-casters pass (the same SubmitSunFrame ShadowAll path), not an independent renderer.
- The bias cause is a hypothesis (see 4e). Acne above 15 % remains at every candidate bias.
- Not tested: moving sun, S40 and S160, the other walk-through paths, p50 / p95 / p99 of decide time (the tool still writes sample means).

## Build status (2026-11-20, build wave: flow, tests, launcher, README)

build_175: BUILT (flow, tests, launcher, README). Quick run and full run NOT RUN. Nothing timed. No gate was declared or changed by this build (the gate in the flow is the one written in the owner's answers, as the task said).

- Flow: `playground/175_scene_combined/scripts/run_flow.py` (stages source, tool, estimate, timing, score, summary), with `flow_math.py`, `scene_layout.py`, `scene_text.py`, `seeded.py`, `cpu_network_rule.py` and `table_export.py` (the 168 export, read only).
- Config: `configs/scene_combined.json` (74 pins, 54 table pins for the 168 export; the tool binary pinned at `build-variants/x175/bin/nosp_x175_scene_combined.exe`). `configs/pins.json` is kept as the tool worker's list.
- Tests: 56 pass (`python -m pytest playground/175_scene_combined -q`).
- Integrity (`check_integrity.bat --static`): OK.
- Untimed stages: source (pins, 27 exported 168 tables, seeded suns equal to 169's) OK; tool stage OK, exit 0, all self-checks and teeth as printed in `playground/_output/175_scene_combined/quick/02_tool/check_lines.json`.
- Not verified: the timed frame runs, the estimate of full-run minutes, the gate result, the summary and reported arms of a real run.

## Execution log

- 2026-11-20 (tools/runq/record_verdict.py): full run PASS 2/2: aa_abs_error_max 0.000356, aa_halfwidth_max 0.000696, comb_a_med_plain 0.6998, comb_a_med_all_all 0.6065, comb_b_med_plain 0.7629, comb_b_med_all_all 0.6516. Hardware record VALID. owner_decisions item 218.
