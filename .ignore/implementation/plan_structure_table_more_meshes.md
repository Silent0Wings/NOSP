# Plan: idea 65's structure table on more meshes, sized by the data, lookup counted (idea 143)

**Plan Status:** CODED, NOT RUN, 2026-11-16 (owner request). Gate: owner proposal accepted, item 64 (owner_decisions, 2026-11-16): the headroom-aware gate over 9 meshes decides; idea 65's criterion is a reported original gate reading. Folder: `playground/143_structure_table_more_meshes/`.

## 1. Goal

Idea 65 (direction table that picks one prebuilt structure per view) ended FAIL 2/6: 5 % and 14 % cheaper than the best single structure on the bunny, ties on the two dragons, 3 meshes only. The owner's finding (2026-11-16): test on more meshes, size the table by the data, measure the per-view ceiling first so a mesh with nothing to win is reported and not failed silently, time and count an O(1) lookup, and fall back to the best single structure for empty cells.

## 2. Lineage

A variant of idea 65. It is not a root. It reads idea 72's recorded panel (poses and per-view costs of 9 meshes) and calls idea 141's `scripts/decision_timing.py` and its tool `nosp_x141_decision_timing` by path. It also loads idea 46's `selector_core.py` (pose reader, folds) and idea 56's `classifier_core.py` (bootstrap). No other idea's folder is edited.

## 3. Gate

Gate: owner proposal accepted, item 64 (owner_decisions, 2026-11-16). In `configs/table.json`, `GATE` and `GATE_SPEC`:

> for every mesh (the 9 measured meshes of idea 72's panel) and every split (interleaved, cap_holdout): pooled table cost / pooled best-single-structure cost on the held-out views <= 0.97 where the unit has headroom on seen directions (interleaved, per-view ceiling on the training views <= 0.97), and <= 1.0 (do no harm) for a unit with no headroom and for every cap_holdout unit

`GateSpec`: every mesh x split, 18 units, one criterion `excess_vs_limit <= 0`. `excess_vs_limit` is the unit's table / best single minus the unit's own limit; a NaN ratio stays NaN and fails. Baseline: the best single structure of the same training views; 95 % bootstrap CI over whole directions reported (10000 resamples, seed 20261108, as idea 65).

Per-unit limit (`table_sizing_core.gate_reading`, limits in the config under `gate_proposal`):

| Unit | Kind | Limit |
|---|---|---:|
| interleaved, per-view ceiling on the training views <= 0.97 | `gain` | 0.97 |
| interleaved, marked `no_headroom` | `do_no_harm` | 1.0 |
| every cap_holdout unit | `do_no_harm` | 1.0 |

The headroom mark reads training views only, so no held-out cost picks a unit's limit. A key with no training view answers with the best single structure, so the cap_holdout ratio is exactly 1.0 when the fallback is correct, and that now passes.

**Original gate reading (reported, not the verdict).** Idea 65's declared criterion (owner_decisions round 10) over the same 18 units, kept in the config as `original_gate`:

> for every mesh (the 9 measured meshes of idea 72's panel) and every split (interleaved, cap_holdout): pooled table cost / pooled best-single-structure cost on the held-out views <= 0.97

The summary prints it as "original gate reading (idea 65's criterion, not the verdict)" with its would-be pass count. It never decides.

## 4. Design

| Requirement | How it is met |
|---|---|
| More meshes | idea 72's 9 measured meshes, read from `playground/_output/72_baseline_panel/full/02_measure/<mesh>/{poses.csv,costs.npz}`; `rungholt` listed as not measured (idea 72 skipped it). Nothing is re-measured. |
| Ceiling first | stage `headroom`, before any table: per-view ceiling / best single on the training views (marks `no_headroom` above 0.97) and on the held-out views (reported). Own table in the summary. |
| Table sized by the data | `choose_size`: candidates 1/2/3/4/6/8 cells per side x 1/2/3/6 distance bands; the most keys with the 10th percentile of training views per non-empty key >= 12 and at most 25 % of keys empty; tie: fewer bands. Positions only, no cost read. `rule_met` False is reported when no candidate passes. |
| Fallback | a key with fewer than 12 training views has no answer (`-1`); its views take the best single structure. Shares of views per path (table, best single) reported per unit. |
| O(1) lookup, timed and counted | table written in idea 141's format; idea 141's tool times arms `table` and `single` (native, steady clock, median ns per view); parity check against the Python lookup on the same float32 poses; counted ratio (walk + lookup) / (best single's walk + constant) on the bunny from idea 55's recorded ms per composite unit. |
| Batch | every score is one vectorised numpy call over all views; no per-view Python loop. |
| Gate | owner proposal accepted, item 64: per-unit limits (section 3); idea 65's criterion printed as the original gate reading. |

Reported arms: the same size with idea 65's nearest-cell fill; idea 65's fixed 96-cell table.

Cost rule: a member that is not finite and positive on a view is charged that view's default SAH cost (idea 71's rule); the count is reported per mesh.

No network is on this idea's path, so there is no ONNX session, thread count or quantisation to choose.

Limits, stated in the summary: idea 72 has 240 directions per mesh (idea 65 had 1000), so tables are smaller; time per unit exists for the bunny only; `default-sah` is priced as `flatbvh-sah`, and a unit that picks `lbvh` (no recorded price) reports the counted ratio as not available; memory and builds of the structures are not counted.

## 5. Stages

`inputs` -> `headroom` -> `score` -> `timing` -> `summary`. `timing` raises INCOMPLETE when the tool is not built. Quick mode: the first 3 meshes and 200 resamples, wiring only.

## 6. Expected effect on the counted ratio

The lookup is two divisions, two floors and one array read, so tens of nanoseconds per view, against a walk of several hundred microseconds per view on the bunny (idea 55's prices). The lookup's share of the time should be far below 0.1 %, so the counted ratio should equal the walk ratio to four digits. The walk ratio itself is the open question: idea 65's time-priced reading on the bunny was 1.18 (interleaved) and 0.55 (cap_holdout) because the uniform grid costs more time per counted unit. This is a reasoned expectation, not a measurement.

## 7. Main session to-do before a run

1. Gate: done (owner proposal accepted, item 64, 2026-11-16).
2. Build idea 141's tool (`playground/141_selection_calibrated_fallback/cpp/build_tool.bat`) and run its `--self-check`.
3. Fill the pins in `configs/table.json`: `panel_scores_sha256`, `decision_timing_sha256`, `tool_sha256` (filled by the main session, 2026-11-16; re-pin if a pinned file changes).
4. Catalog entry (one-line description starting "Idea 65's ..."), lineage graph, todo, owner_decisions.
5. `run_all.bat --quick`, then the full run (minutes: recorded costs only, plus 18 short tool calls).

## 8. Execution log

- 2026-11-16, owner request: planned and coded in one round. Files: README, `configs/table.json`, `scripts/table_sizing_core.py`, `scripts/run_flow.py`, `tests/test_table_sizing.py`, `run_all.bat`. 40 pure tests pass. Nothing built, nothing run, pins empty.
- 2026-11-16, owner decision (owner_decisions item 64): gate: owner proposal accepted, item 64. `GATE`, `GATE_SPEC` (criterion `excess_vs_limit <= 0`) and the decision rows now use the proposal's per-unit limits; idea 65's criterion moved to `original_gate` and is printed as the original gate reading. Files changed: `configs/table.json` (pins untouched), `scripts/table_sizing_core.py`, `scripts/run_flow.py`, `tests/test_table_sizing.py`, `README.md`, `run_all.bat`, this plan. 45 pure tests pass. Nothing built, nothing run.
