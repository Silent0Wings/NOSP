# NOSP Implementation Plan: Interactive Example Demos for Advanced Engine Features (`plan_feature_example_demos.md`)

> **Plan Status:** `🔵 In Progress`
> **Traceability Anchor:** [.ignore/architectural_solution.md §4.3](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md#4-technical-implementation-plan-in-c20--raylib) | [.agents/plan_prompt.md](file:///c:/Users/silent/Github/NOSP-/.agents/plan_prompt.md)
> **Output Directory:** `build/examples/` (per CMake `CMAKE_RUNTIME_OUTPUT_DIRECTORY`)

---

## 1. Executive Summary & Problem Statement

The NOSP engine now possesses 15 complete, mathematically verified modules across benchmark suites, neural inference runtimes, spatial partitioning structures, and render submitters. While all components have 100% CTest coverage, developers and researchers require **interactive, standalone visual demonstrators (`build/examples/*.exe`)** to visually inspect, profile, and validate runtime behaviors under real-time Raylib user control.

This plan specifies the architecture, controls, and build targets for **6 dedicated interactive visualizers**:
1. **`nosp_viewpoint_radar_demo`** — 2D Lambert azimuthal equal-area projection radar HUD showing live heading, FOV blip, and training viewpoint density scatter.
2. **`nosp_instanced_renderer_demo`** — Hardware `DrawMeshInstanced` stress visualizer rendering 10,000+ instances with zero per-frame dynamic allocations and chunked GPU submission.
3. **`nosp_viewer_presets_demo`** — Unified controller showcase toggling between Orbit Inspection, Spatial Partitioning, and Telemetry HUD presets with hotkeys.
4. **`nosp_neural_index_demo`** — View-dependent spatial partitioning visualizer highlighting real-time dual sub-volume ($V_L$ and $V_R$) culling and oracle parity against `BruteForceIndex`.
5. **`nosp_tinybvh_demo`** — Jacco Bikker's binned-SAH BVH hierarchy visualizer with interactive level-of-detail bounding box wireframes.
6. **`nosp_headroom_evaluator_demo`** — Continuous SAH vs Neural Prediction efficiency ratio ($\eta$) visualizer graphing ray cost reductions across candidate split planes.

---

## 2. Target Executable Targets & File Ownership

| Executable Target | Source Path | Output Binary | Primary Subsystems Demonstrated |
|---|---|---|---|
| `nosp_viewpoint_radar_demo` | `src/render/ViewpointRadarDemo.cpp` | `build/examples/nosp_viewpoint_radar_demo.exe` | [`ViewpointRadar`](file:///c:/Users/silent/Github/NOSP-/include/nosp/render/ViewpointRadar.hpp), Lambert projection, OOB detector |
| `nosp_instanced_renderer_demo` | `src/render/InstancedRendererDemo.cpp` | `build/examples/nosp_instanced_renderer_demo.exe` | [`InstancedRenderer`](file:///c:/Users/silent/Github/NOSP-/include/nosp/render/InstancedRenderer.hpp), `DrawMeshInstanced`, chunking |
| `nosp_viewer_presets_demo` | `src/render/ViewerPresetsDemo.cpp` | `build/examples/nosp_viewer_presets_demo.exe` | [`ViewerPresets`](file:///c:/Users/silent/Github/NOSP-/include/nosp/render/ViewerPresets.hpp), `ViewerController`, HUD |
| `nosp_neural_index_demo` | `src/spatial/NOSPNeuralIndexDemo.cpp` | `build/examples/nosp_neural_index_demo.exe` | [`NOSPNeuralIndex`](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/NOSPNeuralIndex.hpp), `BruteForceIndex`, dual sub-volumes |
| `nosp_tinybvh_demo` | `src/spatial/TinyBVHDemo.cpp` | `build/examples/nosp_tinybvh_demo.exe` | [`TinyBVHIndex`](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/TinyBVHIndex.hpp), `tiny_bvh.h`, binned-SAH hierarchy |
| `nosp_headroom_evaluator_demo` | `src/spatial/HeadroomEvaluatorDemo.cpp` | `build/examples/nosp_headroom_evaluator_demo.exe` | [`HeadroomEvaluator`](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/HeadroomEvaluator.hpp), $\eta$ efficiency curve, candidate grid |

---

## 3. Architectural Principles & Invariants

1. **Standalone Entry Points (`int main()`):**
   - Each demo is an isolated, self-contained executable with its own windowing loop (`InitWindow`, `WindowShouldClose`, `CloseWindow`).
   - Filtered from `NOSP_CORE_SOURCES` via `.*Demo\\.cpp$` regex to prevent symbol collisions with `nosp_app` or test runners.
2. **Zero Allocations in Game Loops:**
   - Frame buffers, matrix gather arrays, and spatial query candidate buffers must be sized during setup. Zero `new`, `malloc`, or dynamic vector resizes during active render passes.
3. **Interactive Keybinding Standard:**
   - `SPACE`: Pause / resume automatic camera trajectory or animation.
   - `H`: Toggle 2D HUD / help overlay cards.
   - `G`: Toggle 3D wireframe bounding boxes and gizmos.
   - `TAB`: Cycle view modes, spatial backends, or active presets.
   - `R`: Reset camera / trigger telemetry snapshot.
   - `ESC`: Clean exit and RAII resource destruction.
4. **Target-Scoped CMake Isolation:**
   - Each demo links `raylib` and target-scoped dependencies without polluting core engine libraries.

---

## 4. Staged Implementation Breakdown

### Stage 1: Render Subsystem Demonstrators — ✅ Completed (verified 2026-10-08: `nosp_viewpoint_radar_demo`, `nosp_instanced_renderer_demo`, and `nosp_viewer_presets_demo` each run from the repository root as `<target> --smoke 30` exited 0 and printed a `SMOKE OK` line — recorded per target in the Stage 3 evidence table below; build note from 2026-10-05: the three targets named above build to `build/examples/`, zero warnings)
- [x] **Item 1.1 (`nosp_viewpoint_radar_demo`):**
  - Synthesize synthetic Fibonacci spherical training samples color-coded by best split axis (X = Red, Y = Green, Z = Blue).
  - Setup 3D orbit camera rig around target mesh.
  - Ingest live camera heading and FOV into `ViewpointRadar`.
  - Draw 2D Lambert projection disc in corner with live camera blip and OOB warning badge.
- [x] **Item 1.2 (`nosp_instanced_renderer_demo`):**
  - Spawn 10,000 randomized instance matrices in a $100 \times 100 \times 100$ world volume.
  - Frustum cull instances against camera viewing planes using `Frustum::Intersects`.
  - Gather visible instances into `InstancedRenderer` and dispatch via `DrawMeshInstanced` chunked by 8,192.
  - Display live telemetry HUD with draw call counts and CPU submission latency ($\mu$s).
- [x] **Item 1.3 (`nosp_viewer_presets_demo`):**
  - Instantiate `ViewerController` managing `OrbitInspectionPreset`, `SpatialPartitionPreset`, and `TelemetryHUDPreset`.
  - Provide live hotkey transitions (`1`, `2`, `3`, `TAB`) with on-screen control guides.

### Stage 2: Spatial Partitioning Demonstrators
- **Item 2.1 (`nosp_neural_index_demo`):**
  - Populate scene with 500 bounding boxes.
  - Instantiate `NOSPNeuralIndex` and `BruteForceIndex`.
  - Render dual sub-volume bounding boxes ($V_L$ = Cyan, $V_R$ = Magenta).
  - Highlight culled sub-volumes when camera frustum turns away; verify live 100% parity against oracle.
- **Item 2.2 (`nosp_tinybvh_demo`):**
  - Construct `TinyBVHIndex` over 1,000 instance bounding boxes using 16-bin SAH.
  - Implement depth slider (`UP` / `DOWN` arrow keys) to render wireframe bounding boxes at specific BVH hierarchy levels.
  - Display node traversal count and leaf intersection stats per frame.
- **Item 2.3 (`nosp_headroom_evaluator_demo`):**
  - Load ground truth viewpoint cost records and candidate grids ($K = 153$).
  - Render 2D bar chart and line plot of ray traversal cost across $t \in [0.0, 1.0]$ for axes X, Y, and Z.
  - Display calculated efficiency ratio $\eta$ and indicate whether viewpoint meets the M2 exit gate ($\eta \ge 0.85$).

### Stage 3: Build System & Verification
- **Item 3.1 (CMake Integration):**
  - Add target-scoped `add_executable()` blocks in `CMakeLists.txt` for each demo target.
  - Configure output directory to `${CMAKE_BINARY_DIR}/examples/`.
- **Item 3.2 (Visual & Headless Verification):**
  - Verify clean compilation on MSVC / MinGW (compiled without errors: the six binaries verified below were built 2026-10-08 at 8:36-8:43 PM; warning counts were not re-checked in this pass — the zero-warnings observation is the 2026-10-05 build note in the stage-1 annotation).
  - **Headless verification command:** `<target> --smoke 30`, run from the repository root (`C:\Users\silent\Github\NOSP-`, so that `external/3d/bunny.obj.txt` resolves) — the same command, working directory, and criteria as the `smoke_<target>` registration created by `nosp_add_example()` in `cmake/NospExamples.cmake` (`add_test(NAME smoke_${target} COMMAND ${target} --smoke 30 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")`, `TIMEOUT 180`, `PASS_REGULAR_EXPRESSION "SMOKE OK"`).
  - **Pass** = the process exits with code 0 **and** prints a `SMOKE OK` line to stdout. **Failure** = a non-zero exit, a missing `SMOKE OK` line, or the process not terminating within 180 seconds (the CTest timeout). A timeout or a missing marker is a failure, never a pass.
  - The six targets covered by this command, named explicitly: `nosp_viewpoint_radar_demo`, `nosp_instanced_renderer_demo`, `nosp_viewer_presets_demo`, `nosp_neural_index_demo`, `nosp_tinybvh_demo`, `nosp_headroom_evaluator_demo`.
  - Verify non-crashing initialization and clean RAII shutdown for each of those six targets under that command; the per-target results are recorded in the evidence table below.

**Stage 3 Per-Target Verification Evidence** — direct runs of `<target> --smoke 30` from the repository root on 2026-10-08 (cross-checked with `ctest --test-dir build -R '^smoke_<target>$'`, 6/6 passed; raw run artifacts were written to `build/smoke_evidence_2026-10-08/` but were **not retained**: the directory is absent as of 2026-10-13 because the build tree was rebuilt, so the CTest `smoke_<target>` registrations are the reproducible evidence). These rows were re-established on 2026-10-08 against the binaries as they were on disk at that time (relinked 8:36-8:43 PM), superseding any earlier run captured before that relink:

| Target | Invocation (from repository root) | Exit code | Output line (or failure) | Date |
|---|---|---|---|---|
| `nosp_viewpoint_radar_demo` | `build\examples\camera_rig\nosp_viewpoint_radar_demo.exe --smoke 30` | 0 | `SMOKE OK` | 2026-10-08 |
| `nosp_instanced_renderer_demo` | `build\examples\render_engine\nosp_instanced_renderer_demo.exe --smoke 30` | 0 | `SMOKE OK` | 2026-10-08 |
| `nosp_viewer_presets_demo` | `build\examples\render_engine\nosp_viewer_presets_demo.exe --smoke 30` | 0 | `SMOKE OK` | 2026-10-08 |
| `nosp_neural_index_demo` | `build\examples\spatial_indexing\nosp_neural_index_demo.exe --smoke 30` | 0 | `SMOKE OK` | 2026-10-08 |
| `nosp_tinybvh_demo` | `build\examples\spatial_indexing\nosp_tinybvh_demo.exe --smoke 30` | 0 | `SMOKE OK` | 2026-10-08 |
| `nosp_headroom_evaluator_demo` | `build\examples\training_evaluation\nosp_headroom_evaluator_demo.exe --smoke 30` | 0 | `SMOKE OK` | 2026-10-08 |

All six targets passed (exit code 0 with a `SMOKE OK` stdout line). No failures were observed on 2026-10-08: no timeouts, no missing markers, no non-zero exits.

---

## 5. Definite Acceptance Criteria

1. All 6 targets compile with 0 errors and output directly to `build/examples/*.exe`.
2. Every demo maintains a steady 60 FPS in 1280x720 windowed mode.
3. Zero dynamic memory allocations during steady-state frame loops.
4. Clean RAII resource destruction upon window close (`ESC`).
