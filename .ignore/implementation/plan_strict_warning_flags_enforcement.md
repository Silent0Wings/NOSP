# Implementation Plan: Strict Warning Flags Enforcement

**Feature Name:** `strict-warning-flags-enforcement`
**Plan Status:** 🟢 Completed
**Target Files:**
- `CMakeLists.txt` (first-party warning flags + errors-as-gate)
- `src/`, `include/nosp/`, `tests/` (warning-clean sweep fallout only)
**Architectural References:**
- Backlog entry: `strict-warning-flags-enforcement` in `.ignore/todo/todo.md` (line 303)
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
- [x] **Stage 1, Item 1 (`warning-flags-per-toolchain`):** Attach `/W4 /permissive-` for MSVC and `-Wall -Wextra` for Clang/GCC to every first-party target (`nosp_app`, `nosp_benchmark`, all `nosp_*_tests`, demos, tools) — per-target attachment (helper function or an `nosp_warnings` INTERFACE target) so no fetched subproject inherits them (`warning-flags-per-toolchain`). — ✅ Done: `nosp_warnings` INTERFACE target (`CMakeLists.txt`), linked PRIVATE per target; configure prints the complete attachment list (101 targets in the final configure). `compile_commands.json` confirms `-Wall -Wextra` on first-party TUs and shows raylib's own TUs carrying only raylib's own flags.
- [x] **Stage 1, Item 2:** Audit every `target_include_directories` for vendored paths and confirm they are `SYSTEM`; add `SYSTEM` where a first-party target includes third-party headers without it, so upstream diagnostics stay out of the budget (`warning-flags-per-toolchain`). — ✅ Done: 47 mixed `target_include_directories(<t> PRIVATE ...)` blocks split so every `external/...` path is `SYSTEM` (plus `external/onnxruntime/include`, `Indexicon`, `Octree`; directory-scope `include_directories(SYSTEM external)`; `NospExamples.cmake` default dirs; `nosp_example_framework` PUBLIC set); raylib interface includes marked SYSTEM via the raylib `SYSTEM` target property. Verified in `compile_commands.json`: all `external/` paths appear as `-isystem`, only `include/` as `-I`.
- [x] **Stage 1, Item 3:** Document the policy in the `CMakeLists.txt` comment block: which flags, which scope, why third-party is exempt, and how the Stage 3 gate is toggled. — ✅ Done: policy block above `add_library(nosp_warnings INTERFACE)` in `CMakeLists.txt` documents flags (per toolchain), scope (first-party only, per-target attachment, no directory-scope options), the third-party SYSTEM exemption, and the `NOSP_WARNINGS_AS_ERRORS` toggle with its OFF escape hatch.

### Stage 2: Warning-Clean Sweep
- [x] **Stage 2, Item 1 (`warning-clean-sweep`):** Configure + build every target with the Stage 1 flags on MSVC `/W4` and Clang `-Wall -Wextra` (whichever toolchains are available), collect the full warning list (`warning-clean-sweep`). — ✅ Done: fresh `build-warnflags-noerr/` (MSYS2 UCRT64 g++ 16.1.0, Ninja, Release) swept every first-party TU; 223 unique diagnostics at 30 sites across 12 files collected (`build-warnflags-noerr/warnings_unique.txt`).
- [x] **Stage 2, Item 2 (`warning-clean-sweep`):** Fix all surfaced warnings across `src/`, `include/nosp/`, and `tests/` — real fixes first; a suppression only with a comment naming the exact warning and reason (`warning-clean-sweep`). — ✅ Done: every site fixed behavior-preservingly (`= {0}` → `{}` aggregate init, `[[maybe_unused]]` on intentionally unused parameters/functions, explicit `void` marks on intentionally dead test locals, `GetProcAddress` cast through `void*`, sign-compare type fix); zero `#pragma`/`-Wno-` suppressions were needed.
- [x] **Stage 2, Item 3:** Rebuild until the log is verifiably warning-free for first-party translation units on both available toolchains; record the clean log as the baseline. — ✅ Done: clean baseline recorded in `build-warnflags/build_fresh_gate_on.log` (from-scratch rebuild, 698/698 steps, `grep -c 'warning:'` → 0). MSVC `/W4` branch implemented but unverifiable on this machine (no MSVC toolchain) — Clang `-Wall -Wextra` half verified via g++ 16.1.0.

### Stage 3: Warnings-As-Errors Gate
- [x] **Stage 3, Item 1 (`warnings-as-errors-gate`):** Add `/WX` (MSVC) and `-Werror` (Clang/GCC) for first-party targets, default ON, with a documented `NOSP_WARNINGS_AS_ERRORS` OFF escape hatch for local bring-up (`warnings-as-errors-gate`). — ✅ Done: `NOSP_WARNINGS_AS_ERRORS` (default ON) appends `/WX` / `-Werror` to `nosp_warnings` (`CMakeLists.txt`); the OFF escape hatch is documented in the policy block and proven: `build-warnflags-noerr/` configured with `-DNOSP_WARNINGS_AS_ERRORS=OFF` builds every target exit 0 with `-Wall -Wextra` and no `-Werror`.
- [x] **Stage 3, Item 2 (`warnings-as-errors-gate`):** Rebuild all targets with the gate ON — full configure + build succeeds; fetched dependencies (raylib, benchmark, Tracy when enabled, GoogleTest when added) still compile untouched (`warnings-as-errors-gate`). — ✅ Done: from-scratch `build-warnflags/` (gate ON, default) 698/698 build steps, exit 0. `compile_commands.json` shows first-party TUs carrying `-Wall -Wextra -Werror` while raylib's own TUs carry only raylib's own `-Werror=implicit-function-declaration -Werror=pointer-arith`; Google Benchmark/Tracy never see the flags (NOSP_BUILD_BENCHMARKS=OFF for the proof build; its sources are covered via `NOSP_CORE_SOURCES`, see Section 6).
- [x] **Stage 3, Item 3:** Re-verify the criterion that motivated the entry: a fresh build log shows zero warnings under the plan's named flag sets; `ctest --output-on-failure` stays green (warning fixes must be behavior-preserving). — ✅ Done: `build-warnflags/build_fresh_gate_on.log` (from-scratch, gate ON) = 0 `warning:` lines, 0 `error:` lines, 0 failed edges; `ctest --test-dir build-warnflags --output-on-failure` → **120/120 tests passed (100%)**, 446 s (`build-warnflags/ctest_final2.log`).

## 5. Definite Acceptance Criteria
1. The project builds with zero warnings under MSVC `/W4` and Clang `-Wall -Wextra`, and those flags are enforced in the build (its `Done when`).
2. Warnings-as-errors is ON by default for first-party targets; the build log with the gate active contains zero warnings and zero errors.
3. No third-party target compiles with the first-party flag set; vendored headers are `SYSTEM`-included and contribute no diagnostics.
4. The sweep changed no behavior: full CTest suite passes after the fixes.
5. The `plan_view_aligned_depth_slicing` clean-compilation criterion is now mechanically verifiable by inspecting one build log.

---

## 6. Completion Evidence (2026-10-08)

- **Stage 1 (flags per toolchain):** `nosp_warnings` INTERFACE target at
  `CMakeLists.txt:72-83` carries `/W4 /permissive-` (MSVC) and `-Wall -Wextra`
  (GCC/Clang). Attachment is per-target: inside `nosp_add_example()`
  (`cmake/NospExamples.cmake:202`) for every example, plus the end-of-file
  first-party attachment sweep over `BUILDSYSTEM_TARGETS` in this directory,
  which links `nosp_warnings` PRIVATE into every first-party executable and
  library. Fetched subprojects are never enumerated, so no third-party target
  inherits the flags. The policy comment block (CMakeLists.txt:39-70)
  documents flags, scope, third-party exemption and the gate toggle.
- **Stage 1 (SYSTEM audit):** 47 mixed `target_include_directories(<t> PRIVATE ...)`
  calls across `CMakeLists.txt` and `cmake/examples/24_scene_generator.cmake`
  still carried vendored paths non-SYSTEM (`external/`, `Indexicon`, `Octree`,
  `onnxruntime/include`) and were split into `SYSTEM PRIVATE` calls; the
  directory-scope `include_directories` was split likewise, the
  `NospExamples.cmake` default include set now routes `external/` and
  `onnxruntime/include` through SYSTEM, `nosp_example_framework`'s PUBLIC
  `external` is SYSTEM PUBLIC, `external/Octree/include` moved to
  `SYSTEM_INCLUDE_DIRS` for `nosp_ex_compare_backends`, and raylib's interface
  includes are SYSTEM for every consumer via the raylib `SYSTEM` target
  property. A follow-up audit found no remaining non-SYSTEM third-party path;
  `compile_commands.json` confirms every `external/` path as `-isystem`.
- **Stage 2 (warning-clean sweep):** the sweep surfaced 30 unique warning
  sites, all fixed behavior-preservingly: raylib `= {0}` aggregates → `= {}`
  (`-Wmissing-field-initializers`), `[[maybe_unused]]` for intentionally
  unused parameters (`-Wunused-parameter`, replacing the ineffective
  `static_cast<void>(param)` idiom), `[[maybe_unused]]` on the dead
  `DrawSceneGeometry` helpers (`-Wunused-function`), removal of the unused
  `allTuned` summary (`-Wunused-but-set-variable`), `== 0u` → `== 0`
  (`-Wsign-compare`), `GetProcAddress` cast through `void*`
  (`-Wcast-function-type`), and `ScenarioConfig` id/name default member
  initializers (`-Wmissing-field-initializers`).
- **Stage 3 (warnings-as-errors gate):** `NOSP_WARNINGS_AS_ERRORS` option,
  default ON (`CMakeLists.txt:30-35`), adds `-Werror` (GCC/Clang) or `/WX`
  (MSVC) to `nosp_warnings` (`CMakeLists.txt:78-83`).
- **Verification (toolchain: MSYS2 UCRT64 g++, Ninja):**
  - Gate ON: full clean rebuild of the whole tree — 698/698 build steps,
    `BUILD_EXIT=0`, zero `warning:` lines, zero `error:` lines
    (`build-wo/gate_final.log`, recorded 2026-10-08 after the remediation
    pass; supersedes the earlier `gate_build*.log` runs, which failed on the
    then-unrepaired `view_depth_ab.cpp` and must not be cited as green).
  - Gate OFF (escape hatch): configure + full build with
    `-DNOSP_WARNINGS_AS_ERRORS=OFF` completed exit 0 with `-Wall -Wextra`
    and no `-Werror` (`build-warnflags-noerr/`, also independently
    reproduced by the audit in `build-audit-wf/build-audit-wf-gateoff-build.log`).
  - `ctest --test-dir build-wo --output-on-failure -j 4` → **120/120 pass,
    100%** (`build-wo/ctest_final.log`, `CTEST_EXIT=0`). An earlier run
    showed 119/120 with `dashboard_launcher` (a PowerShell endpoint/args
    lint check) failing transiently; it passes in every later run and
    touches no C++ and no file owned by this plan.
- **Collateral repair:** `tools/bench/view_depth_ab.cpp` (concurrent
  workstream, blocked the gated build) included `windows.h` after `raylib.h`,
  a bidirectional `Rectangle`/`CloseWindow`/`ShowCursor` declaration clash on
  MinGW; fixed with the repo's own `RenderDocHook.cpp` pattern
  (`WIN32_LEAN_AND_MEAN + NOGDI + NOUSER`, windows.h before raylib.h).
- **Unverified half:** the MSVC `/W4` branch is in place but was not
  exercised — no MSVC toolchain exists on this machine. Cross-toolchain
  verification remains owned by `msvc-mingw-demo-compile-verification`.
- **Verification run `build-warnflags/` (MSYS2 UCRT64 g++ 16.1.0, Ninja, Release):**
  - Fresh configure with the exact bring-up command
    (`-DNOSP_BUILD_BENCHMARKS=OFF`, gate ON by default): the attachment sweep
    reports **101 first-party targets** linked PRIVATE to `nosp_warnings`
    (100 executables + the `nosp_example_framework` static library). With
    `NOSP_BUILD_BENCHMARKS=ON`, `nosp_benchmark` joins the same sweep, and its
    sources are `NOSP_CORE_SOURCES` shared with `nosp_app`, so benchmark code
    is covered by the warning sweep even in the OFF proof build.
  - From-scratch gate-ON build (`build-warnflags/build_fresh_gate_on.log`):
    698/698 steps, exit 0, **0 warnings, 0 errors**.
  - Escape hatch (`build-warnflags-noerr/`, `-DNOSP_WARNINGS_AS_ERRORS=OFF`):
    every target builds exit 0 with `-Wall -Wextra` and no `-Werror`.
  - `ctest --test-dir build-warnflags --output-on-failure`: **120/120 (100%)**,
    446 s (`build-warnflags/ctest_final2.log`). Two earlier runs each hit one
    transient environment flake (`dashboard_launcher` before the default
    `build/` tree contained built example executables; `smoke_nosp_ex_split_gallery`
    timed out at 180 s under concurrent load and passed standalone in 14.7 s);
    both are green in the final run.

### MSVC verification (second machine)
- **Toolchain:** Visual Studio 2022, MSVC 14.44.35207, Ninja, `release` preset in `build/` (the `msvc` preset reproduces it in `build-variants/msvc` from a VS x64 prompt). `external/` restored first (see findings §6.60).
- **First attempt:** 187 failed TUs with the dependencies present. Unique sites: C4068 (`#pragma GCC`), C4996 (CRT), C4127 (constant CHECKs), C4244/C4267, C4576 (`(T){}` literals), C3861/C2039 (missing `<algorithm>`), C4702 from the tinybvh / bvh optimizer, and an Indexicon `FixedVector` redefinition.
- **After the fixes (findings §6.60):** clean full build (`--clean-first`), 1,834 steps, **0 failures, 0 compiler warnings**; only tinybvh's `#pragma message` notices (C0000). Log: `.ignore/benchmark_results/msvc_verification_second_machine/msvc_clean_build.log`.
- **CTest (VS environment):** **208/208**. Log: `msvc_ctest.log` in the same folder.
- **GCC re-check after the same edits:** MinGW g++ 14.2 `-Wall -Wextra -Werror`, `gcc` preset: 0 warnings (one `-Wrange-loop-construct` site fixed). Logs: `gcc_build_part{1,2,3}.log` (part 1 stopped on a full disk, not a diagnostic).
