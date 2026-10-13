# Implementation Plan: ViewerPresets API/Contract Defects

**Feature Name:** `viewer-presets-api-defects`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `include/nosp/render/ViewerPresets.hpp` (frame-recipe and hotkey contract comments)
- `src/render/ViewerPresets.cpp` (`HandleGlobalInput` key branches, `Update`)
- `src/render/ViewerPresetsDemo.cpp` (split-call workaround removal)
- `tests/render/test_viewer_presets.cpp` (regression: single-recipe update path)
**Architectural References:**
- Backlog entry: `viewer-presets-api-defects` in `.ignore/todo/todo.md`, mirrored in `.ignore/todo/todo_raylib_integration.md`
- Plan Prompt STEP 2 (backlog linking & traceability): `.agents/plan_prompt.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
`ViewerController::Update()` internally calls `HandleGlobalInput()` (`src/render/ViewerPresets.cpp:264-269`, call at line 265), so the natural "HandleGlobalInput() then Update()" recipe double-fires every hotkey: SPACE/H/G toggle twice (net no-op), TAB cycles twice, R bumps capture twice. The demo already carries a hand-rolled split-call workaround (`src/render/ViewerPresetsDemo.cpp:340-352`) with a long apology comment to avoid the double fire. Independently, `include/nosp/render/ViewerPresets.hpp:134` documents hotkeys "(TAB, 1-3, SPACE, H, G, M, R)" but `HandleGlobalInput()` has no `KEY_M` branch anywhere in `src/render`.

### 1.2 Scope
- Establish exactly one documented frame recipe that fires each hotkey once, and document it on both `Update()` and `HandleGlobalInput()`.
- Make the header's documented key set byte-match the implemented key branches.
- Revert `nosp_viewer_presets_demo` to the public `controller.Update(dt, camera)` recipe.

### 1.3 Non-Goals
- No new hotkey feature: scoped assumption — the `M` mismatch is resolved by fixing the doc comment, not by inventing unspecified behavior (assumption noted per plan directive).
- No change to preset-specific `HandleInput()` behavior, no CMake or test-target changes.

## 2. Architectural Principles & Golden Rules
- **Single frame recipe:** callers run `ViewerController::Update()` exactly once per frame; `HandleGlobalInput()` is never combined with it in the same frame.
- **Header is the contract:** doc comments enumerate exactly the implemented `KEY_*` branches — nothing more, nothing less.
- **Headless safety preserved:** the input pass keeps its `IsWindowReady()` early-out (`src/render/ViewerPresets.cpp:230-232`).
- **No behavior drift:** reverting the demo must be behavior-preserving (the split call is order-identical to `Update()`).

## 3. Already-Implemented / Baseline State
- `Update()` body = `HandleGlobalInput()` + active preset `Update()` (`src/render/ViewerPresets.cpp:264-269`).
- `HandleGlobalInput()` (`:229-262`) handles TAB, ONE, TWO, THREE, SPACE, H, G, R, then `active->HandleInput()`; grep finds no `KEY_M` in `src/render`.
- `ViewerPresets.hpp:125-126` documents `Update()` as "Update active preset and process inputs"; `:134-135` lists "(TAB, 1-3, SPACE, H, G, M, R)".
- Demo workaround at `ViewerPresetsDemo.cpp:340-352` plus supporting comments at `:10-16` and `:299-304`; this is the repo's only external `HandleGlobalInput()` call site.
- `tests/render/test_viewer_presets.cpp:82-99` (`TestHeadlessUpdateAndDrawSafety`) calls `controller.Update(0.016f, cam)` headlessly — unaffected by either fix.
- Mirror mismatch: the master entry lists three sub-tasks, the sub-category mirror lists two (demo revert exists only in the master); one plan covers all three.

## 4. Staged Implementation Breakdown

### Stage 1: Contract Decision & Header Documentation
- **Stage 1, Item 1:** (`viewer-controller-input-double-run`, decision) Adopt "call `Update()` alone" as the recipe: `Update()` owns the input pass; record in the plan's execution notes that the alternative (splitting input out of `Update()`) was rejected because it moves the double-fire hazard to every caller instead of removing it.
- **Stage 1, Item 2:** Rewrite `ViewerPresets.hpp:125-135`: `Update()` doc states it performs the global-input pass once per frame; `HandleGlobalInput()` doc states it is exposed for split/headless recipes and must not be combined with `Update()` in the same frame (Raylib latches `IsKeyPressed()` for the whole frame).
- **Stage 1, Item 3:** (`viewer-presets-m-hotkey-doc-mismatch`) Remove `M` from the documented list so the comment matches the implemented branches (TAB, 1-3, SPACE, H, G, R).

### Stage 2: Call-Site Convergence
- **Stage 2, Item 1:** (`viewer-presets-demo-input-revert`) Replace `ViewerPresetsDemo.cpp:349-352` with a single `controller.Update(dt, camera)` call; delete the workaround comment block at `:340-348` and update the stale comments at `:10-16` and `:299-304`.
- **Stage 2, Item 2:** Repo-wide grep for `HandleGlobalInput` — expected steady state: header declaration, definition, the internal call inside `Update()`, and no demo/test call sites.

### Stage 3: Verification
- **Stage 3, Item 1:** Build `nosp_viewer_presets_demo` and `nosp_viewer_presets_tests`; run the demo with `--smoke` and confirm the clean-exit `SMOKE OK` path (all three presets round-robin).
- **Stage 3, Item 2:** Full `ctest` from the build tree — `viewer_presets` suite green, no new failures.
- **Stage 3, Item 3:** Contract greps: documented key list equals implemented `KEY_*` branches (no `M` unless implemented); zero `HandleGlobalInput` references remain in `src/render/ViewerPresetsDemo.cpp`.

## 5. Definite Acceptance Criteria
1. A single documented frame recipe (`controller.Update(dt, camera)`) fires each hotkey exactly once — no caller combines `HandleGlobalInput()` with `Update()` in one frame (`Done when`, part 1).
2. The header comment enumerates exactly the implemented key set: TAB, 1-3, SPACE, H, G, R (M removed or implemented) (`Done when`, part 2).
3. `src/render/ViewerPresetsDemo.cpp` uses the public API directly: zero `HandleGlobalInput` references, one `controller.Update(dt, camera)` per frame (`Done when`, part 3).
4. `nosp_viewer_presets_demo --smoke` prints `SMOKE OK` and the `viewer_presets` CTest suite passes.
