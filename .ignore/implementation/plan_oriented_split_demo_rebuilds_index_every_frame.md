# Implementation Plan: Dirty-Flag Guard for OrientedSplitDemo's Per-Frame Index Rebuild

**Feature Name:** `oriented-split-demo-rebuilds-index-every-frame`
**Plan Status:** 🟢 Completed
**Target Files:**
- `src/spatial/OrientedSplitDemo.cpp`
**Architectural References:**
- Backlog entry: `oriented-split-demo-rebuilds-index-every-frame` — `.ignore/todo/todo.md` line 604
- `.agents/AGENTS.md`, "C++20 & Raylib Code Quality Standards" §1 (Zero-Allocation in Query & Render Loops: no heap-allocating work in per-frame paths; reserve once, clear each frame)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`src/spatial/OrientedSplitDemo.cpp` calls `BuildFrame(...)` + `oriented.SetOrientation(normal)` + `oriented.Build(boxes)` unconditionally at the top of EVERY render frame, although its own comment says "Rebuild the oriented frame + index whenever the normal changed". A full index rebuild performs heap allocations in the render loop — violating the zero-allocation invariant — even when no key changed the normal (and an idle `--smoke` run rebuilds on every one of its N frames).

### 1.2 Scope
- `dirty-flag-rebuild`: set a `normalDirty` flag from the Q/E/W/S handlers (and R reset) plus the first frame; call `BuildFrame`/`SetOrientation`/`Build` only when it is set.
- `reserve-query-buffers`: confirm `visible`/`visibleFlag` are reserved once outside the loop and keep it that way.

### 1.3 Non-Goals
- No changes to `OrientedIndex` / `PCAOrientedIndex` internals, the camera orbit controls, TAB/B view toggles, or the drawing code.
- No allocation-guard harness inside the demo — verification is the rebuild counter plus the existing smoke gate.
- No changes to other demos or to `CMakeLists.txt`.

## 2. Architectural Principles & Golden Rules
- **Rebuild on change, not on tick:** state mutations (yaw/pitch/reset/first frame) mark dirty; steady-state frames only re-query and re-draw.
- **Zero allocation in the steady state (AGENTS.md §1):** the per-frame loop keeps `visible.clear()` / `std::fill` on pre-reserved buffers; index construction happens only on dirty frames.
- **Exactly one initial build:** the pre-loop build and the first-frame dirty flag must not double-build — one builder, one owner of the initial construction.
- **Marker-honest verification:** the smoke output must expose the rebuild count so "rebuilds exactly once" is checkable, not asserted.

## 3. Already-Implemented / Baseline State
- `src/spatial/OrientedSplitDemo.cpp`: pre-loop, `OrientedIndex oriented(normal, cfg); oriented.Build(boxes); auto frame = BuildFrame(sceneBounds, normal);` — then the frame loop unconditionally recomputes `normal` from `yawRad`/`pitchRad` and runs all three rebuild calls every iteration, directly under the comment "Rebuild the oriented frame + index whenever the normal changed".
- Key handlers: `IsKeyDown(KEY_Q/E/W/S)` continuous yaw/pitch, `IsKeyPressed(KEY_R)` resets both angles — the only writers of `yawRad`/`pitchRad`, so a dirty flag can be set exactly at these sites plus the first frame.
- `reserve-query-buffers` is already satisfied: `visible.reserve(boxes.size())` and `visibleFlag(boxes.size())` are declared before the loop; the loop only `clear()`s and `std::fill`s — sub-task reduces to an audit plus keeping the property.
- The rebuild block runs BEFORE `pca.Query`/`oriented.Query` and all drawing, so moving construction into a guarded first-frame block is safe (nothing consumes `frame`/`oriented` before it).
- Smoke path exists (`--smoke <frames>` -> `SMOKE OK`); CTest `smoke_nosp_oriented_split_demo` runs `--smoke 30` with `TIMEOUT 120` and `PASS_REGULAR_EXPRESSION "SMOKE OK"`; smoke presses no keys, so today it proves the idle frame path rebuilds N times needlessly.

## 4. Staged Implementation Breakdown

### Stage 1: Dirty-Flag Wiring
- **Stage 1, Item 1:** Add `bool normalDirty = true;` beside the view-toggles; set it in the Q/E/W/S handlers whenever `IsKeyDown(...)` is true for that frame and in the R-reset handler (`dirty-flag-rebuild`).
- **Stage 1, Item 2:** The initial `true` covers the first frame (the entry's "and the first frame") — decide the single owner of initial construction: keep the constructor calls, drop the redundant pre-loop `oriented.Build(boxes)` and `BuildFrame` assignment, so exactly one build happens, inside the guarded block on frame 1 (`dirty-flag-rebuild`).

### Stage 2: Guarded Rebuild & Buffer Audit
- **Stage 2, Item 1:** Wrap `normal` recompute + `BuildFrame` + `SetOrientation` + `Build` in `if (normalDirty) { ...; normalDirty = false; }`, leaving the existing comment as the guard's header (`dirty-flag-rebuild`).
- **Stage 2, Item 2:** Under smoke, print a `rebuilds=<n>` line just before the `SMOKE OK` marker so the rebuild count is externally checkable (the CTest gate matches `SMOKE OK`, unaffected by extra output).
- **Stage 2, Item 3:** Audit `reserve-query-buffers`: verify `visible.reserve(...)` / `visibleFlag(...)` remain outside the loop and the loop performs only `clear()`/`std::fill`; add no new allocation, adjust nothing if already true (comment only if it documents the invariant).

### Stage 3: Verification
- **Stage 3, Item 1:** Run `nosp_oriented_split_demo --smoke 30` headlessly; output must contain `rebuilds=1` (exactly one build, on the first frame) and end with `SMOKE OK`, exit 0.
- **Stage 3, Item 2:** Static check: `BuildFrame`, `SetOrientation` and `oriented.Build` appear only inside the dirty guard — no other call site in the file.
- **Stage 3, Item 3:** Interactive check (recorded in execution status): holding Q/E/W/S rotates the normal and updates the oriented visualization each frame; R resets to +Z; TAB/B still toggle views; `ctest -R smoke_nosp_oriented_split_demo` green.

## 5. Definite Acceptance Criteria
1. An idle `--smoke 30` run rebuilds the index exactly once (output contains `rebuilds=1`) — the entry's Done-when clause 1, measured not asserted.
2. Steady-state frames perform zero heap-allocating rebuild work: all three rebuild calls sit behind `normalDirty`, and the query buffers stay reserved once outside the loop (`reserve-query-buffers` closed).
3. Rotating with Q/E/W/S and resetting with R still update the visualization correctly (interactive check recorded; each handler sets the flag).
4. `smoke_nosp_oriented_split_demo` CTest passes and the demo compiles with zero warnings.
