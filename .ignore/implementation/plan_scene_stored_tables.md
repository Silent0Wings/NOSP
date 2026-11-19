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
