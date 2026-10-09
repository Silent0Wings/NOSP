# Implementation Plan: Route OrbitRigDemo Failure Through Full Teardown

**Feature Name:** `orbit-rig-demo-early-return-skips-teardown`
**Plan Status:** 🟢 Completed
**Target Files:**
- `src/camera/OrbitRigDemo.cpp`
**Architectural References:**
- Backlog entry: `orbit-rig-demo-early-return-skips-teardown` — `.ignore/todo/todo.md` line 596
- `.agents/AGENTS.md`, "C++20 & Raylib Code Quality Standards" §3 (RAII & Resource Management: deterministic `Unload*` / `CloseWindow` cleanup on every exit path)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`src/camera/OrbitRigDemo.cpp` returns `1` from INSIDE the frame loop when pose regeneration yields no poses (`if (poses.empty()) return 1;` in the regenerate branch), skipping `UnloadModel(bunnyModel)` and `CloseWindow()` — a GPU/window resource leak that violates the strict-RAII invariant. The `--smoke` path presses no keys, so regeneration never triggers there and the hole is untestable through the existing smoke gate: an untested clean-shutdown path.

### 1.2 Scope
- `route-failure-through-teardown`: replace the in-loop `return 1` with a failure flag + `break`, then return non-zero after the normal teardown block, suppressing the `SMOKE OK` marker on that path.
- Guarantee: every exit path after `InitWindow` runs the full `UnloadModel`/`CloseWindow` teardown.

### 1.3 Non-Goals
- No change to pose generation, input handling, HUD, or the smoke frame-count convention.
- No new CLI flags or tests beyond the existing smoke gate; no change to other demos.

## 2. Architectural Principles & Golden Rules
- **RAII discipline (AGENTS.md §3):** exactly one teardown block after `InitWindow`; every failure exits through it, never around it.
- **Single exit funnel:** the loop can `break`, but `return` happens only after `UnloadModel` + `CloseWindow`.
- **Markers are earned:** `SMOKE OK` prints only on a genuine successful clean shutdown.
- **Minimal diff:** one flag, one break, one guarded marker — no restructuring of the demo.

## 3. Already-Implemented / Baseline State
- `src/camera/OrbitRigDemo.cpp` structure today: early `if (poses.empty()) return 1;` BEFORE `InitWindow` (legitimate — no resources yet, stays as-is); `InitWindow` -> frame loop -> `UnloadModel(bunnyModel); CloseWindow();` -> `if (smokeFrames > 0) printf("SMOKE OK")` -> `return 0`.
- The defect: the regenerate branch inside the loop (`poses = OrbitRig::Generate(...); if (poses.empty()) return 1;`) returns before teardown; it is the only `return` between `InitWindow` and `CloseWindow`.
- Smoke parsing already exists (`--smoke <frames>`, non-positive clamped to 1 frame, loop `break` on frame count); CTest registers `smoke_nosp_orbit_demo` running `--smoke 30` with `TIMEOUT 120` and `PASS_REGULAR_EXPRESSION "SMOKE OK"` (`CMakeLists.txt` demo smoke block).
- Because smoke mode never presses keys, the degenerate-pose branch is unreachable under the current test — this entry fixes the control flow and verifies it structurally rather than by inventing a key-simulation harness.

## 4. Staged Implementation Breakdown

### Stage 1: Audit & Failure Flag
- **Stage 1, Item 1:** Enumerate every `return` between `InitWindow` and `CloseWindow` in `src/camera/OrbitRigDemo.cpp` and confirm the pre-`InitWindow` empty-poses return is outside the windowed region (it stays).
- **Stage 1, Item 2:** Introduce `bool failed = false;` alongside the frame counter, before the loop (`route-failure-through-teardown`).

### Stage 2: Route Failure Through Teardown
- **Stage 2, Item 1:** Replace the in-loop `if (poses.empty()) return 1;` with `failed = true; break;` so the loop exits to the normal teardown block (`route-failure-through-teardown`).
- **Stage 2, Item 2:** After `UnloadModel(bunnyModel); CloseWindow();`, make the single decision point: `if (failed) return 1;` (route-failure-through-teardown).
- **Stage 2, Item 3:** Guard the marker: print `SMOKE OK` only when `!failed && smokeFrames > 0`, so the degenerate path exits non-zero without the marker (`route-failure-through-teardown`).

### Stage 3: Verification
- **Stage 3, Item 1:** Grep gate — no `return` statement appears between the `InitWindow` call and the `CloseWindow` call (the only returns are the pre-window one and the post-teardown ones).
- **Stage 3, Item 2:** Rebuild the target with zero warnings; run `ctest -R smoke_nosp_orbit_demo` (30 frames, `SMOKE OK`, within the 120 s timeout).
- **Stage 3, Item 3:** Inspect the failure path end-to-end (flag set -> break -> unload -> close -> return 1, no marker) and record the inspection in the plan's execution status, since smoke cannot reach the branch.

## 5. Definite Acceptance Criteria
1. No `return` statement exists between `InitWindow` and `CloseWindow` in `src/camera/OrbitRigDemo.cpp` — the entry's Done-when clause 1, grep-verifiable.
2. The degenerate-pose path exits non-zero AFTER `UnloadModel` + `CloseWindow` and prints no `SMOKE OK` — Done-when clause 2, satisfied by the single success-gated exit point.
3. `smoke_nosp_orbit_demo` CTest passes (exit 0, `SMOKE OK` within timeout) and the demo compiles with zero warnings.
4. The pre-`InitWindow` empty-poses return remains (no teardown needed before resources exist) and no other behavior of the demo changes.

---

## 5.1 Execution Status (verified)

- **Stage 1:** `bool failed = false;` declared next to `int frameIdx = 0;` before the loop; the pre-`InitWindow` empty-poses `return 1` confirmed outside the windowed region and left as-is.
- **Stage 2:** In-loop `if (poses.empty()) return 1;` replaced with `failed = true; break;` (inside the `regenerate` branch, before any `BeginDrawing`). After the loop: `bunnyModel.Reset()` (explicit `UnloadModel`; the RAII destructor then no-ops) → `CloseWindow()` → `if (failed) return 1;` → `SMOKE OK` gated by `!failed && smokeFrames > 0`.
- **Stage 3, Item 1 (grep gate): PASS** — the only `return`s before `CloseWindow` are the two pre-`InitWindow` ones (bunny-unavailable `return 2`, empty-poses `return 1`); no `return` exists between `InitWindow` and `CloseWindow`.
- **Stage 3, Item 2:** PASS — `cmake --build build --target nosp_orbit_demo` compiles with zero warnings (Ninja/Release); `ctest -R smoke_nosp_orbit_demo` passed 1/1 in 2.25 s (limit 120 s), `SMOKE OK` matched.
- **Stage 3, Item 3 (failure-path inspection, unreachable via smoke): PASS** — regenerate key → `poses.empty()` → `failed = true` → `break` exits the loop before `BeginDrawing` (no unbalanced draw state) → `bunnyModel.Reset()` runs `UnloadModel` exactly once → `CloseWindow()` → `if (failed) return 1;` exits non-zero *before* the `SMOKE OK` block, so no marker prints on the failure path.

