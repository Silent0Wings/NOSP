# Plan: idea 173, scene stored tables with GPU bins (step 1: measurement)

Folder: `playground/173_scene_table_gpu_bins/`. Parent: idea 168 (`winning_ideas/168_scene_stored_tables/`, read only; its
t147 arm FAILED: 62 to 99 % slower than per-object frustum culling, 77 to 84 % of the loss in the host bin test).
Pre-check: `.ignore/audit/precheck_173_scene_table_gpu_bins_2026-11-19.md` (verdict there: CANNOT TELL).
Owner's decision (2026-11-19): a variant with the bin test on the GPU, built only if it shows room.

## What it is

Two steps. Step 1 (this plan, built): the measurement tool with an ORACLE arm that gives the upper limit of the saving, and the
counts. Step 2 (not built, only if step 1 says "room for GPU bins: yes"): one GPU compute pass for all kept objects that writes
the range commands, with compaction, timed at S10, S40 and S160.

## Arms (scene mode)

Unchanged from 168: `draw_all`, `obj_frustum`, `obj_frustum_b` (A/A twin, not a method), `t145` (the stored row, the table's
merged runs), `t147` (the row plus idea 147's normal bins, host test per kept object).
New in step 1: `t147_oracle`, `real_method: false`. Its bin ranges for every frame of every path are computed by t147's own
test before the clock starts and uploaded as indirect commands; a timed frame keeps the frustum test and the keys, then binds
and issues them, one indirect multi-draw per kept object with the same call count as t147. It knows the camera path in
advance: an upper limit, not a method.

## Gate (MEASUREMENT, proposed to the owner as declared; owner_decisions items 184 (1) and 186)

No pass or fail, no winner from step 1. Per scene size (S10, S40, S160), walk-through mix, worst of seeds 1337, 2024, 7:
the oracle against t145, median at most 0.98 (at least 2 % faster) and the 95 % bootstrap upper end below 1. Every size
must pass: "room for GPU bins: yes"; else "no room: rest the variant". A run is usable when the A/A control holds at every
size (ratio within 0.25 % of 1, half-width at most 0.5 %) and every row is present; a usable run ends INCOMPLETE with the
decision in its detail. Holes (wrongly hidden groups and pixels) are reported only.

## Self-checks

Idea 168's checks, unchanged (selfcheck, scene_selfcheck, the 27 table checks, table rows and bins, the mixed-scene check
with 0 differing, the drawn-pixel check). New: `oracle_selfcheck` (S10, one walk-through path, 64 frames): per frame and kept
object, `t147_oracle`'s commands read back from its GPU buffer equal `t147`'s ranges (0 differing); the pixels both arms put on
screen are identical (0 differing).

## Counts (untimed stats pass)

Per arm and frame: draw calls, indirect commands, index ranges, triangles; for `t147`: bin tests per frame and per object (one
per kept object) and bin cone tests. These settle the pre-check's open points on command and range counts.

## Pre-check of the four failure sources

1. Model fits the data? No model. A stored table and a geometric test.
2. Data dense and good enough? The table is idea 132's answers, as in 168. Not changed here.
3. Inference format fast? No inference in the tool. No network anywhere (`tests/test_static.py`).
4. No CPU inference for GPU work, hand-off included? This is the case the owner's rule targets: the bin test is host work for a
   draw the GPU consumes. Step 1 measures the room of the GPU version; the oracle removes the host test from the clock. The GPU
   pass itself is step 2, and its cost is what the measurement must still be compared with.

## Room (from the pre-check, idea 168's full run, walk-through mix, pooled medians)

| size | t145 frame | t147 frame | best case gain over t145 (bin cost zero) | with one 6 us pass |
|---|---:|---:|---:|---:|
| S10 | 119.7 us | 244.8 us | 8.5 % | 3.4 % |
| S40 | 357.3 us | 801.1 us | 7.1 % | 5.4 % |
| S160 | 1 486.6 us | 3 545.6 us | 9.0 % | 8.6 % |

Idea 161 was rested because one 6 us pass ate its margin (its GPU saving was about 0.8 us at T100k). Here the saving is 10 to
134 us, so one pass fits, but a pass per object would not (5.8 x 6 us at S10, 74.7 x 6 us at S160).

## Status

Built: the folder (copy of 168 and renamed), the tool with the oracle arm and its self-checks, the stats counts, the flow with
the decision line, tests, pins, README. Not run: the quick run, the full run, any timing. Step 2: not started.

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run INCOMPLETE 3/3 (usable): oracle_vs_t145_median 0.8968 at S10, 0.9020 at S40, 0.9009 at S160; oracle_vs_t145_upper 0.9051 at S10, 0.9214 at S40, 0.9071 at S160. Hardware record VALID. owner_decisions item 195.
