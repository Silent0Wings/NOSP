# Implementation Plan: Strict Warning Flags Enforcement

**Feature Name:** `strict-warning-flags-enforcement`
**Plan Status:** 🟡 Planned
**Target Files:**
- `CMakeLists.txt` (first-party warning flags + errors-as-gate)
- `src/`, `include/nosp/`, `tests/` (warning-clean sweep fallout only)
**Architectural References:**
- Backlog entry: `strict-warning-flags-enforcement` in `.ignore/todo/todo.md` (line 300)
- `.ignore/implementation/plan_view_aligned_depth_slicing.md` (the clean-compilation acceptance criterion this entry enforces)
- `.agents/plan_prompt.md` STEP 1 §6 (acceptance example: zero warnings under MSVC `/W4`)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`plan_view_aligned_depth_slicing` promises "zero warnings under MSVC `/W4` and Clang `-Wall -Wextra`", but the premise of this entry is verified true: `CMakeLists.txt` (1,537 lines) contains no `add_compile_options` and no `target_compile_options` anywhere — first-party code compiles with default flags, so the criterion is neither enforced nor verified. Warnings accumulate silently across `src/`, `include/nosp/`, and `tests/`.

### 1.2 Scope
- Apply `/W4` (MSVC) and `-Wall -Wextra` (Clang/GCC) to first-party targets only; third-party stays excluded via `SYSTEM` includes and non-inheritance.
- Fix every warning the sweep surfaces in first-party code.
- Promote to `/WX` + `-Werror` once clean, so the criterion cannot regress.

### 1.3 Non-Goals
- No `-Werror` on fetched upstream code (Tracy, raylib, Google Benchmark, GoogleTest) — vendored warnings must never enter the repo's budget.
- Distinct from `unit-test-framework` (test harness) and `cmake-target-architecture` (target structure), per the entry's own Note.
- No clang-tidy, no format enforcement, no compiler upgrades.

## 2. Architectural Principles & Golden Rules
- **First-party only:** the flag set attaches to `nosp_*` targets, never to fetched subprojects (directory-scope flags placed before a `FetchContent_MakeAvailable` would leak into it — attach per-target instead).
- **System means silent:** every vendored include directory is `SYSTEM`, so third-party diagnostics never count against the budget.
- **Gate after green:** warnings-as-errors turns ON only after the sweep lands; the escape hatch is documented, not used in CI-less local builds by default.
- **Warnings are defects:** the sweep fixes code, never suppresses wholesale (`#pragma warning`/`-Wno-` only with a written reason).

## 3. Already-Implemented / Baseline State
- Zero warning flags exist today: grep for `add_compile_options|target_compile_options|compile_options` across `CMakeLists.txt` returns nothing (entry premise verified).
- Third-party exclusion is half-done: `SYSTEM` include directories already mark `external/sparse_spatial_hash/include` and `external/bvh/src` (and adapter headers) for `nosp_app` (lines 233–235) and `nosp_benchmark` (lines 289–292), with further `SYSTEM` uses around lines 870 and 1130.
- Google Benchmark is fetched with `BENCHMARK_ENABLE_WERROR OFF` (lines 271–275) specifically so upstream warnings are not errors — precedent for keeping third-party out of the budget; Tracy and raylib are likewise fetched sources.
- The pending `cmake-target-architecture` entry plans an `nosp_warnings` interface target (its `warning-policy` sub-task) — this plan writes the flags so they can later move into that target without semantic change (scoped assumption: this entry lands first per its own Depends-on being unstarted).

## 4. Staged Implementation Breakdown

### Stage 1: Flags Per Toolchain
- **Stage 1, Item 1 (`warning-flags-per-toolchain`):** Attach `/W4 /permissive-` for MSVC and `-Wall -Wextra` for Clang/GCC to every first-party target (`nosp_app`, `nosp_benchmark`, all `nosp_*_tests`, demos, tools) — per-target attachment (helper function or an `nosp_warnings` INTERFACE target) so no fetched subproject inherits them (`warning-flags-per-toolchain`).
- **Stage 1, Item 2:** Audit every `target_include_directories` for vendored paths and confirm they are `SYSTEM`; add `SYSTEM` where a first-party target includes third-party headers without it, so upstream diagnostics stay out of the budget (`warning-flags-per-toolchain`).
- **Stage 1, Item 3:** Document the policy in the `CMakeLists.txt` comment block: which flags, which scope, why third-party is exempt, and how the Stage 3 gate is toggled.

### Stage 2: Warning-Clean Sweep
- **Stage 2, Item 1 (`warning-clean-sweep`):** Configure + build every target with the Stage 1 flags on MSVC `/W4` and Clang `-Wall -Wextra` (whichever toolchains are available), collect the full warning list (`warning-clean-sweep`).
- **Stage 2, Item 2 (`warning-clean-sweep`):** Fix all surfaced warnings across `src/`, `include/nosp/`, and `tests/` — real fixes first; a suppression only with a comment naming the exact warning and reason (`warning-clean-sweep`).
- **Stage 2, Item 3:** Rebuild until the log is verifiably warning-free for first-party translation units on both available toolchains; record the clean log as the baseline.

### Stage 3: Warnings-As-Errors Gate
- **Stage 3, Item 1 (`warnings-as-errors-gate`):** Add `/WX` (MSVC) and `-Werror` (Clang/GCC) for first-party targets, default ON, with a documented `NOSP_WARNINGS_AS_ERRORS` OFF escape hatch for local bring-up (`warnings-as-errors-gate`).
- **Stage 3, Item 2 (`warnings-as-errors-gate`):** Rebuild all targets with the gate ON — full configure + build succeeds; fetched dependencies (raylib, benchmark, Tracy when enabled, GoogleTest when added) still compile untouched (`warnings-as-errors-gate`).
- **Stage 3, Item 3:** Re-verify the criterion that motivated the entry: a fresh build log shows zero warnings under the plan's named flag sets; `ctest --output-on-failure` stays green (warning fixes must be behavior-preserving).

## 5. Definite Acceptance Criteria
1. The project builds with zero warnings under MSVC `/W4` and Clang `-Wall -Wextra`, and those flags are enforced in the build (its `Done when`).
2. Warnings-as-errors is ON by default for first-party targets; the build log with the gate active contains zero warnings and zero errors.
3. No third-party target compiles with the first-party flag set; vendored headers are `SYSTEM`-included and contribute no diagnostics.
4. The sweep changed no behavior: full CTest suite passes after the fixes.
5. The `plan_view_aligned_depth_slicing` clean-compilation criterion is now mechanically verifiable by inspecting one build log.
