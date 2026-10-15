# Implementation Plan: Render/Demo Link-Graph Latent Gap (Guard Coverage for Render-Only TUs)

**Feature Name:** `render-demo-link-graph-latent-gap`
**Plan Status:** 🟢 Completed (2026-10-14; see Execution log)
**Target Files:**
- `CMakeLists.txt` (`NOSP_MODULE_LINK_DEPS` guard at lines 1486-1537, render-only target lists)
- `src/render/PartitionGizmoVisualizer.cpp` (self-contained render-only TU — documented, not modified unless the guard demands it)
- `src/render/PartitionGizmoDemo.cpp` (the `MeshSplitter.hpp` include audit)
**Architectural References:**
- Backlog entry: `render-demo-link-graph-latent-gap` in `.ignore/todo/todo_raylib_integration.md`
- The guard's own design comment: `CMakeLists.txt:1476-1485`

---

## 1. Problem Statement & Scope

### 1.1 Problem
Three targets compile `src/render/PartitionGizmoVisualizer.cpp` — `nosp_partition_gizmo_demo` (`CMakeLists.txt:738-741`), `nosp_viewer_presets_demo` (`:922-929`) and `nosp_viewer_presets_tests` (`:1400-1411`) — and link no `PartitionGizmo.cpp` and no spatial sources. `nosp_partition_gizmo_demo`'s `PartitionGizmoDemo.cpp` also includes `MeshSplitter.hpp` (`src/render/PartitionGizmoDemo.cpp:22`, directive `#include "nosp/spatial/MeshSplitter.hpp"` resolving to `include/nosp/spatial/MeshSplitter.hpp`) while linking no `MeshSplitter.cpp`. This links today only because the visualizer is fully self-contained and the demo touches just header-only `Triangle`/`Frustum`. Any future out-of-line call from either TU into `MeshSplitter`/`PartitionGizmo`/`ViewAlignedSplitter` recreates the silent-link bug just fixed by `gizmo-splitter-link-dependency-workaround` — and the new `NOSP_MODULE_LINK_DEPS` guard will NOT catch it, because the guard only knows the two `PartitionGizmo.cpp`/`ViewAlignedSplitter.cpp` rows (`CMakeLists.txt:1486-1493`).

### 1.2 Scope
- Make the invariant "these targets are render-only and link no spatial/gizmo module" enforced by the build check (or, at minimum, explicitly documented as intentional — the entry's `Done when` allows either).
- Extend `link-dependency-guard` coverage to the render-layer edges (`PartitionGizmoVisualizer.cpp`, `PartitionGizmoDemo.cpp`).
- Resolve the `demo-meshsplitter-include-audit` decision: link `MeshSplitter.cpp` or drop the include.

### 1.3 Non-Goals
- No changes to `PartitionGizmoVisualizer` implementation code (its self-containment is the asset being protected).
- No changes to the two existing guard rows for `PartitionGizmo.cpp` / `ViewAlignedSplitter.cpp`.
- No restructuring of target source lists beyond what the guard decision requires.

## 2. Architectural Principles & Golden Rules
- **Guard, don't assume:** an invariant that must hold at link time is expressed in configure-time checks (`CMakeLists.txt:1480-1485`), not prose alone.
- **Core glob is the sanctioned exception:** `nosp_app`/`nosp_benchmark` compile every source via `NOSP_CORE_SOURCES` (`CMakeLists.txt:172-178`) — render-only rules apply to the demo/test targets, not to core-glob targets.
- **Header-only use is not a link edge:** including a spatial header for `Triangle`/`Frustum` types creates no dependency; only out-of-line calls do.
- **Reference hygiene:** any new guard row names real paths only (the reference checker counts broken paths).

## 3. Already-Implemented / Baseline State
- `NOSP_MODULE_LINK_DEPS` exists with two rows — `PartitionGizmo.cpp → ViewAlignedSplitter.cpp,MeshSplitter.cpp` and `ViewAlignedSplitter.cpp → MeshSplitter.cpp` (`CMakeLists.txt:1486-1493`) — and the foreach loop fails configuration when a target compiles a trigger without its required companions, comparing by basename (`:1495-1520`); proven to fire (FATAL_ERROR when sources are withheld).
- Targets compiling `PartitionGizmoVisualizer.cpp`: `nosp_partition_gizmo_demo`, `nosp_viewer_presets_demo`, `nosp_viewer_presets_tests` — all link only raylib (+winmm) and no spatial sources; the visualizer's only includes are its own header, `<algorithm>`, `<cmath>` (`src/render/PartitionGizmoVisualizer.cpp:1-4`).
- `PartitionGizmoDemo.cpp` includes `MeshSplitter.hpp` (`:22`) and `SpatialIndex.hpp` for `Frustum` (`:23`); it uses `Triangle`, `Frustum`, `BoundingBox` and visualizer methods — grep finds zero `MeshSplitter::` calls.
- The guard's current row shape ("trigger requires companion") cannot express "render-only today, dependent tomorrow" — a positive row naming `MeshSplitter.cpp` as required would fail the green build immediately. The design decision in Stage 1 addresses this.

## 4. Staged Implementation Breakdown

### Stage 1: Audit & Guard-Design Decision
- **Stage 1, Item 1:** (`demo-meshsplitter-include-audit`) Confirm by grep that `PartitionGizmoDemo.cpp` uses only header-only symbols from `MeshSplitter.hpp` (`Triangle` — declared in `include/nosp/spatial/TraversalKernel.hpp:14`). Decision (scoped): replace the `MeshSplitter.hpp` include with the direct header that actually provides what is used, rather than linking `MeshSplitter.cpp` — no new link edge, no dead dependency.
- **Stage 1, Item 2:** (`guard-rows-for-visualizer-edges`, design) Enumerate the render-only targets (the three from §1.1) vs. core-glob targets, then pick the enforcement form: **(preferred)** extend the guard with negative rows (e.g. `src/render/PartitionGizmoVisualizer.cpp|!src/spatial/MeshSplitter.cpp,!src/render/PartitionGizmo.cpp`) plus an explicit core-target exemption for `nosp_app`/`nosp_benchmark`, so a target that first links a spatial companion for a render-only TU fails at configure with a message naming the violated edge; **(fallback allowed by `Done when`)** a documented-exemption comment block in `NOSP_MODULE_LINK_DEPS` stating the render-only invariant and requiring a positive row the moment any out-of-line call is introduced. Record the chosen form in the plan's execution status.

### Stage 2: Implementation
- **Stage 2, Item 1:** Implement the chosen guard form in `CMakeLists.txt`: add the rows/exemption block for `PartitionGizmoVisualizer.cpp` and `PartitionGizmoDemo.cpp`, keeping the two existing rows untouched; error messages must name the TU, the target, and the required/remedial action.
- **Stage 2, Item 2:** Apply the Stage 1 include fix in `src/render/PartitionGizmoDemo.cpp`; verify the demo still compiles (it must — `Triangle` remains available).
- **Stage 2, Item 3:** Grep-audit for other unguarded render-only TUs compiled by the same three targets (`ViewerPresets.cpp`, `ViewpointRadar.cpp`, `TelemetryOverlayHUD.cpp`) and confirm they too are spatial-free, extending rows only if a dependency is actually found.

### Stage 3: Verification
- **Stage 3, Item 1:** Configure-time negative test: temporarily add `src/spatial/MeshSplitter.cpp` to `nosp_partition_gizmo_demo`'s sources (or withhold a required source from an existing row) and confirm configuration fails with the new message; revert the temporary edit.
- **Stage 3, Item 2:** Clean configure + full build + `ctest` all green with the guard in place; `nosp_partition_gizmo_demo`, `nosp_viewer_presets_demo`, `nosp_viewer_presets_tests` still link without spatial sources.
- **Stage 3, Item 3:** Confirm `check-orphan-references.js`-style reference hygiene: every path named in the new guard rows exists in the tree.

## 5. Definite Acceptance Criteria
1. The render-only link surface of `PartitionGizmoVisualizer.cpp` and `PartitionGizmoDemo.cpp` is either guarded by the configure-time check or documented as intentional in `NOSP_MODULE_LINK_DEPS` — with Stage 3 Item 1 proving the guard fires when the preferred form is chosen (`Done when`).
2. `PartitionGizmoDemo.cpp` no longer includes `include/nosp/spatial/MeshSplitter.hpp` unless it also links `MeshSplitter.cpp` (decision recorded; the include audit closed one way or the other).
3. The two pre-existing guard rows are unchanged and still fire (negative test in Stage 3 covers this).
4. Clean configure, full build and full `ctest` are green after the change; the three render-only targets still link with no spatial sources.
5. No path cited in the new guard rows is broken.

---

## Execution log (2026-10-14)

- **Why rows alone cannot close this:** `NOSP_MODULE_LINK_DEPS` guards only edges somebody has declared. A row for a call that does not exist yet would be fiction. So the render-only property itself is now checked instead.
- [x] `guard-rows-for-visualizer-edges` → **documented exemption + enforcement:** `tests/lint/test_render_only_spatial_use.py` (CTest `render_only_spatial_use_lint`, label `lint`). `PartitionGizmoVisualizer.cpp/.hpp` may include no `nosp/spatial` header and reference no `nosp::spatial` name. `PartitionGizmoDemo.cpp` may include only `TraversalKernel.hpp` + `SpatialIndex.hpp` and reference only `Triangle` / `Frustum` / `FrustumPlane` (a POD and in-class inline `Intersects`, verified in `SpatialIndex.hpp:21-24`). `using namespace nosp::spatial` is refused, because it would hide unqualified calls. Seeded violations (extra include, `TriIntersect` call, using-directive) are caught; a mention inside a comment is not. Run against the HEAD demo, the lint reports exactly `includes nosp/spatial/MeshSplitter.hpp`.
- [x] `demo-meshsplitter-include-audit` → **drop the include:** the demo used only `Triangle`, which `MeshSplitter.hpp` re-exports from `TraversalKernel.hpp`. The include now names `TraversalKernel.hpp` directly; the target still links no spatial `.cpp`.
- Verification: whole tree builds; `partition_gizmo`, `smoke_nosp_partition_gizmo_demo`, `smoke_nosp_viewer_presets_demo`, `viewer_presets`, `gizmo_role_comments_lint` and the new lint all pass.
