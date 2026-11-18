# Idea 159 - part level of detail as a table (a variant of idea 154)

**Abstract:** Idea 154 picks a level of detail per mesh part (0 full, 1 about 50 %, 2 about 20 %, 3 dropped) with a live
network on the GPU, and its live network was 7 times slower than the plain distance rule (decision 170 us against 3.6 us,
quick run on T100k_1). This variant takes the answers from a table instead: 36 directions x 3 distance bands = 108 rows per
mesh, one level per part in each row, built ahead of time. A frame looks up its row on the CPU (timed, inside the frame)
and binds the row's word offset; the GPU select pass and one indirect multi-draw do the rest. Each row keeps the finest
level any label pose of that row asks for, and a part that any label pose sees is never dropped (at most level 2). The
label poses cover the whole sphere, the top cap included, and never come within 6 degrees of a held-out view.

**Current status:** Built and self-checked 2026-11-18. No flow run. No number below is a result. The gate is PROPOSED and NOT
declared: the flow ends INCOMPLETE "gate not declared" after its report.

**Network at run time: none.** No network runs at build time or at run time. The labels are the tool's exact error tables
on the GPU; the merge into the table is numpy on the CPU; the run-time lookup is a 36-direction scan on the CPU, timed inside
the frame. There is no ONNX Runtime call, no inference and no CPU network work (`cpu_network_work` is empty in the config).

## What it asks

Can a per-part level of detail chosen from a precomputed table draw a frame faster than the per-part distance rule, and
faster than the whole mesh, while every view keeps 40 dB PSNR against the full render, with the lookup and every other
cost inside the timed frame?

## What is copied from where

| from | what | how |
|---|---|---|
| idea 154 (`playground/154_part_lod_margin_gpu/`) | the margin labels (`labels_margin`), the distance rule and its fit, the hole and level shares, the PSNR floor charge, the best-case findings, the percentiles, the quick-run scaling, the pose CSV writer; the tool's labels mode, its draw CSV layout, its GL helpers, its geometry and scene code, its frame timer | copied by AST (`scripts/table_core.py`, the pure helpers) and by line ranges (`cpp/src/nosp_x159_part_lod_table.cpp`); the network code left out |
| winner 145 (`winning_ideas/145_table_vs_live_occlusion/`, read and copy only) | the table pattern: a keyed cube/direction-band bucket, the frame cost rule `max(GPU, CPU) + decision`, the 55 ns lookup measured there | the pattern only; the lookup is written again in `cpp/src/x159_table.hpp` |
| idea 147 | the table gate declared not model-scored (`model_scored=False`) and the sum of the parts reported next to the gated time | pattern |
| ideas 87, 92, 93, 95, 96 (read through idea 96's flow, by path) | the shared pipeline pieces: the GPU CSV checks, the pooled ratio and CI, the mesh source, the tier list | loaded by path, not edited |

## Where and when anything is computed

| when | where | what |
|---|---|---|
| build time, labels | GPU (the tool, `--mode labels`) | six renders per pose: the error of each part at levels 1, 2 and 3, and its cover |
| build time, table | CPU (numpy) | the merge: the finest level per row, the never-drop rule, empty rows filled from the nearest filled row |
| run time, every frame, timed | CPU, then GPU | the lookup of the camera's row (CPU, timed in the frame); one uniform (the row's word offset); the select pass and the indirect multi-draw on the GPU. The table is uploaded once, packed |
| checks | CPU and GPU, untimed | the tool's table row must equal the numpy lookup on every view; the levels the GPU drew must equal the table row on the CPU (the tool's check); the GPU's distance rule against numpy |

## The table

- Key: 36 directions (a fixed Fibonacci lattice over the whole sphere, unit vectors from the rig centre) x 3 distance
  bands. The band edges are the one-third and two-third quantiles of the label poses' distances (the held-out views are not
  used to build anything).
- Row content, per part: the finest level of the row's label poses (min); then the never-drop rule: a part visible in any
  label pose is at most level 2 in every row.
- Empty rows: copied from the nearest filled row (direction first, then band), counted in the report.
- Label poses: the training poses of idea 95, plus per seed a lattice over the whole sphere (the top cap included), kept
  when at least 6 degrees from every held-out direction. The "seed" is the phase of that lattice; there is no network.

## Gate (PROPOSED, NOT declared)

Standard gate shape (owner, 2026-11-18): per size tier, worst of 3 seeds, the table's frame time below the distance rule's,
the 95 % CI upper end below 1, and below the whole mesh drawn in one call. A view under 40 dB PSNR is charged the whole
mesh's time. Holes are reported only. The exact sentence is `table_core.GATE`; the status is in
`configs/part_lod_table.json` (`gate.declared` is false). The owner declares it; the flow does not.

## Arms

full, full_b (the A/A control), the distance rule (on the GPU, no lookup), one table arm per seed (the lookup inside the
frame), and the best case (the labels of the held-out views themselves, given per view: an oracle, not a method). The best
case is measured first (stage `best_case`): if it is not faster than the distance rule, or more than 10 % of its views are
under 40 dB, a full run stops with FAIL.

## Time

Frame time per view = max(GPU time per draw, CPU time per draw without the lookup) + the lookup per frame (the lookup
corrected by one clock pair, calibrated at start). The sum of the parts (GPU + CPU without the lookup + lookup) is reported
next to it. Lookup p50 / p95 / p99 are reported over views (the per-view median of the per-frame lookup), not per frame.

## Stages

| stage | what it does |
|---|---|
| `source` | pins; idea 96's and idea 95's recorded runs, read |
| `tool` | the tool at its pin, `--self-check`, `--gpu-check` |
| `poses` | per mesh and seed: the label poses over the whole sphere (CSV) |
| `estimate` | quick: planned seconds, printed before the run; full: the quick run's seconds scaled, else the full run stops; over 3 h it is BLOCKED and says so |
| `labels` | the tool's tables on the training, cap and label poses; margin labels; the distance rule; the best-case levels; the label set of each seed |
| `table` | the table per seed and its index file; coverage and never-drop counts |
| `best_case` | the first measurement; no room is FAIL in a full run |
| `draw` | the timed draw: table arms, distance rule, best case; the rows and levels checked |
| `score` | per tier: frame time with the floor, A/A, pooled worst-seed medians, CI; sums, lookup, holes and PSNR reported |
| `summary` | `gate_summary.md`, then INCOMPLETE "gate not declared" until the owner declares the gate |

## Files

- `scripts/table_core.py` - the pure rules: the lookup in numpy, the band edges, the label poses, the merge, the index file,
  the frame cost, the estimate, and the copied helpers of idea 154.
- `scripts/run_flow.py` - the flow on the shared pipeline.
- `configs/part_lod_table.json` - settings, pins (`.ignore/context/tools/pin_config.py`), `gate.declared` false.
- `cpp/src/nosp_x159_part_lod_table.cpp` - the tool. `cpp/src/x159_table.hpp` - the index, packing, lookup and rule (CPU).
- `cpp/shaders/select.comp` (the select pass; the word offset), `draw.vert`, `draw.frag`.
- `cpp/build_tool.bat`, `cpp/CMakeLists.txt` - build into `build-variants/x159`.
- `tests/test_part_lod_table.py` - 21 unit tests.

## Run

    playground\159_part_lod_table\cpp\build_tool.bat
    playground\159_part_lod_table\run_all.bat --quick
    playground\159_part_lod_table\run_all.bat

## Known limits

- Nothing is measured yet. The planned seconds in the quick run are planning rates, not measurements.
- The label poses' top-cap coverage depends on the guard angle; the held-out views sit at height above 0.72 (pre-check).
- The table is a function of the label poses. A view whose region had no label pose uses the nearest row (counted).
- Holes (a visible part dropped) are possible for parts no label pose saw; they are counted and reported, never pass / fail.
- The lookup's clock reads are part of its measured time; the correction uses one calibrated clock pair.
