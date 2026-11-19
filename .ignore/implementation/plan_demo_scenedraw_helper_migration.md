# Implementation Plan: Migrate the legacy demos' duplicated draw/orbit helpers onto SceneDraw

**Feature Name:** `demo-scenedraw-helper-migration`
**Plan Status:** 🟢 Completed — closed 2026-10-16 (checked against `.ignore/todo/todo.md` on 2026-11-09: the entry is `[x]`, with every sub-task ticked and full CTest green on AC power). History: 🟡 In progress — reopened 2026-10-07 by `followup-backlog-tick-correction` (tick re-derived `[ ]`: the Done-when's "full CTest is green" fails on the concurrently-edited tree and `smoke-shot-baseline` awaits a fresh capture run; `migrate-12-demos` was ticked after `viewerpresets-orbit-adapter-unification` closed — see the todo.md Result)
**Opened:** 2026-10-07. This is the open remainder of audit `audits/audit_20261006-182259_Example_Categories_StepPlayer_Pipeline_Examples.md` **W4**, and the separate entry for `pipeline-stage-examples` → `migrate-existing-demos-to-scenedraw`.

**Target Files:**
- `include/nosp/render/example/SceneDrawMath.hpp`, `src/render/example/SceneDrawMath.cpp`: the pure orbit-input transform and the input profile.
- `include/nosp/render/example/SceneDraw.hpp`, `src/render/example/SceneDraw.cpp`: the Camera3D ↔ OrbitCameraState bridge, the profile-aware `HandleMouseOrbit`, a filled-plus-edge `DrawPlaneQuad` overload, and `DrawFrustumWireframe` for an `OrbitPose`.
- The legacy demos, listed in the inventory below: `src/benchmark/BenchmarkGuiDemo.cpp`, `src/camera/OrbitRigDemo.cpp`, `src/camera/ViewpointProfilerDemo.cpp`, `src/neural/NeuralRuntimeDemo.cpp`, `src/render/InstancedRendererDemo.cpp`, `src/render/PartitionGizmoDemo.cpp`, `src/render/TelemetryHudDemo.cpp`, `src/render/ViewerPresetsDemo.cpp`, `src/spatial/MeshSplitterDemo.cpp`, `src/spatial/OptimalSliceEvaluatorDemo.cpp`, `src/spatial/OrientedSplitDemo.cpp`, `src/spatial/TinyBVHDemo.cpp`.
- `CMakeLists.txt`: link `nosp_example_framework` (or the SceneDraw sources) into the migrated demo targets.
- `tests/render/test_scene_draw_math.cpp`: legacy-parity cases are added.
- `tests/lint/test_examples_real_code_path.py`, or a new `tests/lint/test_demo_helper_duplication.py`: the no-duplicate-helper lint.

**Architectural References:**
- `.ignore/architectural_solution.md` §3.5 (Raylib rendering & submission pipeline, RAII for GPU resources) and §4 (directory structure & module responsibilities).
- `.agents/AGENTS.md` §3 (RAII & resource management).
- `.ignore/implementation/plan_example_step_player_framework.md` §1.2 item 6, where SceneDraw was meant as the one implementation the demos migrate to.

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07 by `grep` over `src/*/*Demo.cpp`)
`SceneDraw` exists and is unit-tested, but no legacy demo uses it. The helpers below are still defined privately:

| Helper | Defined in | Signature drift vs SceneDraw |
|---|---|---|
| `HandleMouseOrbit` | 12 demos: BenchmarkGui:263, OrbitRig:70, ViewpointProfiler:321, NeuralRuntime:145, InstancedRenderer:228 (`OrbitRig&`), PartitionGizmo:125, TelemetryHud:94, ViewerPresets:124 (`OrbitState&`), MeshSplitter:81, OptimalSliceEvaluator:171, OrientedSplit:298, TinyBVH:83 | see 1.2 |
| `BuildModelFromTriangles` | 8 demos: OrbitRig:41, ViewpointProfiler:294, NeuralRuntime:175, PartitionGizmo:153, TelemetryHud:126, MeshSplitter:235, OptimalSliceEvaluator:142, OrientedSplit:117 | writes **normals, no colours**, returns a raw `Model` with a manual `UnloadModel`; SceneDraw writes **colours, no normals** and returns a `ModelHandle` |
| `DrawPlaneQuad` | NeuralRuntime:218 `(SplitPlane, BoundingBox, fill, edge)` | SceneDraw has `(Plane3, Box3, color, thickness)`: outline only, no fill |
| frustum wireframe | OrbitRig:98 `DrawFrustumEdges(OrbitPose, fovy, color)`, ViewpointProfiler:358 `DrawFrustumWireframe(Camera3D, ...)`, BenchmarkGui:345 `DrawFrustumWire(Camera3D, ...)` | SceneDraw has the `Camera3D` form only |

Line numbers are from the 2026-10-07 tree; re-grep before starting.

### 1.2 The behaviour difference that makes this more than a find-and-replace (read from source)
| Property | Legacy demo `HandleMouseOrbit(Camera3D&)` (11 near-identical copies) | `SceneDraw::HandleMouseOrbit(OrbitCameraState&)` |
|---|---|---|
| Buttons | left OR right OR middle | left only |
| Rotation speed | 0.005 rad/px | 0.008 rad/px (default) |
| Pitch limit | ±1.4 rad (≈80.2°) | ±85° |
| Yaw origin | `atan2(v.z, v.x)`, measured from +X | measured from +Z |
| Dolly | additive: `r − wheel·0.4`, floor 0.2 | multiplicative: `r·(1 − wheel·0.12)`, clamped to [1e-3, 1e6] |
| State | the `Camera3D` itself | a separate `OrbitCameraState` |

A naive swap would silently change how every demo feels to use. The migration must preserve the legacy behaviour exactly, proven by a parity test, unless the user decides otherwise (see §6, Risk 1).

### 1.3 Scope
1. Hoist the orbit input math into a **pure, Raylib-free function**, with an **input profile** whose `kLegacyDemoProfile` preset reproduces the legacy copies exactly.
2. Add the missing SceneDraw overloads: a filled-plus-edge plane quad, and a frustum from an `OrbitPose`.
3. Migrate the 12 demos, delete every private copy, and replace the manual `UnloadModel` with a `ModelHandle`.
4. Add a lint that fails if any `src/**/*Demo.cpp` defines one of these helpers again.

### 1.4 Non-Goals
- Changing what any demo shows: pixels must match, see Stage 3.
- `NOSPNeuralIndexDemo`'s scene (`neural-index-demo-bunny-instances`).
- Moving the legacy demos onto `ExampleShell` / `StepPlayer`.
- `MeshViewerDemo` (audit M2; it does not define these helpers).

## 2. Architectural Principles & Golden Rules
1. **One implementation:** after this change, `grep` finds every helper defined exactly once, in `SceneDraw` / `SceneDrawMath`.
2. **Behaviour parity before deduplication:** the pure orbit transform is checked against a verbatim copy of the legacy function, used as the oracle in the test, before any demo is touched.
3. **Zero per-frame allocation:** the orbit transform and plane-quad clipping use fixed arrays (`ClipPlaneQuadToAabb` already does).
4. **RAII:** every model the demos build becomes a `nosp::render::ModelHandle`, and no `UnloadModel` remains in a migrated demo.
5. **Namespace:** `nosp::render::example`. The demos call it with a `using` declaration.

## 3. Already-Implemented / Baseline State
- `SceneDraw.hpp:75-133` provides `FitOrbitToBox`, `ApplyOrbitCamera`, `HandleMouseOrbit(OrbitCameraState&, rad/px, dolly)`, `BuildTriangleModel`, `BuildSideColoredModel`, `DrawPlaneQuad(Plane3, Box3, Color, thickness)`, `DrawFrustumWireframe(Camera3D, ...)`, `DrawRayFan` and `DrawChildBoxes`. Every GPU entry point is a no-op while `!IsWindowReady()`.
- `SceneDrawMath.hpp:170-185` defines `OrbitCameraState` and `ClampOrbitPitch` (±85°).
- `tests/render/test_scene_draw_math.cpp` covers the clip math (200 random planes × boxes).
- None of the 12 demos uses `ExampleShell`. Each has a `--smoke N` CTest, `smoke_nosp_*` (CTest 23–31 plus the rest).
- No demo uses a lighting shader (`grep LoadShader|SHADER_LOC` → none), so the normals the legacy builders write do not affect the default-shader output.

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
**Stage 1, Item 1: Orbit input profile and the pure transform** (`SceneDrawMath.hpp`)
```cpp
namespace nosp::render::example {
enum class DollyMode : std::uint8_t { Additive, Multiplicative };
struct OrbitInputProfile {
    std::uint8_t buttonMask;      // bit0 left, bit1 right, bit2 middle
    float radiansPerPixel;
    float pitchLimitRad;          // symmetric clamp
    DollyMode dolly;
    float dollyStep;              // additive: distance per wheel step; multiplicative: fraction
    float minDistance;
    float maxDistance;
};
inline constexpr OrbitInputProfile kLegacyDemoProfile{ 0b111, 0.005f, 1.4f, DollyMode::Additive, 0.4f, 0.2f, 1.0e6f };
inline constexpr OrbitInputProfile kExampleProfile{ 0b001, 0.008f, 85.0f * kDegToRad, DollyMode::Multiplicative, 0.12f, 1.0e-3f, 1.0e6f };

struct OrbitInput { float dx = 0.0f, dy = 0.0f, wheel = 0.0f; std::uint8_t buttonsDown = 0; };

/// Pure: apply one frame of mouse input to an orbit state. Returns true if the state changed.
[[nodiscard]] bool ApplyOrbitInput(OrbitCameraState& state, const OrbitInput& input,
                                   const OrbitInputProfile& profile) noexcept;
}
```
**Stage 1, Item 2: The Camera3D bridge** (`SceneDraw.hpp`)
```cpp
[[nodiscard]] OrbitCameraState OrbitStateFromCamera(const Camera3D& camera) noexcept; // exact inverse of ApplyOrbitCamera
bool HandleMouseOrbit(Camera3D& camera, const OrbitInputProfile& profile = kLegacyDemoProfile) noexcept;
bool HandleMouseOrbit(OrbitCameraState& state, const OrbitInputProfile& profile) noexcept;
```
The existing `HandleMouseOrbit(OrbitCameraState&, float, float)` stays as a thin wrapper over `kExampleProfile`, so the E01–E12 examples are unchanged.

**Stage 1, Item 3: Overloads for the drifted helpers**
```cpp
void DrawPlaneQuad(const Plane3& plane, const Box3& box, Color fill, Color edge, float thickness = 1.0f); // filled fan + outline
void DrawFrustumWireframe(const nosp::camera::OrbitPose& pose, float fovyDeg, float aspect,
                          float nearDist, float farDist, Color color);
```
`SplitPlane` → `Plane3` conversion: add `ToPlane3(const nosp::spatial::SplitPlane&)` next to the existing conversions.

**Stage 1, Item 4: Smoke screenshot hook.** Add `--smoke-shot <png>` to each of the 12 demos: after the last smoke frame, call `TakeScreenshot`, then exit. This item goes in **before** any migration, so the baseline images come from the unmigrated code.

### Stage 2: Core Algorithm & Implementation
**Stage 2, Item 1: The `ApplyOrbitInput` mechanics**
1. If `buttonsDown & profile.buttonMask` and `(dx, dy) ≠ 0`: `yaw −= dx·rpp`, `pitch = clamp(pitch + dy·rpp, ±limit)`.
2. If `wheel ≠ 0`:
   - Additive: `d = max(minDistance, d − wheel·step)`.
   - Multiplicative: `d = clamp(d·(1 − wheel·step), min, max)`.

To reproduce the legacy yaw from +X with the state's yaw from +Z, `OrbitStateFromCamera` / `ApplyOrbitCamera` own the convention, and the parity test pins it.

The legacy code also recomputes `radius` from the camera every frame and floors it at 1e-4 before rotating. The bridge must keep this, because a demo that moves `cam.position` elsewhere (keyboard pose cycling) must not desync. So the bridge re-derives the state from the `Camera3D` on every call. It does not cache the state.

**Stage 2, Item 2: Migration order.** One demo per change, each followed by its smoke test and the pixel check:
1. MeshSplitter, OrientedSplit, OptimalSliceEvaluator (identical copies);
2. OrbitRig, ViewpointProfiler, PartitionGizmo, TelemetryHud;
3. NeuralRuntime (also the plane quad), BenchmarkGui (also the frustum), TinyBVH;
4. InstancedRenderer (`OrbitRig&`) and ViewerPresets (`OrbitState&`). These two use their own state types: map them onto `OrbitCameraState` if the parity test passes, otherwise record why they keep a thin adapter (allowlisted with a justification).

**Stage 2, Item 3: Models.** Each demo's model is built as `ModelHandle model = BuildTriangleModel(tris, WHITE);` and drawn with the same tint as before. Raylib's default vertex colour is white, so white × tint equals the legacy tint. Stage 3, Item 3 verifies this rather than assuming it.

### Stage 3: Verification, Parity & Benchmarking
**Stage 3, Item 1: `test_scene_draw_math.cpp` legacy-parity cases.** The test contains a verbatim copy of the legacy `HandleMouseOrbit` math, refactored only to take `(dx, dy, wheel, buttons)` as arguments, as the oracle. Exhaustive grid:
- 64 camera positions: Fibonacci directions × radii {0.05, 0.3, 1, 3, 10};
- dx, dy ∈ {−300, −17, −1, 0, 1, 17, 300} px;
- wheel ∈ {−3, −1, 0, 1, 3};
- buttons ∈ every mask 0..7.

Assert: the position after `OrbitStateFromCamera` → `ApplyOrbitInput(kLegacyDemoProfile)` → `ApplyOrbitCamera` equals the oracle within 1e-5·radius, and the target and up vectors are unchanged.

Edge rows:
- the pitch-clamp boundary;
- radius below the 1e-4 floor;
- dolly to the 0.2 floor.

**Stage 3, Item 2: Round-trip.** `ApplyOrbitCamera(OrbitStateFromCamera(c)) == c` over 10,000 random cameras that are not at the poles.

**Stage 3, Item 3: Pixel parity per demo.**
1. Before migrating, run `<demo> --smoke 30 --smoke-shot base/<demo>.png` for all 12 demos.
2. After migrating, write `new/<demo>.png` the same way.
3. A Python check compares each pair. The target is byte-identical RGBA. If a pair differs, record the max channel delta and the count of differing pixels, then either fix the cause or record the root cause (e.g. a normals-dependent path) in the entry.

**Stage 3, Item 4: Lint.** Fails on any definition of `HandleMouseOrbit`, `BuildModelFromTriangles`, `DrawPlaneQuad` or `DrawFrustum*` in `src/**/*Demo.cpp`, using the existing definition regex from `test_examples_real_code_path.py` (qualified names and wrapped calls excluded). Allowlist: `tests/lint/demo_helper_allowlist.txt`, one line per exception in the form `path:identifier — justification — owning entry`; stale lines fail.
- **Seeded-violation test:** a temporary file defining `HandleMouseOrbit` must make the lint fail.

**Stage 3, Item 5: Allocation.** The existing `NOSP_EXPECT_NO_ALLOC` pattern wraps 300 calls to `ApplyOrbitInput` and 300 calls to `DrawPlaneQuad` math (`ClipPlaneQuadToAabb`): 0 allocations.

**Stage 3, Item 6: Regression.** The full `ctest -j 8` must be green, including all 12 `smoke_*` tests and every `verify_*`, since E01–E12 still use `kExampleProfile`.

## 5. HTP Test Matrix
| Cat | Test | Exact assertion |
|---|---|---|
| U | `scene_draw_math` legacy parity | 64 × 7 × 7 × 5 × 8 grid: max position error ≤ 1e-5·r |
| U | round-trip | 10,000 cameras: `ApplyOrbitCamera∘OrbitStateFromCamera` = identity within 1e-6·r |
| I | pixel parity | 12/12 demos byte-identical PNG, or every diff explained in the entry |
| G | duplication lint | 0 private helper definitions, and a seeded violation is caught |
| N | `HandleMouseOrbit` with no window | returns false and does not change the camera |
| D | smoke shots | two runs of the same demo produce byte-identical PNGs (needed for the parity test to mean anything) |
| V | `smoke_*` | 12/12 pass |
| E | `.ignore/benchmark_results/demo_scenedraw_parity.md` | the table of 12 demos with diff results and the commands used |

## 6. Risks
1. **The user may prefer the example feel (left-drag only, multiplicative zoom) in the old demos.** The default here is to preserve legacy behaviour. Switching profiles later is a one-line change per demo, so ask the user before changing it.
2. **Smoke screenshots may not be deterministic** (timing, `GetFrameTime`-driven animation). Measure this first, with the D row. If they are not deterministic, freeze the animation clock under `--smoke-shot`.
3. **InstancedRenderer / ViewerPresets state types** may not map 1:1 onto `OrbitCameraState`. If so, keep an adapter and allowlist it with a reason.
4. **Pixel diffs from the missing normals:** none are expected, since no lighting shader is used, but the parity row decides.

## 7. Verification Commands
```bash
export PATH="/c/msys64/ucrt64/bin:$PATH"
cmake -S . -B build && cmake --build build            # must exit 0
ctest --test-dir build -C Release -j 8                 # all pass
ctest --test-dir build -C Release -R "scene_draw_math|demo_helper_duplication|smoke_" --output-on-failure
grep -nE "^(static |inline |\[\[nodiscard\]\] )*[A-Za-z_:<>]+ +(DrawPlaneQuad|HandleMouseOrbit|BuildModelFromTriangles|DrawFrustum[A-Za-z]*)\(" src/*/*Demo.cpp   # expect no output
```

## 8. Definite Acceptance Criteria
- 0 private definitions of the four helpers in `src/**/*Demo.cpp`, enforced by the CTest lint.
- Legacy-parity grid passes with max error ≤ 1e-5·r. Pixel parity is 12/12, or each diff is root-caused in the entry.
- No `UnloadModel` remains in a migrated demo, and every model is a `ModelHandle`.
- The build succeeds with 0 new warnings, and the full CTest is green.
