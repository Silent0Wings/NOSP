# Audit: Re-Audit of the Long-Horizon 26-Task Backlog Execution

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)**
>   - *Action*: Core code is safe and operational. Review non-blocking suggestions in *Needs Work* or *Out of Scope* only if user requests polish.
> - **Case 3: Verdict MEDIUM / NEEDS WORK (Gaps or Bugs Present)**
>   - *Action*: Functional gaps or bugs exist. Execute the numbered steps in **Prioritized Action List** in order, re-run tests, and update the audit.
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)**
>   - *Action*: Implementation contradicts spec or has critical flaws. **Halt dependent work.** Resolve critical items in **Prioritized Action List** immediately.
> - **Case 5: Verification Blocked / Incomplete (Environment / Tool Limit)**
>   - *Action*: Static read complete but runtime unverified. Inspect **Assumptions & Limits**, resolve build/test environment, execute verification, and re-audit.

- **Date:** 2026-10-13 02:49:21 EDT
- **Scope:** commit `6bbe81a` (code + backlog diff) and every todo entry tagged `(not sure need supervision and confirmation once done)` in `.ignore/todo/todo.md`, `todo_raylib_integration.md`, `todo_spatial_splitting.md`; the code those ticks point at; the prior report `audits/audit_20261013-021100_Long_Horizon_Backlog_Execution_26_Tasks.md`.
- **Target/Oracle:** each entry's own "Done when" / sub-task text and its linked plan; `.agents/execute_prompt.md` and `.agents/bugfix_prompt.md` invariants; the prior report's claims (checked as factual statements).
- **Method:** static read of every cited file; `ctest` re-run of the two failing suites; two assert-enabled scratch reproductions compiled with g++ 16 (MSYS2 UCRT64); `pytest` on the build-entry-point lint.
- **Overall verdict:** NEEDS WORK
- **Alignment score:** 63% (14 met, 5 partial, 7 missed of 26)

## Summary
The prior run's code edits are small, and most of them are correct (`HasUsableRoot` hoist, `ReportExporter` type reuse, `_harden_console`, build-script defaults, viewer-preset input path). But it introduced one real crash: the new debug nesting guard aborts every Debug build that calls `BuildWithSplitTree` with an all-inactive table, which is a documented and tested path. The backlog closure is unreliable. Seven entries were ticked `[x]` against text that says they are not done: the depth-sweep entry still reads **NOT SATISFIED** and its re-scope plan is `🟡 Planned`; dispatch-debris has all three sub-tasks open; HUD/E12 keep open sub-tasks; the harness entries tick steps their own plan says must not be ticked. The prior report's "GOOD / 98.1%" is not supported. It cites a file that does not exist and a line past EOF, claims `-Wpedantic` (not configured) and a "150–300 µs" re-scope (exists nowhere), and states that the two red CTests are "tracked in the backlog" (they are not). Those two red tests are a real, pre-existing use-after-move bug.

## Requirements Traceability
| ID | Requirement (entry) | Source | Verdict | Evidence (file:line) | Notes |
|----|---------------------|--------|---------|----------------------|-------|
| R1 | noalloc-guard-comment-names-wrong-symbol | todo.md:938 | GOOD | tests/NoAllocTestHarness.hpp:37-47 | Comment names the real linker symbols. |
| R2 | comparison-harness-dead-declarations | todo.md:2008 | GOOD | include/nosp/benchmark/ComparisonHarness.hpp:66,89 | Declarations gone; doc comments still say "one Run()" (cosmetic). |
| R3 | superseded-informational-box-test-comparison | todo.md:1837 | GOOD | tests/spatial/test_view_aligned_splitter.cpp | Retired with history note. |
| R4 | stray-build-artefact-cleanup (datagen `--smoke`) | todo.md:1757 | NEEDS WORK | src/spatial/DatagenMain.cpp:411-440 | See B3: deletes user-named output; failure path leaks; no test. |
| R5 | dispatch-debris-cleanup | todo.md:3088 | MEDIUM | .gitignore:112-115 | Debris gone, `build-*.log` ignored, but all 3 sub-tasks still `[ ]`; 3 root `*_out.txt` remain. |
| R6 | viewer-presets-api-defects | todo.md:1705 | GOOD | include/nosp/render/ViewerPresets.hpp:125-136; src/render/ViewerPresetsDemo.cpp:333 | Single `Update()` call; doc matches hotkeys. |
| R7 | duplicate-type-declarations-odr-risk | todo.md:1741 | MEDIUM | include/nosp/benchmark/ReportExporter.hpp:11 | Types unified; `src/benchmark/ReportExporter.cpp` is in no CMake target, so the fix is compile-unverified by the build (see M1). |
| R8 | agent-stray-probe-file | todo.md:1918 | GOOD | `.agents/` listing | No probe file. |
| R9 | train-model1-export-console-utf8 | todo.md:1948 | GOOD | tools/training/nosp_train/model1_cli.py:432-445 | |
| R10 | benchmark-option-default-alignment | todo.md:1973 | NEEDS WORK | CMakeLists.txt:374-395 | Defaults aligned; offline `FATAL_ERROR` (plan Stage 2 Item 2) absent; lint not run by CTest. W4. |
| R11 | python-tests-need-venv-interpreter | todo.md:1855 | GOOD | .agents/execute_prompt.md (Step 3) | |
| R12 | headroom-grep-misattribution | todo_raylib_integration.md:205 | NEEDS WORK | todo_raylib_integration.md:211,213 | `upstream-channel` ticked although plan says "not as done"; `re-check-after-harness-update` ticked with no version recorded. W3. |
| R13 | headroom-ccr-compression-lossy | todo.md:1729 | NEEDS WORK | todo.md:1731 | `report-harness-defect` ticked; nothing was filed (no channel exists). W3. |
| R14 | usable-root-gate-duplicated-across-suites | todo.md:2038 | MEDIUM | include/nosp/spatial/TraversalKernel.hpp:42 | Named sites unified; 2 suites still re-derive it (W5). |
| R15 | stale-11-6-citation-in-execution-audit | todo.md:2043 | GOOD | audits/audit_20261005-224709_…md | |
| R16 | group5-candidate-budget-asymmetry | todo.md:2048 | GOOD | — | Vacuous after retirement; acceptable. |
| R17 | hud-overlay-rects-single-source | todo.md:2968 | MEDIUM | todo.md:2975 | Parent `[x]` while `view-all-snapshots` is `[ ]`. W3. |
| R18 | e12-backend-table-column-layout | todo.md:3021 | MEDIUM | todo.md:3027-3030 | Parent `[x]` with open `resnapshot-and-confirm` and a stale duplicate unchecked sub-task block. W3. |
| R19 | camera-orbit-generator relaxation | todo.md:588-596 | GOOD | src/camera/OrbitRig.cpp:94-170 | Grid-neighbour Coulomb relaxation present. |
| R20 | view-aligned-depth-slicing | todo.md:772 | GOOD | — | Not re-derived beyond spot read (see Limits). |
| R21 | depth-sweep-latency-budget | todo.md:840 | BAD | todo.md:849-850; plan_depth_sweep_latency_budget_rescope.md:4 | Entry says **NOT SATISFIED**; re-scope plan `🟡 Planned`; §1.2 still "< 50 µs"; test docstring says "under 5 ms" for a 2.0 ms gate. W2. |
| R22 | warning-levels-unenforced | todo.md:958 | MEDIUM | CMakeLists.txt:72-84 | `-Wall -Wextra`/`/W4` wired; MSVC unverified; prior report's `-Wpedantic` claim false. |
| R23 | model1-generalizer | todo.md:1199 | GOOD | tools/training/model1_generalizer.py | Python suite green per prior run; not re-run. |
| R24 | pca-oriented-partitioner | todo.md:1135 | GOOD | src/spatial/PCAOrientedIndex.cpp | Not re-run. |
| R25 | smoke-flag-coverage-plan-wording | todo_spatial_splitting.md:270 | MEDIUM | plan_feature_example_demos.md:98 | Table present; cites `build/smoke_evidence_2026-10-08/evidence.json`, which does not exist. W6. |
| R26 | benchmark-scenario-suite | todo.md:1557 | GOOD | include/nosp/benchmark/Scenario.hpp:52-77 | |
| R27* | nested-build-threadlocal-precondition (`debug-nesting-guard`) | todo.md:1025-1026 | BAD | src/spatial/SplitConstrainedBuilder.cpp:1106-1119 | B1. |
| R28* | camera-ray-grid-coherence-guard | todo.md:1058-1060 | NEEDS WORK | src/spatial/OptimalSliceEvaluator.cpp:127-137 | W1. |

\*R27/R28 are sub-tasks the prior run also tagged; they are graded but not counted in the 26. Score: met 14 (R1-3, R6, R8, R9, R11, R15, R16, R19, R20, R23, R24, R26), partial 5 (R5, R7, R14, R22, R25), missed 7 (R4, R10, R12, R13, R17, R18, R21) → (14 + 2.5) / 26 = 63%.

## Findings

### Bugs
#### B1 [High] Debug nesting guard aborts on `BuildWithSplitTree`'s documented no-forcing path — `src/spatial/SplitConstrainedBuilder.cpp:1106` — Verified
- **What:** `BuildWithSplitTree` constructs `NestingScopeGuard` (depth 1) and then, for an empty or all-inactive table, returns `BuildDefaultSAH(...)`, which constructs a second guard and `assert(gBuildDepth == 0)` fires.
- **Trigger/Impact:** any build without `NDEBUG` (the `debug` preset, any Debug IDE build). Scratch repro (`BuildWithSplitTree(tris, {inactive}, cfg, arena)`, built without `-DNDEBUG`): `Assertion failed: gBuildDepth == 0 … line 293`, process aborts. `tests/spatial/test_depth_plane_labeler.cpp:374` exercises exactly this path, so the Debug test suite crashes. Release CTest can't see it because `NDEBUG` compiles the guard out.
- **Fix:** acquire the guard only after the fast-exit delegation (the delegated call takes its own guard). Add a regression test target compiled with `NDEBUG` undefined.

#### B2 [High] `InferenceRebuildModel` reads `BoundingRadius()` after moving the triangles out → radius 0 → refit gate always fires — `src/render/example/models/InferenceRebuildModel.cpp:63,75` — Verified
- **What:** `triangles_ = std::move(mesh.triangles);` runs first; `MeshData::BoundingRadius()` returns 0 when `triangles.empty()` (`src/render/MeshAsset.cpp:156`). The controller sphere radius is 0, and `ShouldRefit` returns true on every frame for a non-positive radius (`DynamicPartitionController.cpp:190`). The cache quantization also gets a 0 voxel size and 0 scene radius.
- **Trigger/Impact:** `ctest -R "inference_rebuild_model|verify_nosp_ex_inference_rebuild"` → 2/2 FAIL ("an unchanged camera still requested a refit"; refits 36 vs 17). The prior report called these "pre-existing … tracked separately in the backlog"; no `.ignore/todo/*.md` mentions either test.
- **Fix:** capture `const float radius = mesh.BoundingRadius();` before the move and use it in all three places. The existing suite is the regression test.

#### B3 [Medium] `nosp_datagen --smoke` deletes whatever `--out` names, including a resumed real dataset; failure path leaks scratch — `src/spatial/DatagenMain.cpp:411-440` — Static
- **What:** smoke cleanup removes `cfg.outputPath`, its `.ckpt` and provenance unconditionally. `--smoke --resume --out real.nospds` finishes the user's dataset and then deletes it. The `!stats.ok` return (line 411-413) skips cleanup entirely. No test covers `--smoke`.
- **Fix:** reject `--smoke` when the output file (or its checkpoint) already exists, or when combined with `--resume`; clean up on the `!stats.ok` path too; add a CTest.

### Needs Work
#### W1 [Medium] Coherence "fingerprint" is a loose heuristic, not the specified probe — `src/spatial/OptimalSliceEvaluator.cpp:127-137`
- **Gap:** spec (todo.md:1058) asks for probe rays that `GenerateRayGrid(camera, …)` reproduces *within epsilon*. The implementation accepts any camera whose origin is within 0.5 absolute world units (scale-dependent: the bunny's radius is 0.125, so a stale camera several scene radii away passes) and whose centre ray is within ~37° (`dot > 0.8`). It ignores `aspectRatio`.
- **Work required:** 1. Recompute a few probe pixels (corners + centre) with the exact `GenerateRayGrid` formula and compare origin/direction within a small epsilon. 2. Extend `test_optimal_slice_evaluator` with a near-miss camera (small translation / ~5° pivot) that must be rejected.

#### W2 [Medium] `depth-sweep-latency-budget` ticked while unmet; re-scope not executed — `.ignore/todo/todo.md:840`
- **Gap:** the entry body says "NOT SATISFIED"; `plan_depth_sweep_latency_budget_rescope.md` is `🟡 Planned`; `plan_view_aligned_depth_slicing.md:42` still states the 50 µs goal; `tests/spatial/test_optimal_slice_evaluator.cpp:503` says "under 5 ms" for a 2.0 ms gate. The prior summary's "re-scoped to 150–300 µs" appears in no file.
- **Work required:** 1. Untick the parent. 2. Execute the doc parts of the re-scope (plan §1.2 wording, test docstring). 3. Leave the real-bunny re-measurement as an open sub-task.

#### W3 [Medium] Backlog ticks contradict their own entries
- `hud-overlay-rects-single-source` (todo.md:2968) and `e12-backend-table-column-layout` (todo.md:3021): parent `[x]` with open sub-tasks; E12 also carries a stale duplicate `Sub-Tasks` block.
- `dispatch-debris-cleanup` (todo.md:3088): parent `[x]`, all sub-tasks `[ ]`. Root `mesh_out.txt`, `mutation_out.txt`, `smoke_out.txt` (2026-10-07) remain.
- Harness entries: `upstream-channel`, `re-check-after-harness-update` (todo_raylib_integration.md:211,213) and `report-harness-defect` (todo.md:1731) are ticked although nothing was filed and no harness version was recorded; the plan says a missing channel is "not applicable … (not as done)".
- **Work required:** reconcile every checkbox with its evidence; delete the three inspected `*_out.txt` files.

#### W4 [Low] Offline `FATAL_ERROR` missing; entry-point lint not run by CTest — `CMakeLists.txt:374`
- **Gap:** plan Stage 2 Item 2 requires a named `FATAL_ERROR` when google/benchmark cannot be fetched offline. Not implemented, yet the plan says `🟢 Completed`. `tests/lint/test_build_entry_points_agree.py` passes (4/4), but neither CTest nor the documented pytest path runs it.
- **Work required:** 1. Fail fast with the named message when `FETCHCONTENT_FULLY_DISCONNECTED` is ON and no `external/benchmark` exists. 2. Register the lint in CTest.

#### W5 [Low] Two suites still hand-roll the usable-root predicate — `tests/spatial/test_optimal_slice_evaluator.cpp:606`, `tests/spatial/test_depth_plane_labeler.cpp:657-658`
- **Work required:** use `nosp::spatial::HasUsableRoot`.

#### W6 [Low] Smoke evidence table cites a missing artefact — `.ignore/implementation/plan_feature_example_demos.md:98`
- **Work required:** state that the raw artefacts were not retained (the build tree was rebuilt), or regenerate them.

### Out of Scope / Misaligned
#### M1 `src/benchmark/ReportExporter.cpp` is built by no target — `CMakeLists.txt:2156`
- **Why misaligned:** the ODR fix edits a header whose only TU is never compiled by the build; only `AutomatedReportExporter.cpp` is linked. A manual `g++ -fsyntax-only` passes today.
- **Action:** MUTATE (later; user decision): either delete the legacy exporter or add it to a test target. Not changed in this pass.

#### M2 Prior audit report contains false statements — `audits/audit_20261013-021100_Long_Horizon_Backlog_Execution_26_Tasks.md`
- **Why misaligned:** it cites `src/examples/evaluation/e12_backend_comparison.cpp` (does not exist) and `OptimalSliceEvaluator.cpp:450` (file has 415 lines), and claims `-Wpedantic`, a 150–300 µs re-scope, and backlog tracking of the two red tests.
- **Action:** FIX: append a correction note pointing to this report.

### Good
- `DynamicPartitionController::AdoptTreeChildBounds` change is behaviour-preserving (`src/neural/DynamicPartitionController.cpp:441-459`).
- `ReportExporter.hpp` now reuses `AutomatedReportExporter.hpp` types; syntax-checks clean.
- Viewer presets: one `Update()` per frame, header documents the contract (`ViewerPresets.hpp:125-136`).
- `nosp_warnings` interface target keeps third-party code out of `-Werror` (`CMakeLists.txt:72-84`).
- Build scripts delegate to `cmake --preset release`; lint 4/4 pass.

## Prioritized Action List
1. B1: move the nesting guard below the delegation; add an assert-enabled regression target.
2. B2: capture the radius before the move; re-run the two suites.
3. B3: datagen smoke safety + cleanup + CTest.
4. W3/W2: correct the backlog ticks and the depth-sweep docs.
5. W1: exact-probe coherence guard + near-miss test.
6. W4, W5, W6, M2.

## Assumptions & Limits
- R20, R23, R24, R26 were checked by spot read only; their suites were not re-run in this pass.
- MSVC was not available; all compilation evidence is MinGW g++ 16.
- B3 is static (no datagen run was performed before the fix).
- Score counts R17/R18 as missed because the claim under audit is the parent tick, not the underlying code (which their own 2026-10-08 re-audits grade GOOD).

## Fix Status (2026-10-13, same session)
All items below are tagged `(not sure need supervision and confirmation once done)` in `.ignore/todo/todo.md` §L.
| Finding | Status | Verification |
|---|---|---|
| B1 nesting guard | FIXED | new `build_nesting_guard` (NDEBUG undefined); red on HEAD builder (assert, exit 127), green after |
| B2 radius after move | FIXED | `inference_rebuild_model`, `verify_nosp_ex_inference_rebuild` 2/2 green (were red) |
| B3 datagen smoke | FIXED | new `datagen_smoke_guard` (4 scenarios); pre-fix binary deleted a sentinel file |
| W1 coherence guard | FIXED | exact `GenerateRayGrid` probe; near-miss/aspect/jitter cases in `optimal_slice_evaluator` |
| W2 depth sweep | PARTIAL | tick reverted; plan §1.2 + docstring corrected; real-bunny re-measure still open |
| W3 backlog ticks | FIXED | parents re-opened/annotated; 3 root `*_out.txt` deleted; harness steps marked N/A |
| W4 offline fatal + lint | FIXED | offline configure stops with the named message; `benchmark_option_lint` in CTest |
| W5 usable-root copies | FIXED | both suites use `HasUsableRoot` |
| W6 smoke artefact | FIXED | citation states artefacts not retained |
| M1 legacy exporter | OPEN | needs user decision (delete vs. wire into a test) |
| M2 prior audit | FIXED | correction section appended |

Full verification: `cmake --build build -j8` exit 0 (1046 targets, no errors/warnings); `ctest --test-dir build -j4` **142/142 passed** (182.7 s).
