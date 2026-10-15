# Implementation Plan: Diagnose and Eliminate the Metrics Collector Order Flake

**Feature Name:** `metrics-collector-order-flake`
**Plan Status:** 🟢 Closed 2026-10-14: unreproducible (acceptance criterion 1)
**Target Files:**
- `tests/benchmark/test_metrics_collector.cpp` (the flaking suite)
- `src/benchmark/MetricsCollector.cpp` (only if the diagnosis points at production code)
**Architectural References:**
- Backlog entry: `metrics-collector-order-flake` in `.ignore/todo/todo.md` (line 1606)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`tests/benchmark/test_metrics_collector.cpp` failed once in a full parallel `ctest --test-dir build -C Release` sweep (2026-10-06 ~04:0x) but passed standalone immediately afterwards and in the full re-run (57/57). The failing assertion was never captured, so the entry is an open order- or shared-state-dependent flake: a test that fails once in a sweep without a recorded cause erodes trust in every green sweep.

### 1.2 Scope
- First **verify against the current tree** (the backlog's own warning: the benchmark area was under active concurrent modification when this surfaced — it may already be resolved).
- Reproduce or rule out the flake under the same conditions (full parallel sweep), identify the exact assertion or mechanism, and fix it deterministically.
- Keep the test enabled — no disabling, no label-exclusion.

### 1.3 Non-Goals
- No weakening of the deterministic math assertions (mean/stdDev/percentile exact-value checks) — only a proven-flaky, environment-dependent check may be adjusted.
- No refactor of `MetricsCollector` production semantics unless Stage 1 proves the defect is there.
- No CTest scheduling changes (serializing the suite is not a fix).

## 2. Architectural Principles & Golden Rules
- **Diagnose before fixing:** the failing assertion must be observed (reproduction) or the specific mechanism proven — no speculative hardening of everything.
- **Determinism over timing luck:** assertions on wall-clock or OS counters must hold under parallel load, or not be asserted at all.
- **Order independence is the property under test:** the suite must pass standalone, in any order, and in a full parallel sweep.
- **Test stays enabled** — the Done-when requires deterministic green, not absence.
- **Reference hygiene; English only.**

## 3. Already-Implemented / Baseline State
- The suite (259 lines) is self-contained: eight `Test*` functions, local `MetricsCollector` instances, no file I/O, no cross-test globals. `main()` prints `Summary: N checks, M failures` and returns 1 on any failure.
- `src/benchmark/MetricsCollector.cpp` contains no function-local statics or singleton state (grep-verified); `ScopedStopwatch` (`include/nosp/benchmark/MetricsCollector.hpp` lines 140-156) uses `std::chrono::steady_clock`.
- Environment-sensitive assertions (the plausible flake surface): `TestMemoryFootprintQuery` (`GetProcessMemoryInfo` working-set values, `peak >= current` on `_WIN32`) and `TestScopedStopwatch` (5 ms `sleep_for`, asserts elapsed > 1000 µs). The remaining assertions compare deterministic arithmetic against exact constants.
- Registration: `add_test(NAME metrics_collector COMMAND nosp_metrics_collector_tests)` (`CMakeLists.txt` line 1276), no special properties; the binary links `raylib` and `src/benchmark/MetricsCollector.cpp`.
- The historical failure output was not recorded in the backlog — Stage 1 must capture it or prove it unreproducible on the current tree.

## 4. Staged Implementation Breakdown

### Stage 1: Reproduction & Diagnosis
- **Stage 1, Item 1:** Re-verify against the current tree (the entry's Note): build, then run the suite standalone and the full parallel sweep at least 3 times; if it no longer reproduces, record that fact with the exact commands and counts as the working hypothesis baseline.
- **Stage 1, Item 2:** Hammer the flake under sweep-like load: `ctest --test-dir build -C Release -R metrics_collector --repeat until-fail:100` plus repeated full `-j` sweeps; capture the verbatim `FAIL <file>:<line>` diagnostic of any failure (the `CHECK` macro prints file, line, and expression).
- **Stage 1, Item 3:** Classify the observed failure: (a) an environment-dependent assertion (memory footprint / stopwatch margins under CPU contention), (b) genuine shared state (none found in Stage audit — re-check if evidence says otherwise), or (c) harness/infrastructure (test binary startup contention) rather than an assertion.

### Stage 2: Targeted Fix
- **Stage 2, Item 1:** Fix exactly the classified cause: for an OS-counter or timing assertion, restate it as an invariant that parallel load cannot violate (or drop the load-sensitive half while keeping the meaningful half); for production-state findings in `src/benchmark/MetricsCollector.cpp`, remove the state without changing measured-metric semantics.
- **Stage 2, Item 2:** Add a short comment at the fixed assertion naming why it was order-sensitive, so the regression is documented at the site (the repo's established pattern for trap comments).

### Stage 3: Verification
- **Stage 3, Item 1:** 100 consecutive standalone repetitions (`--repeat until-fail:100`) green.
- **Stage 3, Item 2:** 10 consecutive full parallel `ctest --test-dir build -C Release` sweeps green with `metrics_collector` enabled — the entry's Done-when.
- **Stage 3, Item 3:** Confirm no assertion count was silently lost: the suite's final `Summary:` check count is unchanged from the Stage 1 baseline except where the fix explicitly documents a change.

## 5. Definite Acceptance Criteria
1. The exact failure mechanism is either observed and captured verbatim, or the flake is shown unreproducible across the Stage 1 repetition budget with that negative result recorded in the entry.
2. Repeated full `ctest` sweeps pass deterministically with the test enabled — the entry's Done-when, measured as 10 consecutive full parallel sweeps (Stage 3, Item 2) plus 100 standalone repeats.
3. The fix touches only the diagnosed cause: deterministic math assertions keep their exact-value checks, and the suite's check count does not silently shrink.
4. `metrics_collector` remains registered in CTest with no skip, label exclusion, or serial-only workaround.

## 6. Plan Review (2026-10-10, planning pass; no code changed)
- Method sound; baseline stale: registration is `CMakeLists.txt:2206` (not `:1276`), suite is 115+ tests (not 57). The two environment-sensitive assertions (`elapsedUs > 1000` after a 5 ms sleep; `peak >= current` from one `GetProcessMemoryInfo` call) cannot fail under load, so Stage 1, Item 3 must also consider harness-level causes (start-up contention, timeout, exit code) and the reproduction must record the CTest status, not only `FAIL file:line`. If 100 standalone repeats + 10 full sweeps stay green, close as unreproducible on the recorded tree sha (acceptance criterion 1 allows it).
- Sub-tasks live in `todo_benchmarking.md`.

---

## Execution log (2026-10-14)

**2026-10-14 result: NOT reproduced.** `ctest -R ^metrics_collector$ --repeat until-fail:100`: **100/100 passed** (2.1 s). Full `ctest -C Release -j 8 --timeout 900` sweeps on `729d36d` + this session's uncommitted changes: **10/10 with `metrics_collector` passing** (97-117 s each; 9 of 10 sweeps fully green; sweep 6's one failure was `playground_integrity_selftest`, caused by this session editing `playground/_shared/*.py` mid-run, which the timestamps confirm (sweep start 17:30:33, `pipeline.py` saved 17:30:51); it passed in sweeps 7-10 and standalone). No assertion was changed and no check count shrank (the suite stays at 144 tests). The two environment-sensitive lines named in the plan review (`:113-116` sleep/elapsed, `:103` peak >= current) cannot fail under load, as argued there; the original 2026-10-06 failure stays unexplained and was most likely a harness or concurrent-modification event (the area was being edited at the time, per the entry's own note).

- Commands: `ctest --test-dir build -C Release -R "^metrics_collector$" --repeat until-fail:100 --output-on-failure`; `ctest --test-dir build -C Release -j 8 --output-on-failure --timeout 900` ×10 (logs `sweep1..10.log` in the session scratchpad, not kept).
- Load during the sweeps: the normal 8-way parallel suite; sweeps 1-4 overlapped other builds only partly (see `todo_benchmarking.md`).
- Lesson for any future sweep: do not edit `playground/_shared/*.py` while `playground_integrity_selftest` runs, because it hashes that code twice.
