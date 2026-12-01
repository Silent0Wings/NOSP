# Idea 210: denser stored views (a variant of winner 81)

**Status: BUILT, NOT RUN.** The folder, the flow, the tests and the config are written. No run, no test and no build was made here (the worker rules forbid them). Nothing is recorded as a result. The main session runs the flow after the pins are checked.

## Idea

Winner 81 (`winning_ideas/81_root_bvh_time_wider`) picks a split plane per view with idea 75's kNN on a store of stored views. Idea 208 measured that storing views about 10 degrees apart lifts the table's gain over the default SAH on the claim mesh from 6.9 % to 18.4 %, with no change of method. This variant re-times winner 81's gate with the denser store, and reports the store's size and build cost. A second arm uses idea 207's random forest as the picker at that density.

There is no new method, no new view collection, and no edit to any other idea folder.

## Gate (fixed before any run)

Variant gate, faster or equal: for every mesh of winner 81's gate that idea 208 stored a denser view set for (three of its 26 meshes), on the held-out test views of idea 208: the denser-table arm's pooled median time ratio against winner 81's arm is at most 1.015, and the upper end of its 95 % bootstrap range over whole test directions is at most 1.015. Each arm's time counts its pick or lookup time inside the timed number. The forest arm is judged with the same function and reported. The A/A pair (two copies of the default SAH tree, `sah_b` over `sah`) is checked as validity. Store size and store build time are measured and stated, not criteria.

Written in `configs/denser.json` (`gate`) and `scripts/arm_core.py` (`GATE`). The GateSpec is in `scripts/run_flow.py`.

## Arms

| arm | picks | timed as |
|---|---|---|
| `w81` | idea 75's kNN, frozen parameters, level-13 store (= idea 208's `knn75_13`) | winner 81's arm: tool median plus lookup time |
| `sah` | the default SAH tree (tree -2) | reference only: reported ratios are against it |
| `sah_b` | the same SAH tree traced again (tree -2) | the A/A pair: `sah_b` over `sah` is checked as validity (half-width at most 0.5 %, ratio within 0.25 % of 1) |
| `plain` | plain bvh-index (tree -1) | reported against `sah` only, never gated; it gives the order rule a third arm that can sit between the picks |
| `w81` | idea 75's kNN, frozen parameters, level-13 store (`knn75_13`) | winner 81's arm: tool median plus lookup time |
| `dense` | idea 208's refit kNN on all rows, gap 9 (`knn_refit_all_9`) | the denser table: tool median plus lookup time (gated against `w81`) |
| `forest` | idea 207's random forest, gap 9, seed 1337 (`fresh_s1337`) | the forest: tool median plus CPU predict time (reported against `w81`) |

This follows idea 77's and idea 80's convention: the SAH arms share one tree (-2), and the tool's order rule keeps any two arms of one tree apart. Each view has six arms in the arms file. The reported ratios of `plain`, `w81`, `dense` and `forest` each against `sah` appear in the summary beside the deciding ratios, and do not decide the gate.

Why six arms. The first quick run failed in the time stage with four arms: winner 81's arm, its A/A twin and the two picks can all sit on one tree, and the tool then has no valid order. The five-arm set (SAH pair plus three picks) removed the twin, but the tool also forbids the first arm of a round from sharing a tree with the last arm of the previous round. With three equal picks and two SAH arms, the only valid orders are A S A S A, which start and end with A, so the rounds cannot chain. The `plain` arm (tree -1) adds a third fixed tree, so orders such as S A P A S A exist and chain.

Rejected picks (a note, not in the code). The tool traces a rejected pick as plain bvh-index. Its order rule uses the raw plane number, so it does not see that a rejected pick shares the plain tree. If two or three arms are rejected on the same view, they share the plain tree in fact but not in the rule. The flow's rejected-plane check compares the tool's flags with the stored costs; it does not check the order against the traced tree. The tool's header check (`adjacent_same_tree` equal to 0) is the only guard on that case.

Each arm's per-view time is the tool's median traversal time for the view plus the arm's pick time per view (the same value for every view of the arm, measured in its own stage). The ratios are of pooled medians over the 216 test views, with the bootstrap over the 36 test directions (2000 resamples, seed 20261211).

## Scope decision (the blocker)

Winner 81's gate covers 26 meshes. Idea 208 stored denser views for nine meshes. Only three meshes are in both: `high_depth_complexity`, `curved_torus` and `suzane_lvl_1`. Building a denser store for the other 23 meshes would be a new collection, which the brief rules out. So the gate covers the three shared meshes. Idea 208's other six meshes (`elongated_diagonal`, `ellipsoid_cluster`, `bunny`, `dragon_res3`, `dragon_res4`, `crytek_sponza`) are not timed. If the owner wants them gated too, they can be added to `gate_meshes` with the same pins: the run then takes about 9 more minutes and the gate's unit count changes to nine.

## Stages and estimates

Pins, build, inputs, pick_time, forest_time, time, score, summary. Timed stages: pick_time, forest_time, time.

| stage | what it does | estimate | timeout (2 x estimate) |
|---|---|---:|---:|
| pins | sha256 of the tool, the timing and header code of ideas 77 and 80, idea 208's flow, code and state, and the 21 stored files read | 60 s | 120 s |
| build | idea 80's tool `--self-check`; meshes checked by sha256 | 60 s | 120 s |
| inputs | idea 208's stored views and picks (length and rejected planes), saved per mesh | 60 s | 120 s |
| pick_time | recomputes the two kNN picks (must equal the stored picks), then times the lookups (30 repeats) | 240 s | 480 s |
| forest_time | tabular environment: refits idea 208's stored forest setting and seed, checks the picks equal the stored ones, times predict on the CPU (30 repeats) | 180 s | 360 s |
| time | idea 80's tool, six arms per view, 50 rounds, rotated order, one thread | 300 s | 600 s |
| score | per arm totals, pooled ratios, direction bootstrap, A/A check, store figures | 60 s | 120 s |
| summary | deciding numbers, validity lines, store size, time by part, GateSpec decision | 30 s | 60 s |

Estimate total 990 s (about 16.5 minutes), against a target of about 30 minutes and a hard ceiling of 45 minutes. The timeouts add up to 1980 s (33 minutes) if every stage runs to its limit. Winner 81's tool took about 50 s per mesh with four arms, which is the basis of the `time` estimate. The pick and forest estimates are guesses, not measurements; the first full run measures them.

## What it calls and reads (nothing copied or edited)

- Reads, pinned by sha256 (`configs/denser.json`, `pins`): idea 208's `full/` outputs (`state.json`, `02_fresh_cap/<mesh>/fresh.npz` and `fresh_poses.csv`, `04_small/picks_<mesh>.npz`, `05_train/<mesh>/9/` picks, fit input and result), and idea 208's code (`run_flow.py`, `fit_trees.py`, `tree_core.py`, `density_core.py`, `configs/density.json`).
- Calls, by import: idea 208's `assemble`, `level_sets` and `ensure_frozen` (kNN code and the stored frozen parameters) and `fit_trees.train_rf_pick` with idea 207's `tree_core` features (in `time_forest.py`, tabular environment); idea 77's `timing_core` (arms file writer, timing reader, A/A rule); idea 80's `retime_core` (header rule, A/A ratio rule); `flow_common`, `pipeline`, `gate_spec` from `_shared`.
- Runs, built by idea 80: `build-variants/x80/bin/nosp_x80_timer.exe` (pin matches winner 81's pin).
- Tabular environment: `tools/tabular/.venv`, for the forest refit and predict only.

## Files

- `run_all.bat`: entry point, exit codes per the playground rules.
- `scripts/run_flow.py`: the Pipeline declaration (`PIPE`), the eight stages, the GateSpec and the summary.
- `scripts/arm_core.py`: arms file rows, rejected planes, totals, pooled ratios, direction bootstrap, gate text (pure numpy).
- `scripts/time_forest.py`: the forest refit, the equal-picks check and the CPU predict timing (runs in the tabular environment).
- `configs/denser.json`: pins, meshes, arms, gate thresholds, bootstrap, stage limits.
- `tests/test_denser.py`: arithmetic on toy inputs, config against the gate text and the stage budget, and text checks (no banned word, no dashes, module-level `PIPE`, stage order).

## Assumptions and open points

1. **Gap 9 is "about 10 degrees".** Idea 208's level 9 means the stored views are at least 9 degrees from every test view (its leak rule). Idea 208's README calls this "about 10 degrees away". The brief's "10 degrees apart everywhere" is read as this level. Stored views are not spaced 10 degrees apart from each other.
2. **Forest seed.** The forest arm uses seed 1337 (the first of idea 208's three seeds). The other two seeds' picks are in idea 208's stored output but are not timed.
3. **Store build cost** is the counting cost of the extra views, measured in idea 208 (219.5 s for all nine meshes, idea 188's tool). The kNN table has no separate build step to time. The forest's fit time is measured here, on the CPU.
4. **Store size.** The kNN table's bytes come from idea 208's stored state (gap 13 and gap 9). The forest is not stored by idea 208, so its size is its node count, not bytes.
5. **Pick time is added per view.** The arm's lookup (or predict) time is one number per arm, added to every view. A per-view pick time was not measured, so the bootstrap does not resample it.
6. **Forest predict timing** is for 216 views in one predict call, on the CPU. It includes the Python call overhead of scikit-learn.
7. **Tool arm names.** Idea 80's tool takes arm names as free text and tree ids from -2 to 152. This idea uses idea 77's convention: `sah` and `sah_b` on tree -2, `plain` on tree -1, and the three plane arms (`w81`, `dense`, `forest`) on their picked planes. The flow checks rejected planes arm by arm through idea 77's reader, and the tool's header check (`adjacent_same_tree` equal to 0) is idea 80's.
8. **Test poses.** The tool reads idea 208's `fresh_poses.csv`, written by idea 208's pose writer. The format is assumed to match winner 81's pose file. The run's header and rejected-plane checks would catch a mismatch in the counted views, but not a pose-format difference that changes the geometry.
9. **Turbo.** The timed stages need the Turbo power plan (per the owner's rule). The pipeline records the power plan in its provenance. Check it before the full run; the tool exits 3 (INCOMPLETE) when the machine is not on AC power.
10. **Catalog, todo and idea graph are not edited here.** The brief limits edits to this folder. The main session adds the catalog line, the todo entry and the idea-graph wiring (rule 12), and runs the flow.
11. **Pins are filled** from `sha256sum` of the files on disk when this folder was written. The main session should re-check them before the run; a changed file stops the flow with a clear message.

## Run

    playground\210_denser_stored_views\run_all.bat --quick    (wiring only, ends INCOMPLETE)
    playground\210_denser_stored_views\run_all.bat            (full flow, about 16 minutes estimated)

Quick runs write `_output\210_denser_stored_views\quick\` and never a verdict. Full runs write `_output\210_denser_stored_views\full\` with `verdict.json`, `state.json` and `denser_summary.md` in the `summary` stage folder.

Folder: [`playground/210_denser_stored_views/`](./). Backlog: `idea-210-denser-stored-views` in `.ignore/todo/todo.md` (not edited here).
