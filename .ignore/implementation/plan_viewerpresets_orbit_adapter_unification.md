# Implementation Plan: Remove ViewerPresets' private camera writer and its inverted yaw convention

**Feature Name:** `viewerpresets-orbit-adapter-unification`
**Plan Status:** 🟢 Completed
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

---

## 7. Coordinator Addendum (2026-10-07, during Stage 2 execution)

**Discovery:** extending the lint to `ApplyOrbit*` (per §4 Stage 2 Item 2) flags a SECOND
pre-existing private +X writer the audit did not cover: `src/render/ViewpointRadarDemo.cpp:132-139`
(`void ApplyOrbit(const OrbitState&, Camera3D&)`, demo-local `OrbitState {yaw, pitch, dist}`,
own `HandleCameraInput`). It escaped audit M1 and the earlier migration because the lint's
name list had no `ApplyOrbit*` entry.

**Decision (coordinator):** migrate this writer too, under this plan, with the edit boundary
temporarily expanded to include `src/render/ViewpointRadarDemo.cpp`. The two alternatives were
rejected because §5 HTP row G requires **allowlist empty** and §6 requires **no private camera
writer in any `*Demo.cpp`** — an allowlisted adapter fails both, and leaving the lint red fails G.

**Verified safety facts (coordinator, before steering):**
1. Its writer emits the same expression/operand order as the shared `YawOrigin::PlusX` branch,
   with `cam.target = {0,0,0}` only.
2. `cam.up`/`cam.fovy`/`cam.projection` are set once at `:268-271` (`{0,1,0}`, `45.0f`,
   `CAMERA_PERSPECTIVE`) and never rewritten, so `ApplyOrbitCamera` writes identical values.
3. `kPitchClamp = 1.45f` rad < 85° ⇒ `ClampOrbitPitch` is the identity in its reachable range.
4. The demo has `--smoke` (registered `smoke_nosp_viewpoint_radar_demo`, no `NO_SMOKE`) but
   **no** `--smoke-shot`, so its parity evidence is camera-field identity + smoke pass
   before/after + the 10,000-state bit-exact oracle (no screenshot baseline exists).

## 8. Completion Record (2026-10-07)

- **Status: 🟢 Completed.** All §4 stages and §5 HTP rows executed; the coordinator
  re-ran every gate independently: **7/7 CTests green** (`scene_draw_math`,
  `demo_helper_duplication`, `demo_helper_duplication_selftest`, `viewer_presets`,
  `viewpoint_radar`, `smoke_nosp_viewer_presets_demo`, `smoke_nosp_viewpoint_radar_demo`);
  lint **exit 0, 0 hits, 0 allowlisted** with `demo_helper_allowlist.txt` untouched;
  seeded violation → exit 1 naming exactly the seed; `yaw_origin_plusx_parity`
  **10,000 states, 0 mismatches** (`==` per float vs. the verbatim legacy oracle,
  suite total 1,954,194 checks / 0 failures); ViewerPresets smoke-shots
  `vp_base_r1 == vp_base_r2 == vp_new == vp_final`, 172339 bytes, SHA256
  `FBB514B4028528FBEB2EC60D5A443679EBE1F870B1AB9A93D3376A751C9F506B`; grep shows
  **0 `ApplyOrbit*` definitions** under `src/**/*Demo.cpp`.
- **Deviation D2 (approved):** `ApplyOrbitCamera` is a single **header-inline**
  definition in `SceneDraw.hpp` (body removed from `SceneDraw.cpp`) instead of adding
  `LIBS nosp_example_framework raylib` at `CMakeLists.txt:935`, because
  `nosp_viewpoint_radar_demo` links raylib only and `CMakeLists.txt` is concurrently
  modified by another task. One implementation, no behaviour change (all targets build
  with zero warnings).
