# Section I closure table (examples closure gate)

**Entry:** `section-i-examples-closure-gate` > sub-task `closure-table`
**Plan:** `.ignore/implementation/plan_section_i_examples_closure_gate.md` Stage 1, Item 1
**Generated:** 2026-10-28 from the plan's table plus `ctest --test-dir build -N` (305 registered tests, vcvars64 shell). Only test NAMES were confirmed by `ctest -N`; no test was run, so the "Ticks when" column is the plan's condition, not a result. A tick still needs a fresh dated Evidence line from the tick pass (`tick-pass` sub-task).

Legend: `exists` = the name is registered in `ctest -N`. `MISSING` = named by the plan but not registered. `(lint row)` = the plan names a row inside a lint test; the row content was not re-verified here.

| Entry > sub-task | Named CTest / evidence | `ctest -N` | Blocked by |
|---|---|---|---|
| category-folders > `cmake-example-helper` | `examples_manifest_lint` | exists | none |
| > `migrate-16-demos` | `examples_manifest_lint`, every `smoke_*` | exists | none |
| > `dll-per-folder` | `examples_manifest_lint` (lint row: ORT DLL in all 7 folders) | exists (lint row) | none |
| > `manifest-driven-dashboard` | `dashboard_launcher` | exists | none |
| > `relocation-readme` | `examples_manifest_lint` (README mapping row) | exists (lint row) | none |
| framework > `step-model-contract` | `step_player` | exists | none |
| > `step-player` | `step_player` | exists | none |
| > `panels` | `invariant_panel`, also `panel_text_fitting`, `hud_layout`, `example_overlay_layout` | exists | `invariant-not-applicable-status`, `example-hud-overlay-layout` |
| > `example-shell` | `invariant_panel` (covers `ExampleShell::ParseArgs` / `RunWithStreams` exit codes) | exists | none |
| > `framework-selftest-example` | `verify_nosp_example_framework_selftest`, `smoke_nosp_example_framework_selftest`, `example_noalloc` | exists | none |
| > `scene-draw-hoist` | `scene_draw_math`, `demo_helper_duplication` (+ `_selftest`) | exists | `demo-scenedraw-helper-migration` |
| stage-examples > `e01-e03-camera-and-rays` | `verify_nosp_ex_camera_rays`, `verify_nosp_ex_fibonacci_orbit`, `verify_nosp_ex_instance_culling`, matching `smoke_*` | exists | none |
| > `e04-e05-candidates-and-build` | `verify_nosp_ex_candidate_sweep`, `verify_nosp_ex_forced_build_and_traverse`, `candidate_sweep_model`, `forced_build_model` | exists | none |
| > `e06-e08-collection-and-audit` | `verify_nosp_ex_collection_loop`, `verify_nosp_ex_headroom_audit`, `collection_loop_model`, `headroom_audit_model`, **`pipeline_e2e` stage 11** | tests exist; stage 11 is not a separate test name (`pipeline_e2e` is registered, stage 11 absent per the 2026-10-28 triage) | `pipeline-e2e-acceptance-suite` (stage 11), `artifact-overrides` |
| > `e09-training-replay` | `verify_nosp_ex_training_replay`, `training_replay_model_bound`, `e09_bound_run_fixture`, **`pipeline_e2e` stage 11** | tests exist; stage 11 absent | `pipeline-e2e-acceptance-suite`; ONNX stamp: `dataset-fingerprint-chain` |
| > `e07-e10-e11-e12-as-dependencies-land` | each example's honest-unavailable invariant; registered `verify_nosp_ex_compare_backends`, `verify_nosp_ex_inference_rebuild`, `verify_nosp_ex_split_gallery`, `verify_nosp_ex_mesh_asset`. No separate E07 `verify_` name is registered. | partly exists | `split-family-registry`, a bound Model 1 ONNX, `neural-index-real-predictor` + `test-scene-generator`, the comparison harness |
| > `migrate-existing-demos-to-scenedraw` | equals `demo-scenedraw-helper-migration` closed (`demo_helper_duplication`) | exists | that entry |
| > `snapshot-set` | `example_snapshots/` regenerated; no CTest named by the plan | n/a | `example-hud-overlay-layout`, `invariant-not-applicable-status` |

## Names the plan uses that ARE registered (all confirmed)

`examples_manifest_lint`, `examples_manifest_deterministic`, `examples_real_code_path`, `dashboard_launcher`, `step_player`, `invariant_panel`, `example_noalloc`, `scene_draw_math`, `candidate_sweep_model`, `forced_build_model`, `collection_loop_model`, `headroom_audit_model`, `training_replay_model_bound`, `e09_bound_run_fixture`, `pipeline_e2e`, `verify_nosp_example_framework_selftest`. Also related and registered: `pipeline_orchestrator`, `hud_scale_*`, `hud_layout`, `example_overlay_layout`, `panel_text_fitting`.

## Defects of the plan found by this audit

1. Plan section 3 says "14 `verify_*` tests"; `ctest -N` lists 13 (`verify_nosp_ex_*` x12 plus `verify_nosp_example_framework_selftest`). There is no `verify_` test for E07 (`ex_*` list: camera_rays, candidate_sweep, collection_loop, compare_backends, fibonacci_orbit, forced_build_and_traverse, headroom_audit, inference_rebuild, instance_culling, mesh_asset, split_gallery, training_replay).
2. Plan section 7 greps `ctest -N` for `verify_|smoke_|examples_|dashboard_launcher|example_noalloc`; that still works. `pipeline_e2e` is now registered, but the plan's stage 11 has no registered sub-test, so `ctest -L pipeline_e2e` can only gate the whole suite.
3. `examples_manifest_lint` row contents (unknown category FATAL_ERROR, ORT DLL per folder, README mapping) were not re-read; confirm them before ticking `dll-per-folder` and `relocation-readme`.
4. The plan table groups sub-tasks (the framework row lists 5 sub-tasks in one line) for "18 section-I sub-tasks" (`step-model-contract`, `step-player`, `panels`, `example-shell`, `framework-selftest-example` are grouped in one plan row). Listed separately as above they come to 18 rows.
