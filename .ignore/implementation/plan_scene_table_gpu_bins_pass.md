# Plan: idea 174, scene stored table with GPU bins, one compute pass per frame (tool only)

Folder: `playground/174_scene_table_gpu_bins_pass/` (copy of idea 173, read only there). Tool: `nosp_x174_scene_table_gpu_bins_pass`,
built into `build-variants/x174/`. Outputs: `playground/_output/174_scene_table_gpu_bins_pass/`.
Parent: idea 173 (step 1 measurement: room for GPU bins, decision "yes"; its oracle `t147_oracle` is an upper limit, not a method).
Scope now: the tool only (no flow, no timed run). Build status is in the section "Status" at the end of this file.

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

None. The tool only; any timing is a later step with the standard gate (owner's rule).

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

Not done: no timing claim of any kind (no benchmark, quick or full run, no flow). The flow (run_flow.py, configs, README, tests)
still describes idea 173; it is not updated (flow later). The pass's cost is unmeasured. Its size (about 23,500 commands per frame at S10)
is a count only: whether it wins is for the timed step to decide.
