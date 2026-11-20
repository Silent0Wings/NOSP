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
