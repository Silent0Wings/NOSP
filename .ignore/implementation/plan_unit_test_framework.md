# Implementation Plan: Unit Test Framework (GoogleTest + CTest)

**Feature Name:** `unit-test-framework`
**Plan Status:** 🟡 Planned
**Target Files:**
- `CMakeLists.txt` (GoogleTest FetchContent, `gtest_discover_tests` wiring, new test targets)
- `tests/` (new GoogleTest pilot target; `tests/math/`, `tests/fixtures/` directories)
- `tests/NoAllocTestHarness.hpp`, `tests/NoAllocTestHarness.cpp` (formalized as the entry's allocation guard)
- `scripts/run_tests.ps1`, `scripts/run_tests.bat` (new test-entry scripts)
**Architectural References:**
- Backlog entry: `unit-test-framework` in `.ignore/todo/todo.md` (line 211)
- `.agents/AGENTS.md` — "Zero-Allocation in Query & Render Loops" (the rule the alloc guard enforces)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The entry states the repository has no test target; the audit shows that is stale — CTest is already wired (`option(NOSP_BUILD_TESTS ON)` at `CMakeLists.txt:16`, `enable_testing()` at line 308, ~45 hand-registered `add_test` calls) and `tests/` holds 44 framework-free test files. What is missing is exactly the GoogleTest half of the entry: no GoogleTest anywhere, every test file is a hand-rolled `CHECK` macro program with its own `main()`, there is no `tests/fixtures/` golden-fixture loader, and there is no `scripts/run_tests.*` entry point.

### 1.2 Scope
- Fetch GoogleTest via FetchContent behind `NOSP_BUILD_TESTS`, and register GoogleTest suites with `gtest_discover_tests`.
- Confirm/complete the per-module `tests/{math,camera,spatial,neural,render,benchmark}/` layout.
- Formalize the existing `NOSP_EXPECT_NO_ALLOC` harness as the entry's allocation-tracking utility.
- Add a golden-fixture loader under `tests/fixtures/` and a `scripts/run_tests.ps1` / `.bat` pair.

### 1.3 Non-Goals
- No rewrite of the 44 existing framework-free tests (scoped assumption: they keep their own `main()` and stay registered via `add_test`; GoogleTest governs NEW tests).
- No dependency on the pending `cmake-target-architecture` (entry's declared Depends-on) — wiring is directory-scoped and target-agnostic so it survives the future `nosp_core` refactor.
- No coverage tooling, no fuzzing, no CI (none exists).

## 2. Architectural Principles & Golden Rules
- **Tests mirror `src/`:** one module home per test domain; one executable per suite keeps failures attributable.
- **Zero-allocation is testable, not aspirational:** every guard-enabled target links the harness TU exactly once (ODR contract already documented in `CMakeLists.txt`).
- **Offline-safe configure:** GoogleTest fetch mirrors the existing pinned-FetchContent pattern (Tracy/benchmark), with no network when the dependency is already populated.
- **English only; reference hygiene; no behavior change to production code.**

## 3. Already-Implemented / Baseline State
- `enable_testing()` and ~45 `add_test(NAME ... COMMAND nosp_*_tests)` registrations already exist; test executables are one-per-file with their own `main()` (pattern documented at `CMakeLists.txt:336`).
- Test layout: `tests/camera/`, `tests/spatial/`, `tests/neural/`, `tests/render/`, `tests/benchmark/` exist and mirror `src/`; `tests/math/` does not exist yet.
- Allocation guard already exists: `tests/NoAllocTestHarness.hpp` defines `NOSP_EXPECT_NO_ALLOC(statement)` with failure counting, `tests/NoAllocTestHarness.cpp` holds the counters/replacement operators, and `tests/test_noalloc_harness_multitu.cpp` proves the multi-TU ODR contract (`CMakeLists.txt:310-321`).
- Zero GoogleTest/Catch2 references in `CMakeLists.txt` or `tests/` (grep verified) — `gtest-fetch` sub-task is untouched.
- `tests/fixtures/` does not exist (`golden-fixture-loader` untouched); `scripts/run_tests.ps1` / `.bat` do not exist (`script-integration` untouched).
- Example baseline harness style: `tests/camera/test_orbit_rig.cpp` line 4 — "Self-contained harness: no test framework dependency."

## 4. Staged Implementation Breakdown

### Stage 1: GoogleTest Fetch & Layout
- **Stage 1, Item 1 (`gtest-fetch`):** Add a pinned `FetchContent_Declare(gtest ...)` block guarded by `NOSP_BUILD_TESTS` (default ON), following the existing Tracy/benchmark FetchContent pattern; keep upstream warnings out of the first-party budget (`gtest-fetch`).
- **Stage 1, Item 2:** Wire registration: `enable_testing()` already present; add a small helper that pairs `add_executable` + `gtest_discover_tests` for GoogleTest targets, while legacy targets keep plain `add_test` (`gtest-fetch` completion).
- **Stage 1, Item 3 (`test-layout`):** Audit the five existing module folders against `src/`; create `tests/math/` now so `core-geometry-math` has a home; record the one-suite-one-executable convention in a `tests/README` note or the CMake comment block (`test-layout`).

### Stage 2: Alloc Guard, Fixtures, Pilot Suite & Script
- **Stage 2, Item 1 (`alloc-guard-utility`):** Formalize `tests/NoAllocTestHarness.hpp` as the entry's allocation-tracking utility: document that `NOSP_EXPECT_NO_ALLOC` enforces the AGENTS.md zero-allocation rule for `Query()`, the encoder, and the inference path, and that each guard-enabled target compiles `tests/NoAllocTestHarness.cpp` exactly once (`alloc-guard-utility`).
- **Stage 2, Item 2 (`golden-fixture-loader`):** Create `tests/fixtures/` and a small loader helper (read a fixture mesh plus expected outputs into plain structs, no allocations in the tested code path); back it with the first fixture set and use it from at least one test (`golden-fixture-loader`).
- **Stage 2, Item 3:** Add a GoogleTest pilot suite (one new executable) proving the Stage 1 wiring end-to-end: normal assertions plus a deliberate heap-allocation inside `NOSP_EXPECT_NO_ALLOC` that the guard must catch (the entry's negative case).
- **Stage 2, Item 4 (`script-integration`):** Add `scripts/run_tests.ps1` and `scripts/run_tests.bat` following the existing script conventions (configure, build, then `ctest --output-on-failure`, non-zero exit on failure) (`script-integration`).

### Stage 3: Verification
- **Stage 3, Item 1:** Run `ctest --output-on-failure` — all ~45 existing tests plus the new GoogleTest pilot green; record the test count.
- **Stage 3, Item 2:** Prove the alloc guard fires: the deliberately allocating snippet is caught and reported (test passes BECAUSE the guard detected the violation), and a non-allocating block passes.
- **Stage 3, Item 3:** Run `scripts/run_tests.ps1` and `scripts/run_tests.bat` from the repository root; both exit 0. Verify a clean configure with `NOSP_BUILD_TESTS=OFF` still succeeds (no test wiring leaks into the production build).

## 5. Definite Acceptance Criteria
1. `ctest --output-on-failure` runs green, including one deliberately allocating snippet that the alloc guard catches (its `Done when`).
2. GoogleTest is fetched at a pinned version behind `NOSP_BUILD_TESTS`, and at least one suite is registered via `gtest_discover_tests`.
3. `tests/{math,camera,spatial,neural,render,benchmark}/` all exist and mirror `src/`.
4. `tests/fixtures/` exists with a loader used by at least one test; `scripts/run_tests.ps1` and `.bat` both work from the repository root.
5. `NOSP_BUILD_TESTS=OFF` configures and builds with zero test wiring; no existing test target regressed.
