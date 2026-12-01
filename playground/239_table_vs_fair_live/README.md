# 239_table_vs_fair_live

Owner request 2026-11-30: idea 145's headline is "the table against the LIVE GPU culls". Its live baseline waits on an
occlusion query per cluster inside the same frame. A fairer live baseline uses the PREVIOUS view's query results and one
multi-draw. This idea re-times idea 145's headline against that fair baseline. It is a measurement, not a contest.

- **Ours (`table`):** idea 145's deciding table arm, seed 1337 on all three meshes (the worst stored seed of idea 145 on
  each mesh), drawn as merged ranges of one buffer with one multi-draw, plus its recorded lookup time.
- **Baseline (`live`, `live16`):** idea 145's two live cullers, unchanged (one query per group, one per 16 groups).
- **Fair baseline (`live_prev`):** a mask arm of idea 145's tool. Row k is the set of groups the live culler (per group)
  found visible on view k-1, which is exactly the depth pre-pass that culler draws on view k. Row 0 uses its own row,
  which is the set of view 0. No decision time is added (the live cullers get none either).
- **Holes:** groups visible on view k that view k-1 did not find visible. Reported only, never a criterion.
- Frame cost = max(GPU, CPU) per draw, as idea 145. Hardware back-face culling as idea 145. Warmup 5, repeats 20,
  512 draws (16 for the live arms), order seed 20261450, the 108 held-out far cap views of each mesh, all as idea 145.

Nothing of idea 145 is edited or re-run. Its tool (`build-variants\x145\bin\nosp_x145_table_vs_live.exe`, pinned), its
scripts (imported), its stored full-run outputs (read, pinned by sha256 in `configs/table_vs_live_fair.json`) are the
inputs. The only new files are in this folder.

## Files that were relied on (read, not edited)

- `playground/145_table_vs_live_occlusion/cpp/src/nosp_x145_table_vs_live.cpp`, header comment: arm kinds. `mask:PATH` is
  a (views x G) uint8 file, 1 = draw the group, one byte per row x group, row-major; the row index is the position in the
  `--view-rows` file (`ParseMaskBytes`, `ReadMaskFile`). `live` writes `PREFIX_visible_NAME.bin` (views x G uint8,
  1 = visible), row r = the view at position r of the view-rows file, written after the view's last round (`visibleBin`,
  around the "live arms' results" comment). Skipped views (a mask arm empty) are not updated, and are listed in
  `skipped_rows`.
- `playground/145_table_vs_live_occlusion/scripts/run_flow.py`: the table mask is `03_masks/<mesh>/table_seed<S>.bin`
  (a keep file, 1 = draw; written by `masks_stage`), the deciding arm is `table_seed<S>`, and the tool's arguments
  (`timing_stage`).
- `playground/145_table_vs_live_occlusion/scripts/table_live_core.py`: arm names, `frame_cost`, `faster_live`, `pct_faster`.
- `playground/_output/145_table_vs_live_occlusion/full/`: `04_timing/<mesh>/run_visible_live.bin` is 158112 bytes =
  108 x 1464 for T100k_1 (T250k_1 and T500k_1 have 3315 and 6318 groups), `view_rows.txt` lists 108 views (same content
  for the three meshes), `05_score/scores.json` gives idea 145's worst-seed gate ratio per mesh (0.0127 and so on).
- Winner 145's catalog line in `doc/ideas/catalog.json` (read): PASS 2026-11-17, median ratio against the faster live
  culler 0.0105 / 0.0102 / 0.0097 per size tier (tiers of three meshes each; this idea reports per mesh, so the
  numbers are compared per mesh, not against those tier medians).

Deciding seed: idea 145's `scores.json` `mean_frame_ns` gives table_seed1337 as the worst seed on all three meshes
(12450 / 25020 / 45510 ns against 12408 / 24811 / 45433 and 12021 / 24501 / 42224 ns), so it is the one that gate
would pick.

## Stages

| stage | device | estimate | timeout | what it does |
|---|---|---:|---:|---|
| `source` | cpu | 90 s | 180 s | pins; idea 145's source stage (ideas 101, 132, 100 read, not re-run); power plan recorded |
| `masks` | cpu | 20 s | 60 s | `live_visible`, `live_prev` (row k = visible[k-1]), `table` cut to the run's views; uint8, 1 = draw |
| `holes` | cpu | 10 s | 30 s | holes per view of live_prev, reported only |
| `timing` | gpu | 1620 s | 2700 s | idea 145's tool at its pin (`--self-check`), arms `live`, `live16`, `live_prev`, `table` plus the tool's `full`, `full_b`; all views |
| `summary` | cpu | 30 s | 60 s | per mesh ratios with 95 % ranges, A/A control, time by part, `gate_summary.md`, the gate |

Total estimate 1770 s (about 30 min). The timing estimate is about 27 min by idea 145's stored draw times (see
`total_estimate_basis` in the config): its two live arms are the baseline and cost most of the time. The 20 min
target is not reached without cutting warmup, repeats or draws, which the brief fixes. Timing's timeout is the 45 min
hard ceiling (2700 s): twice the estimate would be 3240 s.

## Gate

PASS when the validity lines hold for every mesh: the pooled A/A control (full_b over full) within 0.25 % of 1 with a
bootstrap CI half-width of at most 0.5 % (idea 145's limits, not 1.5 %), the pins hold, every stage ran. The ratios
are the measurement and are never gated. Summary order: per mesh, the table against the faster live culler (idea 145's
headline, reproduced), the table against live_prev (the fair headline), with 95 % ranges, then the holes of live_prev,
then the time by part.

## Run

    run_all.bat --quick     one mesh, one seed, 12 views, 3 rounds: wiring only
    run_all.bat             the full run (three meshes, 108 views)
    run_all.bat --list      the stages

Tests: `tests/test_fair_live.py` (rules, config pins and estimates, no em dash, no banned word). They do not touch the GPU.

## Not done in this worker run

No command was run: no python, tests, build, tool or run_all. The code is written and read, not executed. The
integrity check, the idea card in `README.md` (generated by `tools/docs/build_ideas_docs.py`), and a catalog entry in
`doc/ideas/catalog.json` are not made here.
