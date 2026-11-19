# Implementation Plan: CMake Target Architecture (core library, third-party targets, tools, pinned raylib)

**Feature Name:** `cmake-target-architecture`
**Plan Status:** 🟡 Planned
**Written:** 2026-10-28
**Backlog entry:** `.ignore/todo/todo.md` (`cmake-target-architecture`, Difficulty: Medium, Effort: Low, line ~581, Phase 0/1 build infrastructure)
**Depends on:** `scripts-specialization-scaffolding` (todo line ~527, still `[ ]`; plan `.ignore/implementation/plan_scripts_specialization_scaffolding.md`, Planned). Its C++ directory layout is not required by the CMake steps below, but the owner should confirm the dependency is still wanted.
**Related, already completed (reuse, do not re-implement):**
- `.ignore/implementation/plan_cmake_glob_hygiene.md` (Completed 2026-10-14): the entry-point guard (`NOSP_ENTRY_POINT_SOURCES`, `CMakeLists.txt` L328-411) and `cmake/NospEntryPointGuard.cmake`. Any `nosp_core` split must keep the entry points out of the library.
- `tracy-option-wiring` (already `[x]` in the entry): `CMakeLists.txt` L96-155.

**Target Files:**
- `CMakeLists.txt` (edit; currently 4363 lines).
- `cmake/ThirdParty.cmake` (new): `nosp::octree`, `nosp::bvh`, `nosp::spatial_hash`, `nosp::indexicon` INTERFACE targets with `SYSTEM` include directories.
- `cmake/NospCore.cmake` (new, optional): the `nosp_core` definition if `CMakeLists.txt` would otherwise grow further. Decide at Stage 2, Item 4.
- No source files under `src/` or `include/` change in this plan.

**Architectural References:**
- `.agents/AGENTS.md` (build and warning rules).
- `.ignore/implementation/plan_strict_warning_flags_enforcement.md` (referenced by `CMakeLists.txt` comments at L159 and L189; locate the plan file before executing Stage 2, Item 6).

---

## 1. Problem Statement & Scope

### 1.1 Problem
The entry's goal is one compile of the shared sources and consistent dependency wiring for all targets. Read on 2026-10-28, the state is:

| Entry sub-task | State | Evidence (verified by reading `CMakeLists.txt`) |
|---|---|---|
| `core-library-target` | **Open** | No `add_library(nosp_core ...)` exists. `file(GLOB_RECURSE NOSP_CORE_SOURCES ...)` at L313 is re-used as a source list in at least `nosp_app` (L416-418), `nosp_benchmark` (L490-492), `nosp_view_depth_ab` (L536-538), `nosp_runtime_replay_tests` (L845) and others. Each `.cpp` is therefore compiled once per executable that lists it. |
| `third-party-interface-targets` | **Open** | No `cmake/ThirdParty.cmake` exists (`cmake/` holds `NospEntryPointGuard.cmake`, `NospExamples.cmake`, `examples/`, `scripts/`). Include paths are repeated per target (`nosp_app` L421-435, `nosp_benchmark` L494-503, `nosp_tests` L609-612, and others). |
| `SYSTEM` marking of third-party includes | **Done per target** | `target_include_directories(... SYSTEM ...)` is used on every block above. The entry's requirement is met, but only by repetition. |
| `warning-policy` | **Largely done** | `nosp_warnings` INTERFACE target at L78-91 (`/W4 /permissive-` + `/WX`; `-Wall -Wextra` + `-Werror`). `NOSP_WARNINGS_AS_ERRORS` defaults to **ON** (L41; the entry says "opt-in"). An attach loop (L4163-4213) and a guard (L4218-4246) make every first-party target link `nosp_warnings`. **Gap:** `-Wpedantic` is not in the GCC/Clang list (L85), though the entry asks for it. |
| `tracy-option-wiring` | **Done** | L96-155 (already `[x]`). |
| `tools-targets` | **Partly done** | `nosp_datagen` (L2559) and `nosp_eval` (L3163) exist as their own executables with their own sources. `nosp_eval` links `raylib` (L3175) and `winmm` (L3177), so the entry's "offline tools never need a window" is not met at link level. No reserved `tools` group exists. |
| `pin-raylib-version` | **Open** | `FetchContent_Declare(raylib ... GIT_TAG master)` at L179-186. |
| Include-path drift: `nosp_benchmark` lacks Octree and Indexicon | **Appears resolved; re-verify** | `nosp_benchmark` now lists `external/Indexicon-Spatial-Library-main/indexes` and `external/Octree/include` / `single_include` (L497-499), the same set as `nosp_app` (L424-429). The entry's "Targeted Goals" bullet may be stale. Confirm with a diff of the two lists at execution time. |
| `nosp_warnings` attachment | **Done** | L4163-4246 (see above). |

**Conclusion:** the entry is **not** effectively done. Three sub-tasks are open (`core-library-target`, `third-party-interface-targets`, `pin-raylib-version`), one is partial (`tools-targets`), and `warning-policy` has one missing flag. This plan is therefore written.

### 1.2 Scope
- One `nosp_core` static library compiled once, linked by every executable that today lists `${NOSP_CORE_SOURCES}`.
- `cmake/ThirdParty.cmake` with four INTERFACE targets, consumed by `nosp_core` and the executables.
- Target-scoped include directories (replacing the global `include_directories` at L161-167 for first-party code).
- A named tools group, `pin-raylib-version`, and the `-Wpedantic` decision.

### 1.3 Non-Goals
- No change to any executable's behavior, command-line interface or test expectations.
- No change to the entry-point guard semantics.
- No new third-party dependency and no change to vendored code under `external/`.
- No Raylib upgrade beyond pinning: the tag is chosen by the owner (Q4).

---

## 2. Architectural Principles & Golden Rules
- **Compile each `.cpp` once.** The "Done when" of the entry is a build log showing every `src/` `.cpp` compiled exactly once (per configuration). Check it with the build log, not by assumption.
- **Entry points stay out of the library.** `NOSP_ENTRY_POINT_SOURCES` (L328-354) remains the single list. `nosp_core` is built from `NOSP_CORE_SOURCES` after the existing removal loop (L380-381), so no `main()` enters the library.
- **Target-scoped, not directory-scoped, includes.** `include_directories` at L161-167 leaks into every target created after it, including fetched raylib (L179-186). Moving first-party includes to `nosp_core` PUBLIC and removing the global call is the intent; third-party includes stay `SYSTEM`.
- **Do not change the warning gate silently.** `-Wpedantic` and any default change are owner decisions because they can break the 0-warning gate.

---

## 3. Verified Baseline
- `nosp_warnings`, `NOSP_WARNINGS_AS_ERRORS`, the attach loop and the guard all exist (L41, L78-91, L4163-4246).
- `NOSP_ENTRY_POINT_SOURCES` and the guard exist (L328-411); the glob hygiene plan is Completed.
- `external/` contains `Indexicon-Spatial-Library-main`, `Octree`, `bvh`, `nlohmann`, `onnxruntime`, `sparse_spatial_hash`, `tinybvh`. There is no `external/raylib`; raylib is fetched.
- `tests/NoAllocTestHarness.hpp` and `NoAllocTestHarness.cpp` exist (used by the zero-allocation tests; they must be linked into `nosp_core` consumers that need them, not into `nosp_core` itself, to avoid changing the test link set). Decide at Stage 2, Item 4.
- The global `include_directories(${CMAKE_CURRENT_SOURCE_DIR}/include)` (L161-163) and `include_directories(SYSTEM ${CMAKE_CURRENT_SOURCE_DIR}/external)` (L164-166) are still present.

---

## 4. Staged Implementation Breakdown

### Stage 1: Baseline Capture (no behavior change)
- [ ] **Stage 1, Item 1 (baseline build):** configure and build the current tree with `-DNOSP_WARNINGS_AS_ERRORS=ON` (default) and record: the list of targets, the warning count per target, and the compile count per `.cpp` (from the build log). This is the reference for Stage 3.
- [ ] **Stage 1, Item 2 (include-list diff):** diff the include-directory lists of `nosp_app` (L421-435) and `nosp_benchmark` (L494-503) and of the two `nosp_*_tests` blocks that carry the third-party paths, to confirm or refute the "drift" bullet in the entry.
- [ ] **Stage 1, Item 3 (raylib tag):** resolve the commit of `master` that the current build used (from `build/_deps/raylib-src` if present, otherwise the FetchContent log) so that the pin in Stage 2, Item 8 can be verified against it.

### Stage 2: Targets & Wiring
- [ ] **Stage 2, Item 4 (`core-library-target`):** add `add_library(nosp_core STATIC ${NOSP_CORE_SOURCES})` (after the entry-point removal loop, L380-411), with:
  - `target_include_directories(nosp_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)`;
  - `target_link_libraries(nosp_core PUBLIC raylib PRIVATE nosp_warnings)`;
  - `NOSP_ENABLE_ONNXRUNTIME` definition and `onnxruntime` link as they are today for `nosp_app` (L440-442), conditioned on `NOSP_HAVE_ONNXRUNTIME`;
  - Windows system libraries (`winmm`, L455) propagated as today.
  Then replace `${NOSP_CORE_SOURCES}` in each executable with `nosp_core` (`nosp_app`, `nosp_benchmark`, `nosp_view_depth_ab`, and the test executables that list it). Keep `src/main.cpp`, `src/benchmark/BenchmarkMain.cpp` and the other entry points as their own sources. Decide Q2 (static vs OBJECT library) before the edit.
- [ ] **Stage 2, Item 5 (`third-party-interface-targets`):** create `cmake/ThirdParty.cmake` defining INTERFACE targets `nosp::octree` (`external/Octree/include`, `external/Octree/single_include`), `nosp::bvh` (`external/bvh/src`), `nosp::spatial_hash` (`external/sparse_spatial_hash/include`), `nosp::indexicon` (`external/Indexicon-Spatial-Library-main/indexes`), each with `INTERFACE` `SYSTEM` include directories. `nosp_core` links them PRIVATE. `include(cmake/ThirdParty.cmake)` placed before `add_library(nosp_core ...)`.
- [ ] **Stage 2, Item 6 (`warning-policy` finish):** decide Q3 (`-Wpedantic`). If accepted, add it to the GCC/Clang branch (L85-86) and run Stage 3 to see whether the 0-warning gate holds. Do not change the MSVC branch. Update the comment block (L42-75) to match.
- [ ] **Stage 2, Item 7 (`tools-targets`):** introduce `add_custom_target(nosp_tools)` that depends on `nosp_datagen`, `nosp_eval` and `nosp_pred_eval` (and the other offline tools, listed explicitly, not globbed). Remove the `raylib` link from `nosp_eval` only if its sources compile without raylib headers (check first; Q5). Do not rename any executable: scripts (`scripts/*.ps1`) and the playground depend on the names.
- [ ] **Stage 2, Item 8 (`pin-raylib-version`):** replace `GIT_TAG master` (L182) with a release tag chosen by the owner (Q4). Verify the tag builds the repository's raylib calls (the Stage 1, Item 3 commit is the reference for behavior).
- [ ] **Stage 2, Item 9 (global includes removal):** after Stage 2, Items 4-5 build clean, remove the global `include_directories` at L161-167 and add target-scoped includes to the executables that still need `include/` directly. Confirm no raylib warning regression (raylib is `SYSTEM` via L197).

### Stage 3: Verification
- [ ] **Stage 3, Item 10 (clean configure and build):** clean configure and build of all targets with the default warning gate; zero warnings in first-party code; exit 0.
- [ ] **Stage 3, Item 11 (compile-once check):** from the build log, every `src/**/*.cpp` that is in `NOSP_CORE_SOURCES` appears once as a compile of `nosp_core`, and no executable recompiles it. Entry points appear once in their own target. Script the check as a grep over the build log; store the result beside the baseline.
- [ ] **Stage 3, Item 12 (tests):** `ctest` on the test set recorded in Stage 1, Item 1 gives the same pass/fail set as the baseline. Note the existing `NOSP_BUILD_BENCHMARKS=OFF` configuration still builds (`nosp_view_depth_ab` comment at L531-533 says it must).
- [ ] **Stage 3, Item 13 (no duplicate-definition regressions):** `nosp_core` must not expose `main()` (the existing guard already checks this; keep the guard running).

---

## 5. Definite Acceptance Criteria
1. `add_library(nosp_core ...)` exists; every executable that previously listed `${NOSP_CORE_SOURCES}` links `nosp_core` instead; no first-party `.cpp` is compiled more than once in a configuration.
2. `cmake/ThirdParty.cmake` defines `nosp::octree`, `nosp::bvh`, `nosp::spatial_hash`, `nosp::indexicon` as INTERFACE targets with `SYSTEM` includes, and `nosp_core` consumes them.
3. The global first-party `include_directories` is removed (Stage 2, Item 9) and every target still configures and builds.
4. `raylib` is pinned to a release tag (Stage 2, Item 8).
5. The default configuration builds clean with `NOSP_WARNINGS_AS_ERRORS=ON`, and `NOSP_BUILD_BENCHMARKS=OFF` still configures and builds.
6. The `tools` group target exists and builds the offline CLIs; no executable name changed.

---

## 6. Open Questions (for owner decision)

- **Q1 Dependency on `scripts-specialization-scaffolding`.** The entry lists it, but the CMake changes do not need the C++ directory layout. Keep the dependency (recommended, to avoid two layout changes in flight), or drop it so this entry can proceed?
- **Q2 Library kind.** `STATIC` (recommended; links only what is referenced, but may drop objects that only have static initializers or registration side effects, which must be checked against the test suites) or `OBJECT` (compiles once and is linked by every target, no drop risk, but the object files are linked into each executable again)?
- **Q3 `-Wpedantic`.** The entry asks for `-Wpedantic`; the current GCC/Clang list omits it (L85). Adding it may create new warnings that break the `-Werror` gate. Add it now with a fix pass, or add it behind a separate option?
- **Q4 Raylib tag.** Which release tag? The current build's commit (Stage 1, Item 3) is the safest starting point; the owner picks the release. Note the existing `set(BUILD_EXAMPLES OFF ...)` and `BUILD_GAMES OFF` lines (L184 and the following line) must stay.
- **Q5 `nosp_eval` without raylib.** Does `HeadroomEvaluator` and its dependencies (`src/spatial/DatasetProvenance.cpp`, `src/spatial/HeadroomAudit.cpp`, L3163-3168) reference raylib types? If yes, the `raylib` link stays and the entry's "never need a window" becomes a documentation goal only.
- **Q6 Default of `NOSP_WARNINGS_AS_ERRORS`.** The entry says "opt-in"; the code defaults to ON (L41). Keep ON (current behavior, recommended) and correct the entry wording, or switch to OFF?
- **Q7 Stale entry text.** The entry's "nosp_benchmark lacks Octree and Indexicon" bullet appears already fixed (Stage 1, Item 2 confirms). The owner should approve editing the entry text; this plan does not edit `todo.md`.

---

## 7. Execution Status
- Stage 1: not started (plan only).
- Stage 2: not started.
- Stage 3: not started.
