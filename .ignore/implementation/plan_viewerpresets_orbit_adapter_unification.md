# Implementation Plan: Remove ViewerPresets' private camera writer and its inverted yaw convention

**Feature Name:** `viewerpresets-orbit-adapter-unification`
**Plan Status:** 🟡 Planned
**Opened:** 2026-10-07 from audit `audits/audit_20261007-123036_...` **M1**.

**Target Files:**
- `include/nosp/render/example/SceneDrawMath.hpp`, `include/nosp/render/example/SceneDraw.hpp`, `src/render/example/SceneDraw.cpp`: a yaw-origin option on the shared camera write.
- `src/render/ViewerPresetsDemo.cpp:112-148`, plus the call sites at `:287` and `:306`.
- `tests/lint/test_demo_helper_duplication.py`: the name list gains `ApplyOrbit\w*` and `ApplyOrbitCamera`.
- `tests/render/test_scene_draw_math.cpp`: the +X-origin parity case.

**Architectural References:** `.ignore/architectural_solution.md` §3.5; `plan_demo_scenedraw_helper_migration.md` Golden Rule 1 (one implementation) and Stage 2, Item 2 (adapters must be allowlisted with a reason).

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07)
- `ViewerPresetsDemo.cpp:138` defines `void ApplyOrbit(const OrbitState& o, Camera3D& cam)`, which writes `position = d·(cos p·cos y, sin p, cos p·sin y)`. That is yaw measured from **+X**.
- It stores that yaw in `OrbitCameraState::yawRad`, which `SceneDrawMath.hpp:173` documents as measured from **+Z**. Any shared helper applied to this state gives the wrong camera: `ApplyOrbitCamera`, `OrbitCameraPosition`, `FitOrbitToBox`.
- The duplication lint looks only for `HandleMouseOrbit`, `BuildModelFromTriangles`, `DrawPlaneQuad` and `DrawFrustum*` (`test_demo_helper_duplication.py:30-31`). So this second camera writer passes unflagged, and `demo_helper_allowlist.txt` is empty.
- The reason given for keeping it ("converting `yawRad = pi/2 - yaw` in float is not bit-exact") is plausible. It is **not measured** in the evidence.

### 1.2 Scope
1. Give `OrbitCameraState` an explicit `YawOrigin { PlusZ, PlusX }` (default `PlusZ`) honoured by `OrbitCameraPosition` / `ApplyOrbitCamera`, with the +X branch using the legacy float evaluation order exactly.
2. ViewerPresets sets `PlusX`, calls `ApplyOrbitCamera`, and deletes `ApplyOrbit`.
3. Extend the lint's name list; any remaining adapter needs an allowlist line with its justification.

### 1.3 Non-Goals
- Changing the demo's feel or its pixels.

## 2. Golden Rules
- One camera-write implementation.
- A state field means one thing.
- Pixel parity for ViewerPresets stays byte-identical.

## 3. Baseline
- `viewerpresets` is BYTE-IDENTICAL in `demo_scenedraw_parity.md`, and `new/viewerpresets_r1 == _r2`.
- `ApplyOrbitInput` with `yawSign = -1` already reproduces the drag.

## 4. Staged Implementation
**Stage 1, Item 1:** `enum class YawOrigin : std::uint8_t { PlusZ, PlusX };` plus a `YawOrigin yawOrigin = YawOrigin::PlusZ;` member on `OrbitCameraState`.
**Stage 2, Item 1:** In `OrbitCameraPosition`, the `PlusX` branch returns `target + d·{cos p·cos y, sin p, cos p·sin y}` in the legacy operand order. `OrbitStateFromCamera(camera, origin)` gets the matching inverse.
**Stage 2, Item 2:** Migrate ViewerPresets, delete `ApplyOrbit`, and extend the lint.
**Stage 3, Item 1:** In `test_scene_draw_math`, the +X branch must equal a verbatim copy of `ApplyOrbit` **bit-for-bit** (`==` on floats) over 10,000 random states. The +Z branch stays unchanged against the existing tests.
**Stage 3, Item 2:** ViewerPresets smoke-shot equals `base/viewerpresets.png` byte-for-byte.
**Stage 3, Item 3:** Lint seeded violation: a temporary `void ApplyOrbit(...) {}` in a Demo file must fail the lint.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| U | +X bit-exact | 10,000 states, `==` against the legacy writer |
| I | pixel parity | ViewerPresets PNG byte-identical |
| G | lint | `ApplyOrbit*` definitions in demos caught; allowlist empty |
| V | `smoke_nosp_viewer_presets_demo` | passes |

## 6. Acceptance Criteria
- No private camera writer in `src/**/*Demo.cpp`.
- `yawRad` has a declared origin wherever it is used.
- ViewerPresets pixels are unchanged.
- The lint covers the name and is green.
