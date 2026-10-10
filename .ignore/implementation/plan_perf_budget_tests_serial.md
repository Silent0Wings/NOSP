# Implementation Plan: Make perf-budget assertions deterministic under parallel CTest

**Feature Name:** `perf-budget-tests-serial`
**Plan Status:** 🟡 Planned
**Opened:** 2026-10-07 from audit `audits/audit_20261007-123036_...` **W7**. These are pre-existing timing tests; the code they test is unchanged.

**Target Files:**
- `CMakeLists.txt`: `orbit_rig` (`:373`) and `optimal_slice_evaluator` (`:475`) test properties.
- `tests/camera/test_orbit_rig.cpp:467,483`.
- `tests/spatial/test_optimal_slice_evaluator.cpp:568`.
- Any other `CHECK(ms < …)` found by the inventory below.

**Architectural References:** `.ignore/architectural_solution.md` §3.4 (benchmarks belong to the comparison harness, not correctness tests).

---

## 1. Problem Statement & Scope

### 1.1 Problem (measured 2026-10-07, 3 clean full `ctest -j 8` runs on the Release tree)
- **Run 1:** 115/115.
- **Run 2:** `orbit_rig` failed `test_orbit_rig.cpp:483` `CHECK(ms < 5.0)` (10k poses took 5.896 ms).
- **Earlier run:** `optimal_slice_evaluator` failed once.
- Both pass when run alone.
- Wall-clock budgets inside correctness tests are load-dependent. The suite grew from 108 to 115 tests on 2026-10-07, adding parallel load.

### 1.2 Scope
1. **Inventory:** grep `tests/` for wall-clock assertions (`CHECK(.*ms *<`, `sweepMs`, `budget`) and list every site.
2. **Separate the budgets:** split each budget assertion into its own CTest, with label `perf`, property `RUN_SERIAL TRUE` and a best-of-K timing (K = 5). The correctness checks stay in the default parallel run.
3. **Measure, don't guess:** run each `perf` test 20× serially and record min / median / max. Set the budget only where the slack is real; if it is not, raise the budget with the data written down.

### 1.3 Non-Goals
- Optimising OrbitRig or the evaluator.

## 2. Golden Rules
- A correctness test never fails because of machine load.
- Every budget value is backed by recorded measurements.

## 3. Baseline
- `test_orbit_rig.cpp:467` (`ms < 2000.0`, 5k relaxed poses) and `:483` (`ms < 5.0`, 10k poses).
- `test_optimal_slice_evaluator.cpp:568` (`sweepMs < 2.0`).
- No test in the tree uses `RUN_SERIAL` or a `perf` label (grep 2026-10-07).

## 4. Staged Implementation
**Stage 1, Item 1:** Inventory table, recorded in the entry.
**Stage 2, Item 1:** Move the budget checks behind `--perf` arguments (or into separate executables) and register `<name>_perf` tests with `LABELS perf` and `RUN_SERIAL TRUE`.
**Stage 2, Item 2:** Best-of-5 timing helper in the test harness.
**Stage 3, Item 1:** 10 consecutive full `ctest -j 8` runs, 0 failures. Then 20 serial runs of each `_perf` test, with the distribution recorded.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| D | 10× full `ctest -j 8` | 0 failures |
| E | perf distribution | 20 serial runs per budget, recorded |
| G | inventory | no wall-clock assertion left in a non-`perf` test |

## 6. Acceptance Criteria
- The default parallel suite is load-independent (10/10 green).
- The budgets live in serial `perf` tests whose values are backed by measurements.

## 7. Plan Review (2026-10-10, planning pass; no code changed)
- **Inventory (done today, never done before):** 7 wall-clock budgets in 6 files: `tests/camera/test_orbit_rig.cpp:467` (`ms < 2000`), `:483` (`ms < 5.0`), `tests/camera/test_viewpoint_metric_profiler.cpp:433` (`elapsedMs < 1000`), `tests/neural/test_pose_tensor_encoder.cpp:175` (`usPerCall < 1.0`), `tests/neural/test_view_parameter_predictor.cpp:150` (`avgUs < 100`), `tests/spatial/test_optimal_slice_evaluator.cpp:568` (`sweepMs < 2.0`), `tests/spatial/test_split_constrained_builder.cpp:975` (`medianMs < kBudgetMs`, median of 3). Grep false positives (geometry, not time): `tests/render/test_viewpoint_radar.cpp:47`, `tests/spatial/test_plane_retention_probe.cpp:207`. The Target Files list above is incomplete; all 7 sites are in scope.
- **Logic gaps:** `RUN_SERIAL` removes intra-CTest contention only; the "load-independent default suite" claim needs either `-LE perf` for the correctness run or budgets with real measured slack, and the plan must say which. The rule turning 20 serial samples into a budget was unstated; declare it before measuring (recommended: 2 × max of 20 best-of-5 samples, rounded up to one significant figure).
- Each test file owns its `main()` (e.g. `test_orbit_rig.cpp:682`), so a `--perf` argument on the same executable is the lightest split; decide once for all 7. Sub-tasks live in `todo_benchmarking.md`.
