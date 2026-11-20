# Plan: stored tables in a scene (idea 168)

Date: 2026-11-19. Status: PROPOSED. Nothing here is built, run or declared. The main session builds from this plan.
Pre-check: `.ignore/audit/precheck_168_scene_tables_2026-11-19.md` (verdict: ROOM for the 145 arm; 147 arm CANNOT TELL).
Plain English. Percentages are % of the frame.

## 0. Scope and rules

- Second step of the owner's real scene test (`plan_real_scene_test.md`, group 2, order: caches 167, tables 168,
  shadow tables 169, build-time 170). The owner's answers of 2026-11-19 apply: all nine meshes of idea 95, scenes of
  10, 40 and 160 objects, a walk-through mix gate, slow, fast and in-place sets reported beside it.
- Frozen, read and copy only: `winning_ideas/145_table_vs_live_occlusion/`, `winning_ideas/147_one_mesh_table_normal_bins/`,
  the 145 and 132 outputs, idea 167's folder and outputs, idea 166's harness. Nothing in them is edited.
- New folder only: `playground/168_scene_stored_tables/`. No network, no training, no timed run in this plan's build steps.
- Holes (wrongly hidden parts) are reported only, never a criterion.
- Every cost is inside the timed frame: transform, key, row read, range merge, bin test, draw, host decision time.

## 1. What it is

Each object of the scene (idea 166's layout, camera in the object's own frame) decides which of its groups to draw from
a stored table of hidden groups, read-only, one table per mesh and seed:

- `t145`: idea 145's table. Key = 96 cube cells of the object-frame view direction x 3 distance bands (shell 0 at 0.4 R,
  shell 1 at 0.6 R, shells 2 to 5 at 1 to 8 R together). The row is the any-view-keeps group mask. Kept groups are drawn
  as merged ranges.
- `t147`: idea 147's bins. As `t145`, and inside each kept group only the normal bins that are not wholly back-facing for
  the camera (6 bins, open geometry always drawn), as ranges.

Sharing: copies of one mesh share its table and bins (rule 3 of the brief). Per-object state: none. No cache upkeep.
Lookup per kept object per frame: about 55 ns (idea 132's recorded value).

Device path: the table and the bin test run on the host, the draw on the GPU, as in 147. There is no network, so the
owner's network device rule does not apply. No read-back in the timed path.

## 2. Gate (PROPOSED; the owner confirms it; not declared)

Each table arm is its own verdict unit (`t145` and `t147`), as idea 167 did for its caches.

Per arm, at S10, S40 and S160, on the walk-through mix (4 paths):
1. Whole frame time (every cost inside) is below `obj_frustum` AND below `draw_all`.
2. Median over the 4 paths below 1, and the 95 % bootstrap upper end below 1 against each baseline.
   Bootstrap over the 4 paths, 10,000 resamples, seed 167 (as idea 167's config).
3. Worst of the 3 seeds (1337, 2024, 7).
4. A/A twin (`obj_frustum_b`) within 0.25 % of 1, half-width at most 0.5 %. Else INCOMPLETE.
5. Renderer must be the RTX 3080. Else ERROR.
6. Not model-scored: the gated arms are a table and a geometric test (147's rule). Say so in the config.
7. Holes: reported only.
8. Slow, fast and in-place paths: reported beside the mix in a table, and a "Conditional results" table. That table
   decides nothing. Its rows say the arm "also beats both baselines on this path set" when it does, and mark the rows
   that are the gate itself (the wording fix from pre-check risk 5c).

Reported, never gated: decision time per kept object (p50, p95, p99, new in 168), the lookup and bin counts, the fill
source shares (own, nearest, constant), triangles and parts drawn, holes, the drawn share, bins against table.

## 3. Arms (in the timed scene mode)

| arm | what it does | role |
|---|---|---|
| `draw_all` | every object whole, one draw each | baseline |
| `obj_frustum` | per-object frustum test (CPU), kept objects drawn whole | strongest baseline (gate) |
| `obj_frustum_b` | the A/A twin of `obj_frustum`, adjacent, alternating per round | control, not a method |
| `t145` | frustum kept list, then per kept object: object-frame view, key, row, ranges, draw | gated |
| `t147` | as `t145`, plus the normal bin test inside kept groups, ranges, draw | gated |

Hardware back-face culling is ON in every arm (owner question 1). The winners' gates used it on both sides.

Object-frame view (as idea 167): `eye_o = R^T (eye - t)`, `target_o` and `up_o` likewise, with R from the object's yaw.
Key: direction of `eye_o - rig centre` in the mesh frame, cube cell (96), distance d / R mapped as idea 132 does
(nearest of 0.4, 0.6, 1, 2, 4, 8 R; shells 0 and 1 alone, shells 2 to 5 as band 2; beyond 8 R = band 2; below 0.4 R = band 0).

## 4. Build steps (a to e), each with a self-check

Work only in `playground/168_scene_stored_tables/` and `build-variants/x168/`. Copy from frozen sources; never edit them.

a. **Inputs and pins.** Write `configs/scene_stored_tables.json`.
   - Pin the 27 table files: `playground/_output/145_table_vs_live_occlusion/full/03_masks/<mesh>/table_seed<S>.bin`
     (nine meshes, seeds 1337, 2024, 7), by sha256 (`.ignore/context/tools/pin_config.py`).
   - Pin idea 167's scene inputs (layout and path JSON, 44 pins in its config) by the same values, since the scene is the same.
   - Pin the nine OBJ meshes of idea 95's `04_merge` (manifest sha256).
   - Pin the copied sources: idea 167's tool source (`446315cb...`), idea 147's tool source, idea 145's tool source.
   - Self-check: `pin_config.py --check` passes; each table file is 158,112 bytes; the file count is 27.

b. **Copy and build the tool.** Copy idea 167's `cpp/` to `cpp/src/nosp_x168_scene_stored_tables.cpp` (plus `x149_gl.*`,
   `x149_math.hpp`). Keep the 149 whole-mesh and selfcheck code unchanged. Add arm names `t145`, `t147`. Turn on hardware
   back-face culling in every arm. Build with `cpp/build_tool.bat` into `build-variants/x168/`.
   - Self-check: `--mode selfcheck` OK on the RTX 3080; `--mode scene_selfcheck` (idea 167's) OK; the tool's sha256 recorded.
   - Self-check: `grep` finds no ONNX, Runtime or network symbol in `cpp/src` (no-network test).

c. **Object-frame key and table reader.** Add the key (section 3) and the 288-row reader (copy the mask reader of 145's
   tool, read only). Self-check against Python: load idea 73's `table_core.py` and idea 65's `cell_index` by path with
   their sha256 checked. On 100,000 seeded (direction, distance) pairs, including distances 0.2, 0.4, 0.6, 1, 2, 8, 20 and
   60 R: 0 differing keys. Check the 288-row count, and that rows read by the tool equal the file's rows (byte compare on 20
   keys). Check that 1 R, 8 R and 60 R give band 2 and 0.4 R gives band 0.

d. **Arms `t145` and `t147` in the scene.** Add the two arms to the scene mode. Copy the bin build and the bin test of
   147's tool (its `--self-check` and its cone test). Self-checks:
   1. A table that keeps every group makes `t145` draw the same triangles as `obj_frustum` (count check).
   2. `t147` with one bin per group draws the same triangles as `t145`.
   3. `t147`'s bin test drops no front-facing triangle: the exact per-triangle test on 2,000 scene objects x 200 seeded
   poses, 0 differences (147's bins rule: a bin is skipped only when its whole cone faces away).
   4. Hole cause check (report only, no gate): for the S10 mix path, `t145` holes against the exact reference, split by
   distance band (0, 1, 2) and by fill source (own, nearest, constant). This is the check for pre-check risk 5a.

e. **Flow, scoring, gate, reported arms.** Copy idea 167's `scripts/run_flow.py`, `flow_math.py`, `scene_layout.py`,
   `scene_text.py`, `seeded.py`. Do not copy `cpu_network_rule.py` (there is no network here; replace it with the
   no-network static check). Arms: the five of section 3. The summary writes:
   - `reported_arms.json` with `gated` = the two table arms, one verdict unit each; `obj_frustum` and `draw_all` as
     baselines; `obj_frustum_b` as "not a method". A test fails if `gated` is `obj_frustum` or `draw_all` (risk 5b).
   - The conditional table with the wording of section 2, item 8.
   - Self-check: `run_flow.py --help`; a dry run of the source, tool and estimate stages (no timing).

## 5. Tests

In `playground/168_scene_stored_tables/tests/` (run by `tools/training/.venv/Scripts/python.exe -m pytest`):
- `test_gate_math.py` (copied from 167; bootstrap, medians, A/A, shares).
- `test_object_frame.py` (copied from 167; object-frame view against a CPU reference).
- `test_key_bands.py` (step c: 288 keys, band 2 for 1 R, 8 R and 60 R; band 0 for 0.4 R).
- `test_table_rows.py` (step c: rows equal the file, pins match).
- `test_reported_arms.py` (step e: `gated` is `t145` and `t147`, never a baseline; the baseline `obj_frustum` is not a method).
- `test_no_network.py` (static: no ONNX or network symbol in `cpp/src`; no network file in `scripts/`).
- `test_conditional_wording.py` (the rows say "also beats both baselines" and carry the decides-nothing note).
Integrity: `playground/_shared/integrity.py --static 168_scene_stored_tables` (static only).

## 6. Quick run, full run, time estimate

- Quick (`run_all.bat --quick`): S10, walk-through and slow sets (6 paths), seed 1337, 20 rounds (warm-up 5). Ends
  INCOMPLETE and is never a result. Writes `quick_rates.json` (measured rates) and a full-run projection.
- Full (`run_all.bat`): S10, S40, S160; four sets (walk-through 4 paths, slow 2, fast 2, in-place 1); seeds 1337, 2024, 7;
  20 rounds. The full run refuses to start without the quick run's measured rates (as 167's flow does).
- Estimate: idea 167's full timing took 710 s (12 minutes) with six arms. 168 has five arms, so the estimate is about
  10 minutes for the full run, plus setup. This is an estimate: the flow prints the real one after the quick run. Shrink
  order if it grows: rounds first, then the in-place path, then the last slow and fast paths. Seeds are never cut.
  Target 150 minutes, refusal over 180, as idea 167.

## 7. Order of work and when it may run

- One worker builds steps a to e in its own folder (about 2 to 3 hours). The worker does no timing.
- Main session: runs pytest and the selfchecks, then the quick run, then the full run in one quiet block. No git commands
  and no agents while a run is timing (memory rule). Each run gets its estimate line in `queue.md` first.
- Not in this plan's scope: any change to idea 167, the caches, 169 or 170.

## 8. Risks

1. Host bin cost (147's `t147`) at 40 and 160 objects. The CPU bounded many views in 147's records. Measured in the quick
   run as bin time per kept object (p50, p95, p99). If it cancels the draw saving, `t147` is reported as a loss.
2. Distances above 8 R: the table answers as band 2 (fitted on 1 to 8 R). The gain may shrink. Measured, not assumed.
3. Holes from poses the stored data never covered (pre-check 5a). Reported; the step d check explains the cause.
4. Back-face culling in the scene (risk 5d). Fixed by step b; a test checks the flag is on in all five arms.
5. Timer noise: other programs make a hardware record INVALID. The run queue rules apply. A quick run that shows
   noise stops the full run.
6. The distance unit (idea 132's unit radius vs the scene's R). Checked in step c; if they differ, the bands shift and
   the plan stops.

## 9. Questions for the owner (multiple choice; the main session asks, no answer means the recommended option)

1. Turn hardware back-face culling on in all five arms (the winners' rule)? Recommended: yes.
2. Gate `t145` and `t147` as two separate verdict units, as idea 167 did? Recommended: yes.
3. For `t147`: keep the host bin test (as built in 147), or add a GPU bin pass in step b? Recommended: host first; a GPU
   pass only if the quick run shows the host bin time takes more than the draw saving at 160 objects.

Nothing in this plan changes a winner. Idea 168 is a new folder; winners are read and copied only.

## 10. Catalog and todo text (for the main session to merge)

- 168 scene_stored_tables: "Idea 166's scene with 145's bucket table and 147's normal bins, one per object, no network; per-object lookup, bins counted in the frame." Parents: 145, 147, 166 (and 167 for the scene tool). Main session sets the wording (PLAYGROUND_RULES section 12).
- todo (one line): `build-168-scene-tables`: build steps a to e in `playground/168_scene_stored_tables/`, then the quick run, then the full run in a quiet block.
- queue line (after the build): `168 scene_stored_tables: quick run, then full run (estimate about 10 minutes, to be replaced by the quick run's rate)`.

## 11. Build notes, step 1 (worker, 2026-11-19): what the stored tables are

Read from the frozen sources only (145, 147, 132, 73, 65). No file was changed in them.

- Table rows (idea 132, the 288-key table): `playground/_output/132_bucket_answer_table/full/05_fill/idea100__<mesh>__seed<S>/bucket_answers.npz`,
  key `answers` = (288, G) uint8, 1 = draw the group, 0 = skip; key `constant` = (G,) the constant row (all-view any-keep).
  G = groups of the mesh at max-group 64 (T100k_1: 1464).
- Key (idea 73, `cell_band`): cube cell of the direction (idea 65 `cell_index`, 4 x 4 cells per face; face = dominant axis
  and sign, numpy argmax takes the first of equal maxima; u, v = floor((c / dominant + 1) * 0.5 * 4) clipped to 0..3;
  cell = (axis * 2 + negative) * 16 + u * 4 + v), times 3, plus the band. Band of shell: [0, 1, 2, 2, 2, 2].
  Direction = eye in the mesh frame minus the rig centre. Shell = view's distance shell (scales 0.4, 0.6, 1, 2, 4, 8 x R,
  idea 89's SHELL_SCALES).
- Table file, one per mesh and seed (the 145 output, the same bytes in 147): `playground/_output/145_table_vs_live_occlusion/full/03_masks/<mesh>/table_seed<S>.bin`.
  It is NOT the 288-row table. It is (108, G) uint8, 1 = draw: the held-out views of that mesh (in export order), each row
  `answers[key(view)]`. Checked in Python: `answers[keys] == table_seed1337.bin` for T100k_1, seed 1337, all 108 rows, 0 differ.
  Size 158,112 bytes for T100k_1 (108 x 1464). The 27 files: 9 meshes x seeds 1337, 2024, 7; all found (27 files).
  147's copies are byte-identical (sha256 equal for T100k_1, all three seeds).
- The 288-row answers table, with the same view export: `.../132.../full/02_export/idea100/<mesh>__seed<S>.npz` (keys `direction`,
  `shell`, `split` = heldout (108) or train, `keep`). Held-out views are the 108 rows with split 'heldout'.
- Group count of the scene: 167 and 132 use max-group 64 (`max_group` in both configs), so one set of groups.
- 147's bins: NOT a stored table. Built at load time from the mesh triangles (`BuildBinLayout`, `MakeCone`, 6 bins by the
  dominant axis and sign of each triangle normal; open or degenerate triangles in an always-drawn tail), then per frame a
  cone test per group and per bin (`BuildBinRanges`). The bin code lives in 147's tool source (lines ~600-1000), to be ported.
- Shell from distance (for the scene): the decision is mine, not checked against 132's midpoints: band 0 below 0.49 R
  (log-midpoint of 0.4 and 0.6), band 1 below 0.775 R (log-midpoint of 0.6 and 1), band 2 otherwise.
- Table lookup cost: not measured here. The 145 README quotes 55 ns from idea 132.

## 12. Build notes, steps 2 and 3 (worker, 2026-11-19)

- Step 2 (table reader, `--mode table_selfcheck`, `scripts/table_export.py`): the tool reads the 288 x G table
  (`T168` file, exported from 132's answers), computes the key in C++ (cube cell x 3 + band) and writes each view's row.
  Against idea 145's stored `table_seed<S>.bin` (108 held-out views, all 27 files, 2,916 views): 0 differing keys vs numpy,
  0 differing rows vs idea 145, 0 differing drawn-group lists. 100,007 views (100k seeded random directions with ties and
  zeros, plus 7 special ones, all six shells): 0 differing keys. The built-in band rule holds (0.2, 0.4 R band 0; 0.6 R
  band 1; 1, 2, 8, 20, 60 R band 2).
  147: its 27 mask files are byte-identical to 145's (sha256 checked for T100k_1, all seeds). The 147 bins are NOT built.
- Step 3 (`--mode scene_part_selfcheck --kind t145|t147`): 100,000 seeded placements (yaw, translation in +-50), object-frame
  eyes at 0.2 to 60 R. Key direct vs key after moving the eye to the world and back: 0 differing (double path); the float
  path diagnostic also 0. Both kinds run the same table lookup: the t147 bin test is not in the tool yet.
- Step 4 not started: the t145 and t147 scene arms, the stats pass, the removal of v2, v3, onion4 and the network code, and the
  smoke run all remain. The t147 arm needs the bin code of 147 (its `BuildBinLayout`, cones, `BuildBinRanges`) ported.
- Tool sha256 after step 3 (build-variants/x168/bin/nosp_x168_scene_stored_tables.exe): 085e1583b727a2936cf12e78e6974123a643487433946c034d00289cbc55b9fd.
  `--mode selfcheck` and `--mode scene_selfcheck` pass on the RTX 3080 (GL 4.3).

## 13. Build notes, step 4 (worker, 2026-11-19): the scene arms

Result: BUILT (sub-steps 4a to 4f). Nothing timed, no flow run, no training, no git. Tool sha256 (the exe in
`build-variants/x168/bin/`): ddca922d5d98b5c34a259cad0b58ab342139ad3e85e2cacc00e8f0b61734a439.
Source sha256: `cpp/src/nosp_x168_scene_stored_tables.cpp` 989cbe3f...; `cpp/shaders/cull.comp` d85d790f...

- 4a. The shell of a distance was log-nearest in step 3. Idea 132 (`export_masks.py`, `_nearest`) takes the nearest of
  0.4, 0.6, 1, 2, 4, 8 R on a LINEAR scale (argmin of |d - scale|). Breakpoints: 0.5, 0.8, 1.5, 3, 6 R. The tool now does
  the same (`TableShellOfRatio`). Band 0 up to 0.5 R, band 1 up to 0.8 R, band 2 beyond. The old log rule differed on
  (0.49, 0.51) and (0.775, 0.8). Winner 145's tool has no distance rule (its masks are per held-out view). Beyond 8 R
  the outermost band answers and is counted (`rows_beyond_last_band`). Check: 100,000 seeded distances, 0 differing bands.
- 4b. Arm `t145`: frustum kept list (obj_frustum's test), object-frame eye, key, row. Each row's command list (merged runs of
  kept groups, cull.comp's 5-uint layout) is uploaded before the timed loop; a frame only selects a row (one
  MultiDrawElementsIndirectCount per kept object, as the cache arms). Check `table_rows_selfcheck` (S10 meshes, seed 1337):
  2,592 rows, 0 differing rows, 0 differing GPU uploads. Count check: all-keep triangles equal each object's triangles
  (10 objects, 0 differing). This is a count of index totals, not a GPU draw comparison.
- 4c. Arm `t147`: idea 147's bins (6 bins, open components always drawn, SSE2 side test, cones, range walk), ported
  verbatim in logic. Binned index buffer and its VAO built once per mesh; per frame the bin test runs on the host
  inside the decide time and one glMultiDrawElements draws the ranges (147's draw call). Check `table_bins_selfcheck`,
  2,000 seeded object-frame eyes per mesh x 9 meshes, the eye's row and the all-keep row: 0 differing range lists against
  an independent scalar re-implementation of 147's test; 0 differing blocks; 0 differing GPU copies. Exact per-triangle
  test on the first 500 eyes: 957,031,792 front-facing triangles, 0 dropped.
  DEVIATIONS from the plan: (i) 147 stored no per-view bin ranges, so the reference is a re-implementation, not 147's
  outputs; the views are seeded eyes, not 147's views; (ii) "t147 with one bin per group draws the same triangles as
  t145" is not an identity (one bin per group still skips all-back groups): not run; the per-triangle check replaces it.
- 4d. The stats pass (untimed): per arm frustum_kept, objects drawn, parts (groups with a drawn index), triangles, the
  reference parts (exact per-object, `ExactCounts`), wrongly hidden parts (group level), rows beyond the last band.
  Timed CSV unchanged in columns.
- 4e. Removed: all network code (Net, weights, ParseNet, NetLogitCpu), Runner, Arm, arms v1, v2, v3, v4, v4_hit, onion4,
  labels, infer, time, precheck, the pyramid self-check and arms, the cache zone helpers from the selfcheck, the cache
  scene arms and their self-check, the network variants of cull.comp (NET_ALL, V4, OUT_LOGIT, EMPTY_MODEL). CMake: no
  onnxruntime lib, no define, no include, no DLL copy; the exe has no onnxruntime string. `grep -i "onnx|infer|network"`
  over cpp/ finds only "no network" comments. Mesh table now has 8 columns: index path max_group rig x y z unit table.
- 4f. Smoke (S10, mix_1 path, 8 frames, 1 repeat, all five arms; untimed numbers only, not results):
  triangles per frame: obj_frustum 1,357,050; t145 945,162 (69.6 % of obj_frustum); t147 797,644 (58.8 %).
  Wrongly hidden groups: 79.9 of 3,947.1 reference groups per frame (2.0 %) for both table arms (group level).
  Rows beyond the last band: 0 on this path. Both files written; rc 0.

Self-checks at the end of step 4 (tool above): `--mode selfcheck` ok; `--mode scene_selfcheck` ok;
`table_selfcheck` 27 tables, 2,916 views, 0 differing keys, rows, part lists (seeds 1337, 2024, 7);
`scene_part_selfcheck` t145 and t147 keys: 100,000 cases, 0 differing; `table_rows_selfcheck` and
`table_bins_selfcheck` as above.

Scene command (the flow must write the 27 tables itself with `table_export.export`, and a mesh table per seed; the
scene file and path set are 167's, unchanged):

    build-variants\x168\bin\nosp_x168_scene_stored_tables.exe --mode scene --scene <S10|S40|S160>.scene.txt
      --path <S>.<set>_<n>.path.txt --meshes <meshes168_seedS.txt> --arms draw_all,obj_frustum,obj_frustum_b,t145,t147
      --frames <N> --warmup <W> --repeats <R> --order-seed <S> --out <PREFIX>_timed.csv --stats-out <PREFIX>_stats.csv
      [--width 1024 --height 1024] [--allow-battery]

Not done or not verified:
- Plan step d.4 (hole cause by distance band and fill source): not done.
- The flow: `scripts/run_flow.py` and `run_all.bat` are still idea 167's copies. They pass `--slots`, `--zone-deg`, the
  weights column and the arms v3 and onion4, so they will fail with this tool until updated. Not run.
- Scene mode run only on S10 and seed 1337 (smoke). Seeds 2024 and 7, S40 and S160: not run.
- No timing taken. The table lookup cost (55 ns, idea 132) and the host bin cost are not measured here.
- `obj_frustum` draws through the rig's own program; t145 and t147 draw through the scene's draw program (idea 167's
  cache arms did the same). Not compared.
- The Python tests in `tests/` (copied from 167) are not updated; `test_no_network.py` and `test_reported_arms.py` still
  need writing (plan section 5).

## 14. Build notes, step 5 (worker, 2026-11-19): checks, flow, tests

Built in `playground/168_scene_stored_tables/` only. Nothing timed. Tool sha256 9ec2f965... (`build-variants/x168`).

- 5a. Two new tool modes. `scene_mixed_selfcheck`: each table arm's draw calls, logged with the GL arguments they received
  (buffers, command offset, slot, bin ranges), checked against the object's own mesh and its table file read on the CPU.
  Seed S10, 32 frames, 9 meshes placed: `MIXED_CHECK differing=0 draws=376`. With `--inject-other-mesh 1`: 188 differing.
  Deviation: for t147 the check compares the bin ranges with the scalar reference built from the file's row (union of
  ranges), not the groups; the bin test may drop a whole group, so a group equality would be wrong.
  `drawn_pixels_selfcheck`: the reference draws every kept object whole into an id buffer; each arm's draw calls (same GL
  calls and arguments as the timed loop) draw into its own id buffer. Deviation: the id program and an unwelded copy of
  the mesh (one vertex per triangle corner, with the group as an attribute) replace the timed colour program, since an
  indirect multi-draw restarts gl_PrimitiveID per command. Result on S10 mix_1, 32 frames: t145 and t147 both 2.5318 %
  of reference groups hidden and 5.2084 % of reference pixels hidden; the hidden groups equal the table's own hides.
- Finding (the draw path, fixed): with the whole group count as the indirect draw's maximum, t145 covered 69 % of the
  reference pixels; with the row's own command count as the maximum (the count still read from the parameter buffer), the
  draw matches the direct draws. `DrawListMvp` takes the row count now. The stats pass of the table arms reads the row
  (the CPU list), which the mixed check ties to the GPU draw. Other tools with the same call (`Scene::DrawList` with the
  part count as maximum) were not checked.
- 5b. `scripts/run_flow.py` rewritten for five arms (source, tool, estimate, timing, score, summary). Pins: 80 sha256
  (`configs/scene_stored_tables.json`). Source and tool stages run in quick mode (`--only`); estimate, timing, score and
  summary are not run.
- 5c. Gate: one verdict per table arm (`GATE_SPEC.unit_passes`); overall PASS when one table arm passes at every size.
  Holes are not criteria (a test checks that).
- 5d. Reported arms: gated = fastest passing table arm, else t145; other arms' ratios against it; the other table arm names
  its graduated winner (145 or 147). Conditional wording: "every ... cells" when it wins all, never "only". Projection
  takes the recorded triangle counts of idea 166 for the sizes a quick run does not build.
- 5e/5f. Tests: 42 pass (`python -m pytest playground/168_scene_stored_tables -q`). Integrity static: OK.
- Not verified: the timing, score, summary and estimate stages on real data; the drawn-pixel check per size beyond S10.

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run PASS 1/2: aa_abs_error_max 0.000245, aa_halfwidth_max 0.0018, gated_arm t145, t145_med_draw_all 0.5307, t145_med_obj_frustum 0.8242, t147_med_draw_all 1.0660. Hardware record VALID. owner_decisions item 183.
