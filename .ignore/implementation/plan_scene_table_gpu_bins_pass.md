# Plan: idea 174, scene stored table with GPU bins, one compute pass per frame (tool only)

Folder: `playground/174_scene_table_gpu_bins_pass/` (copy of idea 173, read only there). Tool: `nosp_x174_scene_table_gpu_bins_pass`,
built into `build-variants/x174/`. Outputs: `playground/_output/174_scene_table_gpu_bins_pass/`.
Parent: idea 173 (step 1 measurement: room for GPU bins, decision "yes"; its oracle `t147_oracle` is an upper limit, not a method).
Scope now: the tool, the flow, the tests, the pins and the README, all untimed (no timed run yet). Status is in the section "Status" at the end of this file.

## Step 1 (done): copy and build

Idea 173's folder copied, renamed (`nosp_x174_scene_table_gpu_bins_pass`, `x174`), built. All inherited checks pass unchanged:
selfcheck, scene_selfcheck, the 27 table checks (`playground/_output/174_scene_table_gpu_bins_pass/step1/table_checks.json`),
table_rows_selfcheck (0 differing), table_bins_selfcheck (0 differing), scene_mixed_selfcheck (MIXED_CHECK differing=0),
drawn_pixels_selfcheck (S10, 32 frames), oracle_selfcheck (ORACLE_CHECK differing_ranges=0 differing_pixels=0).

## Step 2: design (chosen before coding)

Chosen: a variant of (A). Per frame, ONE compute dispatch decides every (kept object, row entry), where a row entry is one bin
or one always-drawn tail of one kept group of the object's stored row (a fixed list per mesh and row, built once before the
clock). The dispatch writes a DrawElementsIndirect command (count, 1, first, 0, 0) into a per-frame command buffer with one fixed
region per kept object. Each kept object then issues one `glMultiDrawElementsIndirect` over its own region (its row's entries,
zero counts included); no compaction, no atomic counter, no `MultiDrawElementsIndirectCount` (the window is GL 4.3).

Why not the pre-built shared command list of (A) as written: two objects with the same mesh and key share a row, but their eyes
differ, so their counts differ. A shared list would be overwritten. Each object therefore gets its own region, and the pass
writes all five words of each command (first and count from the row entry, count made 0 when the bin is not visible).

Per-frame inputs (host, untimed up to the upload): for each kept object, one record of 32 bytes: the object-frame eye (float3),
the first row entry of its (mesh, key), the entry count, and the region's first command. One `glBufferSubData` of these records
per frame (the only per-frame upload). Bin cones and group cones are uploaded once (all meshes, one buffer, global indices in the
row entries); the entries are uploaded once too. No per-mesh binding is needed inside the pass, so each entry carries the cone
indices of its own mesh; an object whose record points at another mesh's entries is the fault the check must catch.

Visibility rule (the same as idea 147's BuildBinRanges, which the walk emits in this order): for a kept group g, its bins in
order, then its tail. A bin is visible when the group class (ConeSide of the group cone) is front, or it is mixed and the group has
one bin, or it is mixed and ConeSide of the bin is not back. The tail is always visible (open and degenerate triangles). Entries
of a row are in group order, bins then tail, so the drawn triangle order equals t147's: the pixels must match exactly.

Dispatch size: one invocation per entry of every kept object's row, 64 per group. The entries of a kept row are all bins and tails
of its kept groups (more than the surviving ranges of t147). Measured counts come from the smoke (S10) and are reported in the
Status; S40 and S160 are scaled from S10 by the kept objects (5.45, 17.77 and 72.25 kept per frame, from idea 173).
Expected cost per frame: the compute pass (one dispatch, about (entries) x 40 bytes of traffic), one memory barrier (shader storage
and command), and one multi-draw per kept object. No read-back in the timed path; the self-checks read back untimed, after the frame.

Host work per frame (in the timed decide): the frustum test and keys as t145/t147 (unchanged), and the record of each kept object.
The bin test of t147 is gone from the host.

## Gate

Declared by the owner's scene-test answers (owner_decisions items 159 (o), 184 (1), 186, 196); written into the flow and its
config as the sentence "Every scene size passes ...". Arm `t147_gpu` passes when, at 10, 40 and 160 objects, on the walk-through
mix, its whole frame time (every cost inside) is below `obj_frustum` AND below `draw_all`: median below 1 and 95 % bootstrap
upper end below 1 against each, worst of seeds 1337, 2024, 7. One verdict unit per scene size; PASS needs all three. A/A twin
within 0.25 % of 1, half-width at most 0.5 %, else INCOMPLETE. RTX 3080 required, else ERROR. Holes reported only.

Reported beside it: `t145` (winner 168's method, a sibling winner), `t147` (host bins), `t147_oracle` (upper limit, not a
method), and the "worth it" cells of `t147_gpu` against `t145`, `t147` and `t147_oracle` per size.

## Status

build_174_tool: BUILT

Step 1 (copy, rename, build, inherited checks): built, all pass unchanged. Re-run after step 3 on the final build: selfcheck 0,
scene_selfcheck 0, 27 tables all zero, table_rows 0 differing, table_bins 0 differing, MIXED_CHECK differing=0 (arms t145, t147,
t147_gpu), drawn pixels: t147_gpu hidden groups and pixels equal t147 (S10, 32 frames), ORACLE_CHECK 0 and 0.

Step 3 (arm t147_gpu, scene mode): built. Timed loop: DecideGpuBinFrame (frustum, keys, records) then SubmitGpuBinFrame (one
record upload, one dispatch, one barrier, one indirect multi-draw per kept object). Cones, entries and buffers are built before
the clock (BuildGpuBinStore). No read-back in the timed path. Arms draw_all, obj_frustum, obj_frustum_b, t145, t147, t147_oracle
are unchanged.

Step 4 (checks), S10, walk-through mix_1, 64 frames (final build), tool `--mode gpu_bins_selfcheck`:
GPUBINS_CHECK differing_bins=0 boundary_bins=0 differing_pixels=0 raw_differing_entries=0 entries_checked=1563800 objects_checked=380 frames=64 cone_fault=0
Same check on mix_2 (entries 1629938, objects 385) and slow_5 (entries 673296, objects 128): 0 / 0 / 0.
Teeth (inject-cone-mesh 1: every object's record takes mesh 0's cones, a fault the pass cannot see): GPUBINS_CHECK differing_bins=412045 boundary_bins=136 differing_pixels=774605;
mixed-scene teeth: MIXED_CHECK differing=188. Restored (flag off): 0 and 0.

Step 5 (stats, smoke): S10, mix_1, 8 frames, 1 repeat, all seven arms wrote rows (timed rows and stats). Untimed stats per frame
(5.5 kept objects): commands touched by the pass 23,534; commands with non-zero count 18,488 (per entry; t147 merges adjacent
runs, so its index ranges are 2,076); draw calls 5.5 for t147, t147_gpu, t147_oracle. Triangles per frame: t147 797,644,
t147_gpu 797,644, t147_oracle 797,644 (equal). Entries per kept object about 4,280 at S10.
Estimate, not measured: the pass touches about 76,000 commands per frame at S40 (17.77 kept objects) and about 309,000 at
S160 (72.25 kept objects), scaled from S10 by the kept objects.

Tool sha256: b37af30d8aaff40a162310e5e12ac977a16254f919e4594084cf0bc9e6625e76 (`build-variants/x174/bin/nosp_x174_scene_table_gpu_bins_pass.exe`, build 3).
Scene-mode command line: `nosp_x174_scene_table_gpu_bins_pass.exe --mode scene --scene <S10.scene.txt> --path <S10.mix_1.path.txt> --meshes <meshes_seed1337.txt> --arms draw_all,obj_frustum,obj_frustum_b,t145,t147,t147_oracle,t147_gpu --frames N --warmup W --repeats R --order-seed 1337 --out <csv> --stats-out <csv>`
(inputs copied untimed from idea 173's recorded run folder: `playground/_output/174_scene_table_gpu_bins_pass/inputs/`).

Step 6 (flow, tests, pins, README; build status): done. The flow (`scripts/run_flow.py`, `flow_math.py`) gates t147_gpu per scene
size (the gate above); the tool stage runs every self-check including `gpu_bins_selfcheck` (64 frames) and the mixed check with
t147_gpu; the score stage has the gate cells, worth-it cells, A/A, conditional and pixel rows; the summary has the gate table, the
"Is the GPU bin test worth it?" section with one sentence per size, per path set and size every arm's frame time, frustum kept,
triangles, commands touched and drawn; `reported_arms.json` names the gated arm, `t145` as winner 168's sibling and `t147` as winner
147's. Frames per timed sample: S10 128, S40 64, S160 32. Config pins refreshed (81 pins; four build and table-export files had
changed since their earlier pin and were re-pinned to the committed files). 56 tests pass; integrity static OK.

Untimed runs (quick mode, S10, mix_1 seed 1337): source stage OK (one object count of 10 objects, 2,258,561 triangles); tool stage
OK: `MIXED_CHECK differing=0 draws=564 not_drawn=0 frames=32 meshes=9 objects=10 arms=t145,t147,t147_gpu`;
`GPUBINS_CHECK differing_bins=0 boundary_bins=0 differing_pixels=0 raw_differing_entries=0 entries_checked=1563800 objects_checked=380
frames=64`; `ORACLE_CHECK differing_ranges=0 differing_pixels=0 frames=64`. No timing stage, no quick or full run, no summary.

Tool hash: the built exe on disk is `d8eeb4efc4d9ab2fb3bdf46f0febd3a24053a86325f190c563264a7ae6827222`, built 2026-11-19 23:49:43
from the committed source (commit 4432d2a8, source sha256 361c120d...). The hash in the step 5 note above (b37af30d...) no longer
matches the file on disk; the flow pins d8eeb4ef. The C++ source still has comments that say "idea 173"; it was not edited (an edit
would need a rebuild, the self-checks and a re-pin).

Not done: no timing claim of any kind (no benchmark, no quick or full run, no summary). The pass's cost is unmeasured. Its size
(about 23,500 commands per frame at S10) is a count only: whether it wins is for the timed step to decide.

## Execution log

- 2026-11-20 (tools/runq/record_verdict.py): full run PASS 3/3: aa_abs_error_max 0.0021, aa_halfwidth_max 0.0032, gate_units_passed 3, gpu_vs_draw_all_median_S10 0.5857, gpu_vs_obj_frustum_median_S10 0.8995, gpu_vs_draw_all_median_S40 0.4252. Hardware record VALID. owner_decisions item 202.
