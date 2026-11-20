# Plan: shadow-caster tables in a scene (idea 169)

Date: 2026-11-19. Status: PROPOSED. Nothing here is built, run or declared. The main session builds from this plan.
Pre-check: `.ignore/audit/precheck_169_scene_shadow_tables_2026-11-19.md` (verdict: ROOM; the table reuse needs a relabel for one sun).
Plain English. Percentages are % of the shadow pass.

## 0. Scope and rules

- Group 3 of the owner's real scene test (`.ignore/implementation/plan_real_scene_test.md`, section 4.3). Owner answers of
  2026-11-19 apply: all nine meshes of idea 95 (scenes of 10, 40 and 160 objects, about 2.5, 10 and 40 million triangles);
  build-time winners reported apart; shadow tables use a light FIXED in the world; a moving light is reported beside it.
- Frozen, read and copy only: `winning_ideas/146_shadow_caster_table_frustum/`, `winning_ideas/162_shadow_caster_table_tuned_baseline/`,
  `winning_ideas/168_scene_stored_tables/`, `winning_ideas/171_scene_visibility_caches_fixed/` (for lessons), the outputs
  `playground/_output/146_.../full/` and `playground/_output/162_.../full/`, and `playground/166_real_scene_harness/`.
- New folder only: `playground/169_scene_shadow_tables/` and `build-variants/x169/`. No network, no training, no timed run in
  the build steps. Labels for a new sun (step c) are GPU label passes of 146's tool, not training.
- Holes (wrongly hidden shadow parts) are reported only, never a criterion.
- Every cost is inside the timed number: the shadow-pass draw, the per-object decision, the lookup, the hand-off, the state
  setup for each object.

## 1. What it is

One directional sun, fixed in the world, casts shadows into one shadow map (depth only, 1024 map, as 146). Each object of
the scene (camera-independent) decides which of its groups to draw into that map:

- `shadow_all`: every object whole, one draw each. Baseline.
- `obj_light_frustum`: per-object test of the group boxes against the sun's frustum on the CPU; kept objects drawn whole.
  Strongest baseline (tuned test, see arm list). Its A/A twin is `obj_light_frustum_b`.
- `t146`: per kept object, the table of 146 (light position in the object's frame picks the cell; the cell's groups are
  tested against the sun frustum; a miss runs the frustum loop over every group, as 146 does). Ranges, one draw.
- `t162`: as `t146`, with 162's tuned test (structure-of-arrays, AVX2) for the list and for the miss.

Key of a table row: the sun position relative to the object's rig centre, in the mesh frame. With the sun placed at
rig + d x sun (d = 1.25 R, as 146's first shell), the key depends on the object's yaw only. Copies share their mesh's
table and labels.

## 2. Gate (PROPOSED; the owner confirms it; not declared)

Each table arm is its own verdict unit (`t146`, `t162`).

Per arm, at S10, S40 and S160:
1. The shadow pass's whole time (every cost inside) is below `obj_light_frustum` AND below `shadow_all`.
2. Median over the rounds (worst of 3 seeds) below 1, and the 95 % bootstrap upper end below 1 against each baseline.
   Bootstrap over the rounds, 10,000 resamples, seed 20261109, as 146 and 162.
3. Worst of the 3 seeds (scene seeds 1337, 2024, 7; table seeds in step a).
4. A/A twin `obj_light_frustum_b` within 0.25 % of 1, half-width at most 0.5 %. Else INCOMPLETE.
5. Renderer must be the RTX 3080, with the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance exports (as 168's flow).
   Else INCOMPLETE.
6. Not model-scored: the gated arms are a table and a geometric test. The config says so (147's rule).
7. Holes: reported only (section 4).
8. The camera paths do not change the shadow pass (the sun is fixed). The gate uses rounds and seeds, not paths.
   The moving-sun path is reported beside the gate, with its own conditional table. That table decides nothing.

Reported, never gated: decision time per object (p50, p95, p99), lookup and test counts, cell hit rate, drawn groups per
object, drawn share, holes, the depth-pixel hole share, the scalar 146 test beside the tuned one, the oracle (per-object
exact list, one pose), and the moving-sun path.

## 3. Arms (in the timed scene mode)

| arm | what it does | role |
|---|---|---|
| `shadow_all` | every object whole, one call each | baseline |
| `obj_light_frustum` | per-object sun-frustum test (tuned kernel), kept objects drawn whole | strongest baseline (gate) |
| `obj_light_frustum_b` | A/A twin of the line above, adjacent, alternating per round | control, not a method |
| `t146` | per kept object: object-frame sun position, cell, listed groups tested (146 scalar test), ranges, one draw; miss runs 146's frustum loop | gated |
| `t162` | as `t146`, with the tuned test for the list and the miss | gated |
| `obj_light_frustum_146` | per-object test with 146's scalar test | reported, not gated |
| `oracle` | exact per-object list for the fixed sun, precomputed | reported, not a method |

Back-face culling in the depth pass is ON for every arm (146 and 162 do it; check with glIsEnabled at each arm start).

## 4. Build steps (a to e), each with a self-check

Work only in `playground/169_scene_shadow_tables/` and `build-variants/x169/`. Copy from frozen sources; never edit them.

a. **Inputs and pins.** Write `configs/scene_shadow_tables.json`.
   - Pin the 27 table files of 146 (`full/07_table/<mesh>/table_seed{31337,4242,9001}.bin`), by sha256 with
     `.ignore/context/tools/pin_config.py`. Seed mapping in the config: scene seed 1337 uses 31337, 2024 uses 4242, 7 uses 9001.
   - Pin 162's tuned kernel source `x162_tuned.hpp` and 146's `x146_table.hpp`, `shadow_table_core.py`, the label function.
   - Pin the nine OBJ meshes of idea 95 `04_merge` (manifest sha256), and idea 166's scene inputs (layout and path JSON).
   - Self-check: `pin_config.py --check` passes; the table file count is 27; each file starts with `X146TBL1`.

b. **Copy and build the tool.** Copy `winning_ideas/168_scene_stored_tables/cpp/` to `cpp/src/nosp_x169_scene_shadow_tables.cpp`
   (plus `x149_gl.*`, `x149_math.hpp`). Add a depth-only sun pass (1024 map, colour writes off, depth on, back-face culling on),
   copying 146's shadow-pass setup (`nosp_x146_shadow_table.cpp:288-300`). Build with `cpp/build_tool.bat` into `build-variants/x169/`.
   - Self-check 1: `--mode selfcheck` (149's GL checks) OK on the RTX 3080.
   - Self-check 2 (nine meshes together): a scene of all nine meshes, 10 objects. Draw the objects forward and reversed.
     The depth maps of `shadow_all` must be identical. Each object's buffers are bound before its call (idea 171's lesson).
   - Self-check 3: no network or inference symbol in `cpp/src` (grep), as 168's static test.

c. **Sun position, key and tables.** Add the key: sun position in the object's frame (`R^T (sun_world_pos - t)`, with R from the yaw),
   then 146's `CellOf`. Add 146's table reader (copied, read only).
   - Self-check 1: the C++ cell equals `shadow_table_core.cell_of` on 100,000 seeded (direction, distance) pairs, including
     distances 0.9, 1.0, 1.5, 2.0, 2.1 R (shell edges). 0 differing cells.
   - Self-check 2: the rows read equal the file's rows (byte compare on 20 cells per mesh and seed).
   - Self-check 3: a copy with the same yaw gets the same cell (copies share the table).
   - Relabel (option A in section 5; step only if the owner chooses A): run 146's `RunLabels` with the scene's sun map
     (same projection, same map size, aimed as the scene map is) on the nine meshes and three seeds. Read as GPU work.
     Estimate: about 21 min GPU at 146's pose count (222,336 poses); about half with one shell. Build the table files with
     146's `write_table`. Pin them. Self-check: the labels of 146's pose set agree with 146's file where the frustums agree.

d. **Arms.** Add the arms of section 3 to the scene mode. Copy 162's tuned kernels (`x162_tuned.hpp`) and 146's planes.
   - Self-check 1: a table that keeps every group makes `t146` and `t162` draw the same groups as `obj_light_frustum`.
   - Self-check 2: `t162`'s tuned test keeps the same groups as its scalar reference on random sun frusta (162's self-check).
   - Self-check 3 (what the depth map holds): after each arm, read the depth map. Count pixels where the arm is nearer than
     `shadow_all` (must be 0) and pixels where it is farther (holes, reported). Holes reference: the scene's own depth.
     Report per object size and per distance band.
   - Self-check 4: the draw count of each multi-draw is at most the row's own length; the summed counts equal the drawn groups.
   - Self-check 5: `glIsEnabled(GL_CULL_FACE)` is true and front face is set the same way at the start of every arm.
   - Self-check 6: the moving-sun path: the cell changes on yaw and on sun moves only (no other key input).

e. **Flow, scoring, gate, reported arms.** Copy 168's `scripts/run_flow.py`, `flow_math.py`, `scene_layout.py`, `scene_text.py`,
   `seeded.py`. Do not copy `table_export.py` (no 132 export here). Replace the network-rule check by the static no-network check.
   Write:
   - `reported_arms.json`: `gated` = `t146` and `t162` (one unit each); `shadow_all` and `obj_light_frustum` as baselines;
     `obj_light_frustum_b` as "not a method"; `oracle` as "not a method". A test fails if a baseline is named as gated (168 risk 5b).
   - The conditional table for the moving sun, with wording that says it decides nothing.
   - Self-check: `run_flow.py --help`; a dry run of the source, tool and estimate stages (no timing).

## 5. Tests

- `test_gate_math.py`: the four criteria, the bootstrap over rounds (seed 20261109), the worst of 3 seeds, the A/A rule.
- `test_table_arms.py`: key and cell (step c), table reader, copies share rows, miss path.
- `test_depth_maps.py`: the depth-map check of step d (nearer = 0), the two-order check of step b.
- `test_reported_arms.py`: gated arms are the table arms; baselines are not gated.
- `test_static.py`: no network symbol, back-face flag set in every arm, pins match.
- `test_estimate.py`, `test_summary_text.py`: estimate arithmetic; the wording of the conditional table.
- `test_tuned_kernel.py`: 162's tuned kernel source checks (copied).
- Run `python -m pytest playground/169_scene_shadow_tables/tests` on this idea's tests only. Integrity: `python playground/_shared/integrity.py --static 169_scene_shadow_tables`.

## 6. Quick run, full run, time estimate

- Quick (`run_all.bat --quick`): S10 only, seed 1337 only, 5 rounds (warm-up 2), 64 frames per slot, the moving-sun path
  reported beside it. Ends INCOMPLETE and is never a result. Writes `quick_rates.json` (measured per-arm rates) and a full-run projection.
- Full (`run_all.bat`): S10, S40, S160; seeds 1337, 2024, 7; 20 rounds; 64 frames per slot; arms of section 3. The full run
  refuses to start without the quick run's rates (as 168's flow does). The moving-sun path runs once per size, reported only.
- Estimate: 171 and 168 each took 13 minutes for the full run. This plan has five gated and reported timed arms and the
  largest scene (40 million triangles at S160, one depth pass of all objects per frame). Rough: about 15 to 25 minutes timed.
  Plus about 21 minutes of GPU labels if option A is chosen. Total rough: about 35 to 50 minutes. The quick run replaces it.
- If the estimate grows over 3 hours, the flow prints it loudly. Shrink order: rounds first, then the moving-sun path, then
  the reported arms. Seeds are never cut.

## 7. Order of work and when it may run

1. The owner answers section 6 (options). 2. Build steps a to e in a quiet block (no timing). 3. Quick run, alone on the
machine (the run queue rules apply; no git commits or agents during timing). 4. Full run, in a quiet block. Winners stay frozen.

## 8. Risks

1. The table is labelled for per-object light poses, not one sun map (pre-check section 2d). Without relabelling, the arms
   are a different method. Option A removes this; option B changes the setup.
2. Holes from the union over a cell's poses (0.19 % to 0.78 % of visible groups in 146). Reported only.
3. A sun map that does not cover the view's receivers gives missing shadows. Holes against the scene depth show it.
4. Host cost per object at 160 objects (decision 1 to 3 us, hand-off 0.4 to 1.2 us in the records). Inside the timed number.
5. Timer noise from other programs. A quick run that shows noise stops the full run.
6. Scene scale: 40 million triangles in one depth pass. The draw of `shadow_all` may be GPU-bound at S160; the table arms
   then show their GPU saving only. Measured, not assumed.
7. The 146 seeds differ from the scene seeds (mapping in step a).

## 9. Questions for the owner (multiple choice; no answer means the recommended option)

1. One world sun map with relabelling (A, about 21 min GPU labels), or one light per object with the existing tables (B)? Recommended: A.
2. Sun map projection: 146's 30 degree perspective (tables match), or orthographic? Recommended: 146's projection, with a
   coverage check of the scene box; if it does not cover the view, ask again.
3. Verdict units: each table arm its own verdict (as 168 declared), or "at least one table arm" (as 168 graduated)?
   Recommended: each arm its own unit.
4. Baseline strength: `obj_light_frustum` with the tuned test (162's kernel) is gated; 146's scalar test is reported beside it.
   Recommended: yes.
5. A fixed sun gives one key per object. A precomputed per-object list (as 171's caches) would be cheaper. Recommended:
   report it as a note, no arm.
6. Scene seed to table seed: 1337 to 31337, 2024 to 4242, 7 to 9001, in order. Recommended: yes.

Nothing in this plan changes a winner. Idea 169 is a new folder; winners are read and copied only.

## 10. Catalog and todo text (for the main session to merge)

- 169 scene_shadow_tables: "Idea 166's scene with 146's and 162's shadow-caster tables, one per object, one fixed sun; no network; the shadow pass counted." Parents: 146, 162, 166 (and 168 for the scene tool). Main session sets the wording (PLAYGROUND_RULES section 12).
- todo (one line): `build-169-scene-shadow-tables`: build steps a to e in `playground/169_scene_shadow_tables/`, then the sun relabel if option A, then the quick run, then the full run in a quiet block.
- queue line (after the build): `169 scene_shadow_tables: quick run, then full run (estimate about 35 to 50 minutes including labels, to be replaced by the quick run's rate)`.

## 11. Build status (2026-11-19, tool build)

build_169_tool: PARTLY BUILT (last passing step 2)

- Step 1 (copy of 168's tool, renamed nosp_x169_scene_shadow_tables): built to build-variants/x169; selfcheck OK on the RTX 3080. Camera-table arms t145 and t147 still present (removed at step 4).
- Step 2 (one fixed sun, orthographic 4096 map over the scene box, depth-only caster pass): shadow_selfcheck, S10, sun 30,50: SHADOW_ORDER_CHECK objects=10 meshes=9 res=4096 side=39.6492 covered_texels=331724 differing_texels=0.
- Step 3 (sun tables, one mesh test, T100k_1 = mesh 0, 1464 groups): NOT PASSING. Plain 4x4 sub-grid union: 559 wrongly dropped groups in 200 random directions. 8x8: 126. 4x4 with margin 1 cell: 22. 2x2 with margin 2: 62. 6x6 with margin 1 (fill 143.8 s, 76176 renders): 9 (7 of 200 directions). Kept share 52.9 %. Zero is not reached; the margin used (1 cell) is the tool's own choice, not 146's (146 has no margin or dilation: its labels are one samples-passed test per group against a depth prepass, nosp_x146_shadow_table.cpp:835-925).
- Steps 4 (timed scene arms) and 5 (mixed and shadow-pixel checks): not written.
- Hashes: tool exe sha256 c08c2efd37dbd6cd41c7e95b12e4441c7d793ac8adbbfd351f20dfb3c8f92f08; source sha256 1f7e654e0b757d7a116756a44e0e6af4e30df5f3faa23fdaf33c3853aa860393.
- Static check: no network or inference symbol in cpp/src (only a comment mentions ONNX).
- Meshes file for the 169 tool: playground/169_scene_shadow_tables/configs/meshes_seed1337_notables.txt (168's list with table column -).
- Not verified: any timing; flow; scene arms; mixed check; shadow-pixel check.

## 12. Build status (2026-11-19, wave worker, steps 3 to 6)

build_169_tool: BUILT (last passing step 6). Caveats in the list below.

- Step 3, fill (GPU, untimed; 6 x 6 sub-samples, margin 1 cell, 200 random directions per mesh; reported, not gated):
  - FILL_CHECK lines (wrongly_dropped_groups / of_visible_groups): T100k_1 9/72165 (worst, 0.0125 %), T100k_2 0/161563, T100k_3 2/36163, T250k_1 14/251298, T250k_2 12/238272, T250k_3 4/244132, T500k_1 23/345273, T500k_2 20/498951, T500k_3 9/357499.
  - Fill seconds per mesh: 137, 169, 131, 284, 282, 274, 507, 543, 505; total about 2831 s (47 min), above the 25 to 40 min expected. No mesh took over 15 min.
  - Tables: playground/_output/169_scene_shadow_tables/tables/<mesh>.sun.bin, magic X169SUN1, 256 cells.
- Step 4, sun pass (scene mode): t145 and t147 and their camera tables removed. Arms shadow_all, grp_frustum_tuned, grp_frustum_tuned_b (A/A twin, adjacent, alternating), t_sun. Row per object recomputed every frame (lookups counted). Command rows uploaded before the timed loop; the draw count equals the row's own count. The tuned kernel is copied from winner 162 and built with /arch:AVX2 /fp:precise.
- Step 5: MIXED_CHECK differing=0 (normal), differing=10 of 10 with --inject-other-mesh 1 (teeth shown, no rebuild needed: the injection is a runtime flag). SHADOW_CHECK, three suns, S10: shadow_all and grp_frustum_tuned 0 differing texels; t_sun 0.0000 %; wrongly dropped 0.0000 % for all three arms.
- Step 6 smoke (S10, 8 frames, 1 repeat, sun 222.3910,51.3306, all four arms): stats written to playground/_output/169_scene_shadow_tables/smoke/smoke_S10_stats.csv. Owned groups 11515 of 35493. Drawn share against shadow_all: groups t_sun 65.1 %, grp_frustum_tuned 100 %; triangles t_sun 65.1 %, grp_frustum_tuned 100 %. The sun's frustum covers the whole scene box, so the grp test keeps everything. Wrongly dropped 0, hidden by other object 0. AVX2 vs scalar: 0 differing groups of 35493. The smoke's timings are not a result.
- Sun directions (python random.Random(seed): az uniform 0-360, then el uniform 30-70): seed 1337 -> 222.3910,51.3306; seed 2024 -> 169.2327,59.1306; seed 7 -> 116.5798,36.0340.
- Tool sha256: exe 1aace8494d19b0b822519c03f4aa306b179fc357593c783f8529fa3dec465fdb; source 73806d4db6d4145e3f6688fe5d4f32f5e804311aa6bfb0d570376caccf181f88.
- Scene-mode command line (the flow will need this): nosp_x169_scene_shadow_tables.exe --mode scene --scene <S*.scene.txt> --path <S*.path.txt> --meshes playground/169_scene_shadow_tables/configs/meshes_sun_tables.txt --sun AZ,EL [--sun-motion DEG] [--res 4096] --arms shadow_all,grp_frustum_tuned,grp_frustum_tuned_b,t_sun --frames N --warmup W --repeats R --order-seed S --out <csv> --stats-out <csv>
- Not verified or missing: no timed result (none asked for); scene_selfcheck (166's, kept) not run; the table fill rate is above the plan's estimate; the flow, tests and estimate are not written; the fill check uses one random seed (169) and 200 directions; the hidden-by-other count is 0 for the one smoke sun, which may be a property of this layout and was not checked on S40 or S160; the S40 and S160 scenes were not run at all.

## 13. Build status (2026-11-19, build wave: flow, tests, README)

build_169: PARTLY BUILT (last passing item: the untimed stages). The flow is written; no timed run has been made.

- Flow (`playground/169_scene_shadow_tables/scripts/run_flow.py`, with `flow_math.py`, `scene_layout.py`, `scene_text.py`,
  `seeded.py` copied from winner 168): stages source, tables, tool, estimate, timing, score, summary. Sun directions are config
  values; the seeded rule (python random.Random) is recomputed in the tests, not in the flow (rule 9 flags random in flow code).
- Gate as declared in the config: one verdict unit per scene size (S10, S40, S160), the table arm t_sun, fixed sun, worst of the
  three suns, the four criteria against shadow_all and grp_frustum_tuned; A/A limits from the config; holes reported only.
- Runs: gated 9 (3 sizes x 3 suns, fixed sun, path mix_1 only sets the frame count); conditional 18 (moving sun, 0.1 and 1.0 deg per
  frame). Full: 27 runs, 4 arms, 20 rounds with 5 warm-up, 128 / 32 / 8 frames per round at S10 / S40 / S160.
- Quick: S10, seed 1337, the fixed sun and the 1.0 deg moving sun; 20 rounds with 5 warm-up (15 timed pairs per run, so the
  A/A control has 15 pairs per run; no splitting was needed).
- Untimed stages run in quick mode (`--only source`, `--only tables`, `--only tool`): all pins match; FILL_CHECK on all nine
  meshes (wrongly dropped groups 9, 0, 2, 14, 12, 4, 23, 20, 9 of 72165, 161563, 36163, 251298, 238272, 244132, 345273,
  498951, 357499 visible groups); SHADOW_ORDER_CHECK differing 0 at S10; MIXED_CHECK differing 0 and count_mismatch 0;
  SHADOW_CHECK 0 differing texels for shadow_all and grp_frustum_tuned on the three suns (t_sun 0 as well).
- Tests: 44 pass (`python -m pytest playground/169_scene_shadow_tables -q`), including a wiring test of the score and summary
  stages on made-up rows written to a temporary folder (no result).
- Static integrity: OK.
- Not done: no timed run (quick or full), so no quick_rates.json, no estimate, no gate result. The tool's scene mode had not
  been run in this wave; its CSV layout is checked only by the wiring test.
- Open: the tool does not print the SCENE_MS line the flow of idea 168 parsed, and its scene CSV has no triangle count; the flow
  uses the wall time minus the timed rounds for the fixed cost and checks the object count only.

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run PASS 3/3: aa_abs_error_max 0.0018, aa_halfwidth_max 0.0034, S10_med_shadow_all 0.7148, S10_med_grp_frustum_tuned 0.5667, S40_med_shadow_all 0.7330, S40_med_grp_frustum_tuned 0.5802. Hardware record VALID. owner_decisions item 197.
