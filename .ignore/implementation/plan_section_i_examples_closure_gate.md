# Implementation Plan: Closure gate for section I (examples): evidence-based ticking and `pipeline_e2e` binding

**Feature Name:** `section-i-examples-closure-gate`
**Plan Status:** 🟡 Planned
**Opened:** 2026-10-07. This is a residual from the audit remediation. The three section-I entries (`examples-category-folders`, `example-step-player-framework`, `pipeline-stage-examples`) stay unticked until the end-to-end pipeline test (`pipeline_e2e`) exists. This entry defines exactly what closes them, so that rule turns into a checklist.

**Target Files:**
- `.ignore/todo/todo.md`, section I: the sub-task boxes and Result blocks are updated as evidence lands.
- `src/render/example/models/HeadroomAuditModel.cpp`, `src/render/example/models/CollectionLoopModel.cpp`, and their example mains: add `--dataset <nospds>` / `--audit-csv <csv>` overrides, as E09 already has `--run-dir`.
- `tools/pipeline/tests/test_e2e.py` (owned by `pipeline-e2e-acceptance-suite`): a new stage-11 check, "examples verify on this run's artifacts".
- `cmake/examples/*.cmake`: pass the new flags through `VERIFY_ARGS` where a fixture exists.

**Architectural References:**
- `.ignore/architectural_solution.md` §2 (end-to-end architecture) and §5 (milestones).
- `.ignore/implementation/plan_pipeline_e2e_acceptance_suite.md` (assertions 1–11; the skip-list rule: "each assertion is skipped with the owning entry id until that entry closes").
- `.ignore/implementation/plan_pipeline_runner_orchestrator.md` (run directory layout, `pipeline_manifest.json`).
- todo.md *Real-Data Pipeline Runners* section: "`pipeline-e2e-acceptance-suite` is the required closing check for every entry in this section".

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07)
- **No tick path:** the three section-I entries carry Result blocks dated 2026-10-07, and every sub-task box is `[ ]`. Several sub-tasks are demonstrably done, with green CTests (for example `cmake-example-helper` and `step-model-contract`). Others are open by construction (for example `migrate-existing-demos-to-scenedraw`). Nothing says which evidence ticks which box, so the boxes cannot move.
- **Examples check fixed artifacts:** E04, E06 and E08 read fixed artifacts:
  - `.ignore/benchmark_results/bunny_dataset_5000.nospds` and the per-shell `_audit.csv` (`HeadroomAuditModel.cpp:382-449`);
  - E09 reads a CTest-fixture run (`e09_bound_run_fixture`).

  None of them reads what `pipeline_e2e` produces. So the examples do not verify the pipeline that is actually run, and only `nosp_ex_training_replay` accepts an override (`--run-dir`; a `grep` for example-specific flags on 2026-10-07 found only that one).
- **`pipeline_e2e` does not exist yet:** `pipeline-e2e-acceptance-suite` and `pipeline-runner-orchestrator` are open.

### 1.2 Scope
1. **Sub-task closure table:** for each of the 18 section-I sub-tasks, the exact CTest(s), artifacts or evidence that tick it, and the entry that owns it if it is blocked. Each box is ticked only when its row's evidence is green on a fresh build. Each tick gets a dated Evidence line citing the command and result.
2. **Artifact binding:** E06 and E08 gain `--dataset` / `--audit-csv` overrides, matching E09's `--run-dir`, so a run's own artifacts can be verified.
3. **`pipeline_e2e` stage 11:** after the tiny bunny run, `test_e2e.py` runs `--verify-all-levels` on E06 (`--dataset <run>/dataset.nospds`), E08 (`--dataset`, `--audit-csv <run>/audit.csv`) and E09 (`--run-dir <run>/train`), and requires exit 0 for each. Negative: the tampered-dataset case must turn E06 red.
4. **Parent tick rule:** an entry's box is ticked when all of its sub-tasks are ticked **and** `pipeline_e2e` stage 11 passes. Sub-tasks whose features wait on other entries, for example E07 waiting on `split-family-registry`, close as "shipped honest-unavailable" per the entry's own Done-when, citing the passing unavailable-invariant.

### 1.3 Non-Goals
- Implementing `pipeline_e2e` or the orchestrator (their own entries).
- New example features.

## 2. Architectural Principles & Golden Rules
1. **A tick needs fresh, cited evidence:** a command, its output, and the date. Results from an earlier session do not count, and no box is ticked on reasoning alone (user preference: test, never assume).
2. **Examples verify the run, not a snapshot of an older run:** the stage-11 binding makes this mechanical.
3. **Overrides fail loudly:** a `--dataset` path that is missing or has the wrong format exits 2, and the example never falls back to the default artifact.

## 3. Already-Implemented / Baseline State (2026-10-07)
- 108/108 CTests pass, including 14 `verify_*` tests at `--verify-all-levels`, `examples_manifest_deterministic`, `examples_real_code_path` and `dashboard_launcher`.
- The section-I Result blocks list the open items: n/a counting (`invariant-not-applicable-status`), demo helpers (`demo-scenedraw-helper-migration`), HUD overlaps (`example-hud-overlay-layout`), E07/E10–E12 dependencies, E09's fixed ONNX stamp, and `pipeline_e2e`.
- E09 already supports `--run-dir` and a fixture-bound verify (`cmake/examples/22_e07_e09.cmake`).

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
**Stage 1, Item 1: Closure table.** It is stored in the entry's Result and is the contract of this plan:

| Entry → sub-task | Ticks when (all green on a fresh build) | Blocked by |
|---|---|---|
| category-folders → `cmake-example-helper` | `examples_manifest_lint` (unknown category → configure FATAL_ERROR row) | — |
| → `migrate-16-demos` | manifest lists every demo; `smoke_*` all pass from category folders | — |
| → `dll-per-folder` | lint row: ORT DLL present in all 7 folders, absent from the flat root | — |
| → `manifest-driven-dashboard` | `dashboard_launcher` (15 assertions) | — |
| → `relocation-readme` | `build/examples/README.txt` exists and the lint checks its mapping | — |
| framework → `step-model-contract`, `step-player`, `panels`, `example-shell`, `framework-selftest-example` | `step_player`, `invariant_panel` (also covers `ExampleShell::ParseArgs` / `RunWithStreams` exit codes), `verify_nosp_example_framework_selftest`, `example_noalloc` | `panels` also needs `invariant-not-applicable-status` + `example-hud-overlay-layout` |
| → `scene-draw-hoist` | `scene_draw_math` and 0 duplicated helpers in demos (lint) | `demo-scenedraw-helper-migration` |
| stage-examples → `e01-e03-camera-and-rays` | `verify_` E01–E03, smoke, model tests | — |
| → `e04-e05-candidates-and-build` | `verify_` E04/E05, `candidate_sweep_model` (bit-equal), `forced_build_model` | — |
| → `e06-e08-collection-and-audit` | `verify_` E06/E08, `collection_loop_model`, `headroom_audit_model`, **e2e stage 11** | `pipeline-e2e-acceptance-suite` |
| → `e09-training-replay` | `verify_` E09 (bound fixture), `training_replay_model_bound`, **e2e stage 11** | `pipeline-e2e-acceptance-suite`; ONNX stamp: `dataset-fingerprint-chain` |
| → `e07-e10-e11-e12-as-dependencies-land` | each example's honest-unavailable invariant is green, then its real feature replaces it | `split-family-registry`, a bound Model 1 ONNX, `neural-index-real-predictor` + `test-scene-generator`, the comparison harness |
| → `migrate-existing-demos-to-scenedraw` | = `demo-scenedraw-helper-migration` closed | that entry |
| → `snapshot-set` | `example_snapshots/` regenerated after the layout + n/a changes, plus the README command | `example-hud-overlay-layout`, `invariant-not-applicable-status` |

CTest names are as registered on 2026-10-07; re-list them with `ctest -N` before use.

**Stage 1, Item 2: CLI overrides.**
- E06: `--dataset <path.nospds>`.
- E08: `--dataset <path.nospds>` and `--audit-csv <path.csv>`.

Both are parsed in the example main (as E09 does for `--run-dir`) and handed to the model before `Prepare`. A missing file, or a bad magic or CRC, leads to exit 2 with the reason. The default behaviour is unchanged when the flags are absent.

### Stage 2: Core Algorithm & Implementation
**Stage 2, Item 1:** Implement the overrides, and register them in `examples_real_code_path` (the models still read through the real `nospds` / audit readers).

**Stage 2, Item 2:** e2e stage 11 in `test_e2e.py`. It runs after the tiny run and invokes the three examples through `build/examples/examples_manifest.json` paths with the run's artifacts.
- Assert exit 0 for each, and that each `VERIFY OK` line reports more than 0 steps.
- Negative: copy the run, flip one byte in `dataset.nospds`, and run E06 on it. Assert exit ≠ 0, with a CRC or parity invariant named in the output.

**Stage 2, Item 3:** The tick pass, run whenever an owning entry closes:
1. Fresh build, then `ctest -j 8`.
2. For each row in the table, check its evidence.
3. Tick the box, with a dated Evidence line giving the command and the counts.
4. When every row of an entry is ticked and stage 11 passes, tick the entry and mirror the tick in `todo_raylib_integration.md`.

### Stage 3: Verification, Parity & Benchmarking
**Stage 3, Item 1: Override tests** (model tests):
- `--dataset build/fixtures/e09/bunny_fixture.nospds` (the 40-view dataset written by `e09_bound_run_fixture`) verifies green.
- A missing path exits 2.
- A truncated file exits 2 and names the CRC or size mismatch.
- With no flag, the result is unchanged: the step and check counts match the 2026-10-07 baseline (E06 40/200, E08 5,006/30,036).

**Stage 3, Item 2: Stage-11 tests** inside `pipeline_e2e`, positive and negative as above.

**Stage 3, Item 3: Audit of the closure table.** Each row's named tests exist (`ctest -N`) and pass. A row naming a test that does not exist is a defect of this plan and must be fixed before any tick.

## 5. HTP Test Matrix
| Cat | Test | Exact assertion |
|---|---|---|
| I | e2e stage 11 | E06/E08/E09 `--verify-all-levels` exit 0 on the run's own artifacts |
| N | e2e stage 11 tamper | a 1-byte flip in the run's dataset turns E06 red (exit ≠ 0) |
| N | override errors | missing / truncated `--dataset` → exit 2 with a reason, no fallback |
| D | no-flag baseline | E06 40/200 and E08 5,006/30,036 unchanged |
| G | tick discipline | every ticked box has a dated Evidence line with a command; no box is ticked whose table row is red |
| E | Result blocks in the 3 section-I entries, updated at each tick pass |

## 6. Risks
1. **`pipeline_e2e` may take a long time to land.** Sub-tasks with no e2e dependency can tick earlier per the table, so progress stays visible.
2. **Artifact names in the orchestrator's run directory may differ from this plan** (`dataset.nospds`, `audit.csv`, `train/`). Re-read the orchestrator's `stages.py` outputs before writing stage 11.

## 7. Verification Commands
```bash
export PATH="/c/msys64/ucrt64/bin:$PATH"
cmake --build build && ctest --test-dir build -C Release -j 8
ctest --test-dir build -N | grep -E "verify_|smoke_|examples_|dashboard_launcher|example_noalloc"
build/examples/data_collection/nosp_ex_collection_loop.exe --verify-all-levels --dataset build/fixtures/e09/bunny_fixture.nospds   # after Stage 2, Item 1
ctest --test-dir build -C Release -L pipeline_e2e --output-on-failure    # once the suite exists
```

## 8. Definite Acceptance Criteria
- Every section-I sub-task is ticked with a dated, cited Evidence line, or names its blocking entry.
- E06, E08 and E09 verify green on `pipeline_e2e`'s own artifacts, and the tamper case is red.
- The three section-I entries are ticked only after that.

## 9. Plan Review (2026-10-10, planning pass; no code changed)
- Stage 11 is doubly blocked (orchestrator → `pipeline_e2e`); the override flags, the `ctest -N` name audit and the tick pass for rows without an e2e dependency are unblocked and listed as sub-tasks in `todo_benchmarking.md`.
- **Gate corrections:** the D-check constants (E06 40/200, E08 5,006/30,036) are a 2026-10-07 snapshot that `invariant-not-applicable-status` changes by design; rebind to that entry's evidence once it lands. The tamper negative must flip a byte inside a CRC-covered payload region and one header-magic byte, requiring red for both; a flip in padding or an uncovered trailer would stay green and wrongly pass as "tamper detected".
