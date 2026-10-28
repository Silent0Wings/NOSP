# Implementation Plan: Test-Suite Load Flakiness (timing gates, "Not Run" diagnosis, subprocess robustness)

**Feature Name:** `test-suite-load-flakiness`
**Plan Status:** 🟡 Planned
**Target Files:**
- `tests/spatial/test_split_constrained_builder.cpp` (wall-clock budget gate at `:91`, `:935-980`)
- `tests/spatial/test_batch_data_collector.cpp` (subprocess launch of `nosp_datagen` at `:568-640`)
- `CMakeLists.txt` (`add_test` rows `compact_bvh_compressor` `:537`, `split_constrained_builder` `:569`, `viewpoint_metric_profiler` `:586`; test properties)
- `src/benchmark/` (new Google Benchmark case owning the builder latency figure; exact file decided in Stage 2)
- `.ignore/benchmark_results/ctest_load/` (captured `LastTest.log` / `LastTestsFailed.log` evidence)
**Architectural References:**
- `.agents/AGENTS.md` §2 (microbenchmarks run headless via Google Benchmark; profiling phases segregated), §6 (build trees only under `build/` and `build-variants/`)
- `.ignore/architectural_solution.md` §5 Phase 4 (Google Benchmark for isolated Build/Update/Query microbenchmarks)
- Backlog entry: `test-suite-load-flakiness` in `.ignore/todo/todo_raylib_integration.md` (mirrored in `.ignore/todo/todo.md` Phase 3)

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-10)
A full `ctest` run immediately after a full build failed 5/38: `compact_bvh_compressor`, `viewpoint_metric_profiler`, `dynamic_partition_controller` were **Not Run**; `split_constrained_builder` and `batch_data_collector` **Failed**. All five pass in isolation and in a calm full run (39/39).

Three distinct mechanisms, each verified in the working tree:
1. **A contradictory timing gate.** `test_split_constrained_builder.cpp:973` asserts `CHECK(medianMs < kBudgetMs)` with `kBudgetMs = 350.0` (`:91`, comment: "relaxed for CI load"), and `:976` prints the same figure labelled `budget [informational]`. The test fails on a busy machine while telling the reader the number is informational. The geometry under test is a generated vertex grid (`:28`), so the figure characterises a fixture, not the bunny.
2. **A subprocess race.** `test_batch_data_collector.cpp:616` / `:637` run `nosp_datagen` through `std::system`, locating the binary by probing relative paths (`:568-596`). A parallel `ctest -j` can start this test while `nosp_datagen.exe` is still being written or scanned; the non-zero return is reported as a collector failure.
3. **"Not Run" without a recorded cause.** The three "Not Run" tests have no `TIMEOUT`, `DEPENDS` or `FIXTURES_REQUIRED` properties. CTest reports "Not Run" when the executable cannot be started (missing/locked file, missing DLL); the reason is written to `build/Testing/Temporary/LastTest.log` and has never been read.

### 1.2 Scope
- Remove every wall-clock assertion from the CTest suite; move latency figures to Google Benchmark.
- Make subprocess-spawning tests resolve their binary deterministically and skip (not pass) when it is absent.
- Diagnose the "Not Run" trio from `LastTest.log` under reproduced load; fix the cause, not the symptom.
- Prove the fix with three consecutive post-clean-build `ctest -j` runs under induced load.

### 1.3 Non-Goals
- No change to what the builder tests assert about structure (153 builds, `accNodes > 0`, oracle parity).
- No `--repeat until-pass`: retrying hides flakes instead of diagnosing them.
- No new synthetic fixtures. The informational timing row uses the bunny or reports `SKIPPED`.

## 2. Architectural Principles & Golden Rules
- **A CTest asserts machine-independent facts only.** Counts, parity, invariants. Time belongs to Google Benchmark (AGENTS.md §2).
- **Informational means not asserted.** A printed figure labelled informational may never fail a test.
- **A skip is not a pass.** Missing asset or binary → `SKIP_RETURN_CODE` with a message, never exit 0.
- **Diagnose from the log, not from the pattern.** "Not Run" is closed only with the literal reason quoted from `LastTest.log`.
- **Build trees stay in `build/` or `build-variants/<name>/`** (AGENTS.md §7).

## 3. Already-Implemented / Baseline State
- `test_split_constrained_builder.cpp`: 9 sections (`parity-with-traversal`, `sah-quality`, `leaf-termination`, `budget`, …); the budget section sweeps 3 axes × 51 offsets = 153 builds three times and takes the median (`:955-973`).
- `test_batch_data_collector.cpp`: `cli-smoke` section already prints `cli-smoke: skipped (nosp_datagen target not configured)` (`:596`) in one branch, but exits as a pass; it has both a good-path (`:616`) and a bad-path (`:637`) `std::system` call.
- CTest properties in use elsewhere: `TIMEOUT 60/120/300` and `LABELS "lint"` (`CMakeLists.txt:1430-1567`); no `RUN_SERIAL`, `DEPENDS`, `FIXTURES_*` or `SKIP_RETURN_CODE` anywhere yet.
- `tests/NoAllocTestHarness.hpp` exists; Google Benchmark is configured for `nosp_benchmark` (`architectural_solution.md` §5 Phase 4).
- Evidence directory `.ignore/benchmark_results/` is the established home for captured runs.

## 4. Staged Implementation Breakdown

### Stage 1: Evidence Capture (no code change)
- **Stage 1, Item 1:** (`not-run-capture`) `cmake --build build --clean-first`, then immediately `ctest --test-dir build -C Release -j<cores> --output-on-failure`. Copy `build/Testing/Temporary/LastTest.log` and `LastTestsFailed.log` to `.ignore/benchmark_results/ctest_load/run1/`. Quote the "Not Run" reason line for each of the three tests in the backlog entry.
- **Stage 1, Item 2:** (`dll-search-hypothesis`) Run `build/bin/nosp_compact_bvh_compressor_tests.exe`, `nosp_builder_tests.exe`, `nosp_profiler_tests.exe` directly from a fresh shell right after the build; record exit codes. `0xC0000135` → DLL not yet copied; "Access denied" → file lock.
- **Stage 1, Item 3:** (`locked-file-hypothesis`) In the same window, record `Get-MpPreference | Select-Object ExclusionPath` and which process holds the executable (`handle.exe <exe>` or `Get-Process | Where-Object { $_.Modules.FileName -match 'nosp_' }`). The AV hypothesis is confirmed or refuted by this output alone.
- **Stage 1, Item 4:** Repeat Item 1 twice more (`run2/`, `run3/`) so the failure set's variance is recorded before any fix.

### Stage 2: Gate Split (timing → Google Benchmark)
- **Stage 2, Item 1:** (`gate-split`) In `test_split_constrained_builder.cpp` delete `CHECK(medianMs < kBudgetMs)`; keep `CHECK(built == kCandidateCount)` and `CHECK(accNodes > 0)`; keep the informational print; delete `kBudgetMs` or rename it `kReferenceMs` with a comment that it is not asserted.
- **Stage 2, Item 2:** Add `BM_SplitConstrainedBuild_153Candidates` to the Google Benchmark suite under `src/benchmark/` (file chosen to match the existing suite layout). The case loads the bunny through `nosp::render::MeshAsset::LoadBunnyMesh()` when `external/3d/bunny.obj.txt` is present; otherwise it reports `SKIPPED (asset missing)` via `state.SkipWithError` and does not emit a timing row.
- **Stage 2, Item 3:** (`bunny-timing-row`) Record the first bunny measurement (median of 3, machine described) in `.ignore/benchmark_results/ctest_load/builder_latency_bunny.md`; this replaces the 350 ms fixture figure wherever it is quoted.

### Stage 3: Subprocess and Property Robustness
- **Stage 3, Item 1:** (`subprocess-robustness`) `test_batch_data_collector.cpp` reads the `nosp_datagen` path from the environment variable `NOSP_DATAGEN_EXE` (set by CTest through `set_tests_properties(batch_data_collector PROPERTIES ENVIRONMENT "NOSP_DATAGEN_EXE=$<TARGET_FILE:nosp_datagen>")`); the relative-path probing is deleted. If the variable is unset or the file is absent the test prints `SKIPPED: nosp_datagen not available (<reason>)` and returns `77`; CTest gets `SKIP_RETURN_CODE 77`.
- **Stage 3, Item 2:** (`serial-dependency-props`) `batch_data_collector` gets `RUN_SERIAL TRUE` and `DEPENDS` on a fixture test `bin_complete` that asserts every expected `build/bin/*.exe` exists and is openable for read; the three "Not Run" tests get `FIXTURES_REQUIRED bin_complete`. Apply the fix the Stage 1 logs point to (DLL copy ordering via `add_custom_command(TARGET … POST_BUILD)` dependency, or an AV exclusion documented for the user to set).
- **Stage 3, Item 3:** Add `TIMEOUT 120` to the three tests so a hang is reported as a timeout, not a "Not Run".

### Stage 4: Verification
- **Stage 4, Item 1:** (`induced-load-run`) Start a CPU hog on all cores, rebuild clean, run `ctest -j<cores>` three times; archive each `LastTest.log` under `ctest_load/fixed_runN/`. All three green, or every red row has a quoted cause and a matching fix.
- **Stage 4, Item 2:** Calm full run still 100% green; `nosp_benchmark --benchmark_filter=SplitConstrained` produces the bunny row or the SKIPPED line.
- **Stage 4, Item 3:** Grep the test tree for `std::chrono` next to `CHECK(`: zero wall-clock assertions remain in `tests/`.

## 5. Definite Acceptance Criteria
1. No CTest in `tests/` asserts a wall-clock duration; the only timing figure lives in Google Benchmark and is measured on the bunny or reported as SKIPPED.
2. Each of the three "Not Run" tests has its `LastTest.log` reason quoted on the backlog entry, and the fix addresses that reason.
3. `batch_data_collector` resolves `nosp_datagen` from `$<TARGET_FILE>`; absent binary → CTest **Skipped**, never Passed.
4. Three consecutive `ctest -j<cores>` runs immediately after a clean build, under induced CPU load, are green (evidence archived in `.ignore/benchmark_results/ctest_load/`).
5. No root `build-*` folder is created during the work (AGENTS.md §7).
