# Plan: structure walk time check (idea 156)

Owner item 80 (2026-11-17), todo `structure-time-check`. Written 2026-11-18. Built, not run.
Folder `playground/156_structure_walk_time_check/`, tool output `build-variants/x156/`.

## 1. What it is

A measurement. The structure-selection ideas (14, 40, 46, 65, 71, 76, 141-144; held: 128, 133, 143, the 142 re-run) gate on counted operations: composite = node tests x 1.0 + triangle tests x 1.2. Near-miss audit item 117 found the same in 46, 65 and 76: count-based gates, nothing timed. Idea 55 priced the count with one time per structure, bunny only. Idea 156 measures the real wall time of the same walk per view and per structure, and writes it beside the count.

Question: does "fewer counted operations" mean "less time"?

No network. Nothing learned. Nothing on the GPU: the walks are CPU walks in those ideas, so they are timed on the CPU.

## 2. How

- Tool `nosp_x156_walk_time` (C++, links `build/nosp_core.lib` in place, as the tool of idea 72 does).
- Structures: `StructureSelector` with the vendored exporters and the uniform grid (what `nosp_structsel` builds), plus the LBVH builder of idea 72, copied. Timed: bvh-index, tinybvh, flatbvh-sah, rtree, pca-oriented, uniform-grid, lbvh. Not timed: octree and kdtree (no counted form in the engine, never counted by those ideas), bruteforce (cost ceiling), nosp-oracle (per view, never a label).
- Units: bunny/A, bunny/B, dragon_res4/B, dragon_res3/B (configs A and B of idea 72).
- Views: the poses of idea 72 (240 x 6, seed 1337); the held-out views of interleaved and cap_holdout, thinned to 150 per fold (at most 300 per unit).
- Timed walk: `TraverseCountedTree<false>` and `TraverseCountedGrid<false>` (the counted kernels, counters compiled out), same 64 x 64 rays.
- Timing: one core pinned, high priority; 2 warm-up rounds, 15 timed rounds, shuffled order per round, samples of at least 2 ms, median per view; every sample kept in `walk_raw.csv`.
- A/A control: a deep copy of the tinybvh tree timed as one more structure.
- Hits of the timed walk must equal the counted walk's on every view.

## 3. Gate DECLARED (confirmed by the owner 2026-11-18 (multiple choice))

For every mesh x config unit: every one of the 7 structures is timed on every chosen view with the hits of the counted walk, and the A/A copy's pooled time is within 1 % of its reference.

A measurement gate: PASS means the timing is usable. It is not a win. Not model-scored. FAIL means the timing is too noisy or incomplete to read.

Open for the owner: the A/A limit (1 %), and the "has time headroom" mark in the summary (reported only: per-view fastest at least 1 % faster than the one fastest structure).

## 4. Baselines

None to beat. The noise control is the A/A copy. The one price per structure of idea 55 is printed beside the measured per-view prices.

## 5. What is counted and reported

- Per view and structure: node tests, triangle tests, composite, ns per ray (median, min, p05, p95), all samples.
- Per unit, for all views and per fold: rank agreement (Spearman) per view; share of views where the counted-best structure is the fastest; time lost by picking the counted-best (%, CI, share beyond A/A noise); best single structure by count and by time; counted per-view ceiling; measured per-view ceiling, split-half (picked on even rounds, paid on odd rounds); counted-best per view priced by measured time; ns per counted unit per structure (median, p05-p95); fitted ns per node test and per triangle test.
- Estimate line: network rows 0; measure seconds scaled from the quick run; over 2 h is INCOMPLETE.

## 6. Pre-check of the four failure sources

1. Model fits the data: no model.
2. Data dense and good enough: up to 300 views per unit over both folds, 4096 rays per view, 15 rounds; the A/A control says whether that is enough.
3. Inference format: no inference.
4. CPU inference for GPU work: none. The walk is CPU work in the ideas this serves; no hand-off.

Timing risks instead: foreign load (pinned core, high priority, shuffled rounds, A/A gate, run through `run_measured.bat`); a pick made by noise read as headroom (split-half); the grid walk is the engine's compiled instance while the tree kernel is a header template compiled into the tool, both optimised builds (said in the README).

## 7. Room to win, from the recorded runs

Nothing to win; the numbers it tests (owner_decisions item 80, the full run of idea 55):

- Per-view structure gain: about 5.7 % counted, about 0.2 % once priced with the times of idea 55.
- tinybvh fastest on 1193 of 1200 views by that priced time.
- Prices of idea 55: tinybvh 11.51 ns per counted unit, trees 11.24-12.51, uniform-grid 18.05 (57 % dearer than tinybvh).
- Floor of idea 141: uniform-grid 16.4 % worse than tinybvh on the cap.

If the measured times agree, the family has no time headroom and the time claims are dropped. If they vary per view with split-half headroom above noise, the gates are re-priced by measured time.

## 8. Status

- Tool built into `build-variants/x156/`; selfcheck passes (331 checks).
- 26 tests pass. Integrity static check OK.
- Not run: no flow run, no mesh timed. The `measure` path ran only on the tool's built-in mesh (selfcheck `--out`).

## Execution log

- 2026-11-18 (tools/runq/record_verdict.py): full run FAIL 3/4: structures_not_timed 0 at bunny_A, 0 at bunny_B, 0 at dragon_res4_B, 0 at dragon_res3_B; views_missing 0 at bunny_A, 0 at bunny_B, 0 at dragon_res4_B, 0 at dragon_res3_B; hit_mismatch 0 at bunny_A, 0 at bunny_B, 0 at dragon_res4_B, 0 at dragon_res3_B; aa_abs_error 0.0008413 at bunny_A, 0.0004505 at bunny_B, 0.0003515 at dragon_res4_B, 0.0195 at dragon_res3_B. Hardware record VALID. owner_decisions item 131.
