# Implementation Plan: Windowed Visual Verification of the View-Depth Plane Gizmo

**Feature Name:** `gizmo-depth-plane-visual-verification`
**Plan Status:** 🟡 Planned
**Target Files:**
- `src/render/PartitionGizmo.cpp` (view-depth plane, distance indicator, readout — read-only unless a defect surfaces)
- `tests/render/test_partition_gizmo.cpp` (headless coverage baseline — unchanged)
- `src/benchmark/BenchmarkGuiDemo.cpp` (scoped assumption: windowed vehicle for the verification; see §1.2)
**Architectural References:**
- Backlog entry: `gizmo-depth-plane-visual-verification` in `.ignore/todo/todo_raylib_integration.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
The view-aligned depth-plane gizmo — translucent plane, camera-to-plane distance indicator, split-distance readout, and the `[` / `]` / SPACE controls — is implemented in `PartitionGizmo` but verified only headlessly. `tests/render/test_partition_gizmo.cpp` covers readout formatting, key routing, NaN safety and band clamping while never calling `InitWindow`, so every render path is exercised only through its `IsWindowReady()` no-op. No human has confirmed the plane is drawn perpendicular to the look vector at the split distance, that the readout is legible (not skewed by the perspective matrix), or that the three keys behave as documented in a real window.

### 1.2 Scope
- Establish a windowed vehicle for the gizmo, run it, and perform the three checks from the entry: `windowed-gizmo-run`, `readout-placement-check`, `interactive-key-check`.
- Record the confirmation on the backlog entry itself (the entry's `Done when` requires it).

**Scoped assumption (noted per plan directive):** the entry suggests "the partition gizmo demo or the viewer", but the audit in §3 shows neither drives `PartitionGizmo`'s view-depth path — both use `PartitionGizmoVisualizer`, which has no view-depth API. The verification therefore needs minimal wiring into a target that already compiles `PartitionGizmo.cpp` plus its spatial closure: `nosp_benchmark_gui_demo` compiles `src/render/PartitionGizmo.cpp` and links `src/spatial/ViewAlignedSplitter.cpp` + `src/spatial/MeshSplitter.cpp` (`CMakeLists.txt:849-864`). Wiring there adds zero new link edges and does not violate the render-only invariant protected by `render-demo-link-graph-latent-gap` (unlike adding spatial sources to `nosp_partition_gizmo_demo`).

### 1.3 Non-Goals
- No changes to `tests/render/test_partition_gizmo.cpp` — headless coverage is complete for logic (readout format, clamping, NaN safety) and stays as-is.
- No refactor of `PartitionGizmo`/`PartitionGizmoVisualizer` boundaries (that is `partition-gizmo-vs-visualizer-name-collision`).
- No new render features: if the windowed run exposes a rendering defect, record it as a new backlog entry rather than fixing it inside this verification.

## 2. Architectural Principles & Golden Rules
- **Readout outside `BeginMode3D`:** `RenderViewDepthReadout` is 2D-only; inside Mode3D the perspective matrix skews the glyphs (`include/nosp/render/PartitionGizmo.hpp:336-339`).
- **Plane inside `BeginMode3D`:** `RenderViewDepthPlane` is 3D geometry and belongs alongside the other `Render*` calls (`include/nosp/render/PartitionGizmo.hpp:332-335`).
- **Headless safety must survive:** all windowed additions must keep the `IsWindowReady()` guards intact so the existing test suite stays green.
- **Minimal wiring:** reuse the existing `HandleViewDepthKey` / `SetViewDepthPlane` API; no new gizmo logic.

## 3. Already-Implemented / Baseline State
- `PartitionGizmo` implements the full path: `SetViewDepthPlane` (`src/render/PartitionGizmo.cpp:768`), `SetViewDepthT` / `SetViewDepthPredictedT` (`:776-782`), `HandleViewDepthKey` (`:784`, routing `[`/`]`/SPACE through `ApplyViewDepthKeyInput` at `:754-766`), `PlaceViewDepthPlane` (`:790`), `RenderViewDepthPlane` with distance indicator (`:835`, indicator comment at `:849`), `RenderViewDepthReadout` (`:876`). `Render()` draws the plane when `showViewDepthPlane` is set (`:595-597`) but never draws the readout — the readout is caller-driven.
- Headless tests already pass: readout format (`tests/render/test_partition_gizmo.cpp:313`), key clamping incl. band ends 0.05/0.95 and infinity/NaN (`:343-405`), SPACE snapping to prediction (`:381`), plane placement math (`:434`), toggle + headless render safety (`:498-544`).
- **Vehicle gap (verified):** no `src/` file instantiates `nosp::render::PartitionGizmo` — only the test suite does. `nosp_partition_gizmo_demo` drives `PartitionGizmoVisualizer` (`src/render/PartitionGizmoDemo.cpp:276`), and the viewer presets use `m_gizmoVisualizer` (`include/nosp/render/ViewerPresets.hpp:91`); `PartitionGizmoVisualizer` has no `ViewDepth` member at all.
- `nosp_benchmark_gui_demo` already compiles `PartitionGizmo.cpp` with its spatial closure (`CMakeLists.txt:857-863`) and has a camera + scene AABB (`ComputeSceneAabb`, `src/benchmark/BenchmarkGuiDemo.cpp:207`) ready for `SetViewDepthPlane(cam, sceneBounds, ...)`; its key map uses 1-5/TAB/P/H/R/ESC but not SPACE or `[`/`]`, so the gizmo keys do not collide.

## 4. Staged Implementation Breakdown

### Stage 1: Vehicle Preparation
- **Stage 1, Item 1:** (`windowed-gizmo-run`, prerequisite) Re-confirm the §3 vehicle gap in the working tree (grep for `PartitionGizmo` instantiations; confirm the visualizer lacks view-depth), then wire the minimal view-depth path into `src/benchmark/BenchmarkGuiDemo.cpp`: one `PartitionGizmo` member, `ToggleViewDepthPlane(true)` + `SetViewDepthPlane(cam, sceneAabb, 0.5f)` after scene setup, `[`/`]`/SPACE routed to `HandleViewDepthKey`, `RenderViewDepthPlane()` called inside the existing `BeginMode3D`/`EndMode3D` block (`src/benchmark/BenchmarkGuiDemo.cpp:962-967`), `RenderViewDepthReadout()` called after `EndMode3D`.
- **Stage 1, Item 2:** Build `nosp_benchmark_gui_demo` and re-run the full `ctest` suite to prove the wiring broke nothing (headless paths untouched).

### Stage 2: The Three Visual Checks
- **Stage 2, Item 1:** (`windowed-gizmo-run`) Run the demo windowed; eyeball that the translucent plane is perpendicular to the camera look vector and sits at the split distance — orbit the camera and confirm the plane tracks camera-relative depth (re-install via `SetViewDepthPlane` on pose change if the wiring exposes a stale-plane issue; record, do not silently fix).
- **Stage 2, Item 2:** (`readout-placement-check`) Confirm `RenderViewDepthReadout` is invoked outside `BeginMode3D` and the glyphs render unskewed at the expected screen position; confirm the distance indicator segment is drawn from camera to plane.
- **Stage 2, Item 3:** (`interactive-key-check`) Verify `[` slides toward the camera, `]` slides away, SPACE snaps to the predicted distance, and both band ends clamp (t stops at 0.05 / 0.95 — matches the headless expectations at `tests/render/test_partition_gizmo.cpp:361-372`).

### Stage 3: Record Confirmation
- **Stage 3, Item 1:** Write the confirmation onto the backlog entry in `.ignore/todo/todo_raylib_integration.md` (execution phase): one line per sub-task, stating what was seen in the window (plane orientation, readout placement, key behavior incl. clamping), then tick the three sub-tasks and the entry's `Done when`.
- **Stage 3, Item 2:** Final regression: full `ctest` green and `nosp_benchmark_gui_demo` smoke-runs to a clean exit.

## 5. Definite Acceptance Criteria
1. The plane, distance indicator, readout and all three controls are confirmed working in a real window, and that confirmation is recorded on the entry itself (`Done when`).
2. `readout-placement-check` evidence exists: the call site is after `EndMode3D` in the vehicle, and the readout was observed unskewed.
3. `interactive-key-check` evidence exists: `[`/`]` direction, SPACE snap, and clamping at both band ends were each observed (consistent with the headless 0.05/0.95 expectations).
4. Full `ctest` remains green and the headless test file is byte-unchanged — verification added observation, not test churn.
5. Any defect discovered while windowed is filed as a new backlog entry, not fixed ad hoc inside this plan.
