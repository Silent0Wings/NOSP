# NOSP Sub-Task: Raylib Engine Integration & Runtime Inference (`todo_raylib_integration.md`)
> Part of [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) | Spec reference: [architectural_solution.md §4](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md#4-technical-implementation-plan-in-c20--raylib)

---

## Features & Task Specifications

- [x] **onnxruntime-runtime-bridge**: Configure ONNX Runtime C++ environment and execute low-latency neural forward passes (Difficulty: Medium, Effort: Medium — `src/neural/OnnxRuntimeBridge.cpp`, `include/nosp/neural/OnnxRuntimeBridge.hpp`) — plan: `.ignore/implementation/plan_onnxruntime_runtime_bridge.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide a zero-allocation, thread-safe C++ interface to load and execute `.onnx` models.
    - Support CPU execution provider with sub-50µs execution latency.
  - **Behaviors Implemented:**
    - Initialize `Ort::Env` and configure `Ort::SessionOptions` (`ORT_ENABLE_ALL`).
    - Load `.onnx` models (`CreateModel1Bridge`, `CreateModel2Bridge`, `CreateModel2LUTBridge`).
    - Allocate persistent input/output float arrays and construct non-owning `Ort::Value` tensor views.
    - Strict signature and shape validation matching Model 1 (`[1, 28] -> [1, 3], [1, 1]`) and Model 2 (`[1, 28] -> [1, 4]`).

- [x] **pose-tensor-encoder**: Transform real-time Raylib Camera3D state into model-compatible normalized tensors (Difficulty: Low, Effort: Low — `src/camera/PoseTensorEncoder.cpp`, `include/nosp/camera/PoseTensorEncoder.hpp`) — plan: `.ignore/implementation/plan_pose_tensor_encoder.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Convert Raylib `Camera3D` position, orientation, and FOV into a normalized tensor with Fourier harmonics.
    - Guarantee zero dynamic memory allocation per frame.
  - **Behaviors Implemented:**
    - Encode 6 base scalars (position, Euler yaw/pitch, FOV) + 4-band Fourier harmonics into 28-dim or 54-dim tensors.
    - Divisor-based normalization with zero-allocation span writes.

- [x] **dynamic-partition-controller**: Bridge ONNX predictions to real-time spatial partition bounds and sub-volume selection (Difficulty: Hard, Effort: High — `src/neural/DynamicPartitionController.cpp`, `include/nosp/neural/DynamicPartitionController.hpp`) — plan: `.ignore/implementation/plan_dynamic_partition_controller.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Consume predicted split parameters $(\text{axis}, \text{offset})$ and dynamically reconstruct view-optimal child bounding boxes.
    - Enable real-time dynamic switching between Model 1 (continuous), Model 2 (LUT), and classical baselines.
  - **Resolved Decisions ([ambiguity_interactive_demos.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_interactive_demos.md)):**
    - **Pose-Delta Hysteresis:** Trigger ONNX inference only when camera pose changes beyond threshold ($\Delta d > 0.05R$ or $\Delta \theta > 2.5^\circ$), eliminating wasteful per-frame inference when camera is stationary.
    - **Bounded Flushing Cache:** 64–128 entry ring/LRU cache for instant $O(1)$ partition reuse when looping back to previously visited viewpoints.
    - **Dual-Mode Slice Manipulation:** Single key (`M`) toggles between manual interactive manipulation and automated animation curves.
  - **Behaviors Implemented:**
    - Decode output tensors: extract axis index and clamp offset $t \in [0.05, 0.95]$.
    - Recompute child AABBs for the target mesh based on predicted split plane.
    - Expose predicted split to rendering and culling subsystems.

- [x] **raylib-instanced-renderer**: High-performance Raylib rendering pipeline using DrawMeshInstanced with controlled submission (Difficulty: Hard, Effort: Medium — `src/render/DrawInstancedMesh.cpp`, `include/nosp/render/DrawInstancedMesh.hpp`) — plan: `.ignore/implementation/plan_raylib_instanced_renderer.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Eliminate draw call bottlenecks by rendering visible instances via Raylib `DrawMeshInstanced()`.
    - Provide transparent, explicit submission with zero hidden engine culling.
  - **Behaviors Implemented:**
    - Extract 6 frustum clipping planes from Raylib Camera view & projection matrices.
    - Shared exact AABB-Frustum intersection test across all spatial partition structures.
    - Collect visible instance transform matrices into contiguous pre-allocated buffer.
    - Submit single `DrawMeshInstanced()` call per mesh group with zero per-frame allocation.

- [x] **partition-gizmo-visualizer**: Raylib 3D wireframe visualizer for bounding volumes, splitting planes, and frustum lines (Difficulty: Low, Effort: Low — `src/render/PartitionGizmo.cpp`, `include/nosp/render/PartitionGizmo.hpp`) — plan: `.ignore/implementation/plan_partition_gizmo_visualizer.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Render real-time visual feedback of active spatial partitioning structures.
    - Visually differentiate visible vs culled sub-volumes and camera viewing frustum.
  - **Behaviors Implemented:**
    - Draw wireframe bounding boxes with visibility color coding (Green = visible, Red = culled).
    - Draw semi-transparent slicing plane at predicted position and orientation.
    - Draw camera orbit trajectory path and viewpoint sample points.

- [x] **telemetry-overlay-hud**: On-screen 2D HUD displaying real-time metrics, active backend, and framerate (Difficulty: Low, Effort: Low — `src/render/TelemetryOverlayHUD.cpp`, `include/nosp/render/TelemetryOverlayHUD.hpp`) — plan: `.ignore/implementation/plan_telemetry_overlay_hud.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Present live performance metrics and partitioning states directly in the Raylib window.
  - **Behaviors Implemented:**
    - Real-time 2D ring-buffer graphs for frame time (ms), query latency (µs), memory footprint (KB), and visible counts.
    - Display visible instance count vs total instance count and culled percentage.
    - Show current active backend name (`Brute Force`, `Uniform Grid`, `Octree`, `BVH`, `NOSP Model 1`, `NOSP Model 2`).
    - Interactive toggle with keyboard shortcut (`TAB`).

- [x] **interactive-viewer-templates**: Specialized visualizer templates for interactive Raylib demos (Difficulty: Medium, Effort: Medium — `include/nosp/render/ViewerPresets.hpp`, `src/render/ViewerPresets.cpp`) — plan: `.ignore/implementation/plan_interactive_viewer_templates.md` (Stage 1, Item 1)
  - **Resolved Decisions ([ambiguity_interactive_demos.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_interactive_demos.md)):**
    - Provide 3 specialized viewer presets:
      1. `OrbitInspectionViewer` — Camera orbit rig, mesh rendering, split plane gizmo toggle, camera pose readout.
      2. `SpatialPartitionViewer` — Multi-backend comparison, wireframe bounding boxes, frustum planes, instance culling visualization.
      3. `TelemetryHUDViewer` — Real-time performance ring-buffers, FPS/frametime graphs, query latency histograms, benchmark export triggers.
    - Shared baseline controls: `SPACE` (pause), `R` (reset camera), `TAB` (cycle presets), `ESC` (exit).

- [x] **feature-example-demos**: Standalone interactive Raylib executables for new engine features (Difficulty: Medium, Effort: Medium — `src/render/*Demo.cpp`, `src/spatial/*Demo.cpp`, `CMakeLists.txt`) — plan: [`.ignore/implementation/plan_feature_example_demos.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_feature_example_demos.md) (Stage 1, Item 1)
  - [x] `nosp_viewpoint_radar_demo`: 2D Lambert equal-area projection radar HUD with live heading cone and OOB warning badge (`src/render/ViewpointRadarDemo.cpp` $\to$ `build/examples/nosp_viewpoint_radar_demo.exe`).
  - [x] `nosp_instanced_renderer_demo`: 10,000+ instance mesh submission stress test using chunked `DrawMeshInstanced` (`src/render/InstancedRendererDemo.cpp` $\to$ `build/examples/nosp_instanced_renderer_demo.exe`).
  - [x] `nosp_viewer_presets_demo`: Interactive preset switcher demonstrating Orbit Inspection, Spatial Partition, and Telemetry HUD (`src/render/ViewerPresetsDemo.cpp` $\to$ `build/examples/nosp_viewer_presets_demo.exe`).

- [ ] **viewer-presets-api-defects**: Two API/contract defects in `ViewerPresets` found while building `nosp_viewer_presets_demo` (Difficulty: Low, Effort: Low — `src/render/ViewerPresets.cpp`, `include/nosp/render/ViewerPresets.hpp`) — plan: .ignore/implementation/plan_viewer_presets_api_defects.md (Stage 1, Item 1)
  - [ ] `viewer-controller-input-double-run`: `ViewerController::Update()` internally calls `HandleGlobalInput()` (`src/render/ViewerPresets.cpp:264-269`), so any "HandleGlobalInput() then Update()" frame recipe double-fires every hotkey (SPACE/H/G toggle twice = no-ops, TAB cycles twice, R bumps capture twice). Split the input pass out of `Update()` or document "call `Update()` alone" in `ViewerPresets.hpp`.
  - [ ] `viewer-presets-m-hotkey-doc-mismatch`: `include/nosp/render/ViewerPresets.hpp:134` documents hotkeys "(TAB, 1-3, SPACE, H, G, M, R)" but `HandleGlobalInput()` has no `KEY_M` branch — implement `M` or fix the doc comment.

- [ ] **gizmo-depth-plane-visual-verification**: Verify the view-aligned depth-plane gizmo in a real window — the sliding plane, distance indicator, readout and the `[`, `]` and SPACE keys are implemented but only their headless no-op safety is tested (Difficulty: Low, Effort: Low — `src/render/PartitionGizmo.cpp`, `tests/render/test_partition_gizmo.cpp`) — plan: .ignore/implementation/plan_gizmo_depth_plane_visual_verification.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - Confirm in a running window that the translucent plane is perpendicular to the camera look vector and sits at the split distance.
    - Confirm the readout renders correctly and that the three controls behave as documented.
  - [ ] `windowed-gizmo-run`: run the partition gizmo demo or the viewer and eyeball the plane, the camera-to-plane distance indicator and the readout.
  - [ ] `readout-placement-check`: confirm `RenderViewDepthReadout` is called outside `BeginMode3D` — inside it the perspective matrix skews the glyphs.
  - [ ] `interactive-key-check`: verify `[` slides toward the camera, `]` slides away, and SPACE snaps to the predicted distance, with both band ends clamping.
  - **Done when:** the plane, indicator, readout and all three controls are confirmed working in a real window and that confirmation is recorded in this entry.
  - **Note:** the pure logic — readout formatting, key routing, NaN safety and band clamping — is already covered by headless tests; what is missing is any human-visible confirmation.

- [x] **run-app-launcher-path-defect**: Fix executable launch path in `scripts/run_app.bat` and `scripts/run_app.ps1` — engine builds to `build/bin/nosp_app.exe` but scripts look for `build/nosp_app.exe` (Difficulty: Low, Effort: Low — `scripts/run_app.bat`, `scripts/run_app.ps1`, `scripts/build.bat`) — DONE: all four paths updated to `build\bin\nosp_app.exe` (`run_app.bat` check+start, `run_app.ps1` `$ExePath`, success echoes in `build.bat`/`build.ps1`); verified by running `scripts\run_app.bat`, which launched cleanly (exit 0, no path errors).
  - **Symptom:** Running `scripts\run_app.bat` outputs `The system cannot find the file build\nosp_app.exe.` after a successful build because CMake outputs the main binary to `build\bin\nosp_app.exe`.
  - **Targeted Goals:**
    - Correct the target executable path to `build\bin\nosp_app.exe` in both batch and PowerShell launchers.
    - Synchronize the success message in `scripts/build.bat` and `scripts/build.ps1` to accurately report `build\bin\nosp_app.exe`.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `run-app-bat-path-fix`: Update `scripts/run_app.bat` check and start target from `build\nosp_app.exe` to `build\bin\nosp_app.exe`.
    - [x] `run-app-ps1-path-fix`: Update `scripts/run_app.ps1` `$ExePath` from `build\nosp_app.exe` to `build\bin\nosp_app.exe`.
    - [x] `build-script-echo-fix`: Update `scripts/build.bat` and `scripts/build.ps1` status message to report `build\bin\nosp_app.exe`.
  - **Done when:** `scripts\run_app.bat` and `scripts\run_app.ps1` launch `nosp_app.exe` cleanly without path errors after building.

- [x] **gizmo-splitter-link-dependency-workaround**: Investigate the header-inline workaround that is hiding a missing link dependency between `PartitionGizmo` and the view-aligned splitter (Difficulty: Low, Effort: Low — `include/nosp/render/PartitionGizmo.hpp`, `src/render/PartitionGizmo.cpp`, `CMakeLists.txt`)
  - **Targeted Goals:**
    - `PartitionGizmo.cpp` can call `ViewAlignedSplitter` symbols normally, without keeping call sites inline in the header to dodge unresolved references.
    - Every target that compiles `PartitionGizmo.cpp` links the spatial sources it actually uses.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `demo-target-link-audit`: `nosp_benchmark_gui_demo` and `nosp_partition_gizmo_demo` compile `PartitionGizmo.cpp` but do not link `src/spatial/ViewAlignedSplitter.cpp` or `src/spatial/MeshSplitter.cpp` — add the missing sources or drop the dependency. **Verified correction: only `nosp_benchmark_gui_demo` had the defect (now links `ViewAlignedSplitter.cpp` + `MeshSplitter.cpp`). `nosp_partition_gizmo_demo` does NOT compile `PartitionGizmo.cpp` at all — it uses the separate self-contained `PartitionGizmoVisualizer` and was never affected. See `partition-gizmo-vs-visualizer-name-collision`.**
    - [x] `remove-inline-workaround`: once the targets link correctly, move the header-inline `ClampViewDepthT` and `BuildViewDepthSplit` call sites back into the `.cpp`. **Done: all view-depth call sites (`ApplyViewDepthKeyInput`, `SetViewDepthPlane`, `SetViewDepthT`, `SetViewDepthPredictedT`, `HandleViewDepthKey`, `PlaceViewDepthPlane`, `detail::SceneHalfExtent`) moved into `PartitionGizmo.cpp`; the header now holds declarations only.**
    - [x] `link-dependency-guard`: add a build check so a translation unit cannot silently acquire an out-of-line call to a module it does not link. **Done: `NOSP_MODULE_LINK_DEPS` + configure-time loop in `CMakeLists.txt`; proven to fire (FATAL_ERROR) when the spatial sources are withheld from `nosp_benchmark_gui_demo`.**
  - **Done when:** the gizmo has no link-avoidance indirection and every target compiling it links its real dependencies.
  - **Note:** the view-depth call sites were deliberately kept `inline` in the header specifically because those two demo targets would otherwise fail to link. It works, but it encodes a build-graph defect in the source instead of fixing the build.
  - **Status (2026-10-06): DONE.** The inline workaround is removed (call sites moved into `PartitionGizmo.cpp`), `nosp_benchmark_gui_demo` now links `ViewAlignedSplitter.cpp` + `MeshSplitter.cpp`, and a configure-time `link-dependency-guard` (`NOSP_MODULE_LINK_DEPS`) enforces the module edges. Verified: full build links, `ctest` 39/39 green (539-check gizmo suite included), and the guard was proven to fire when the sources are withheld. Caveats found while closing it are recorded as the `[ ]` entries immediately below.

## Caveats / findings from closing `gizmo-splitter-link-dependency-workaround`

Open items discovered during the investigation (the four below are cross-cutting; the last two were also mirrored conceptually to `.ignore/todo/todo.md`'s findings sections). Left open deliberately — each is a possible bug or a latent risk, not a completed item.

- [ ] **render-demo-link-graph-latent-gap**: The render/demo targets that compile `PartitionGizmoVisualizer.cpp` (`nosp_partition_gizmo_demo`, `nosp_viewer_presets_demo`, `nosp_viewer_presets_tests`) link no `PartitionGizmo.cpp` and no spatial sources, and `nosp_partition_gizmo_demo`'s `PartitionGizmoDemo.cpp` includes `MeshSplitter.hpp` while linking no `MeshSplitter.cpp`. This links today ONLY because `PartitionGizmoVisualizer` is fully self-contained and the demo touches just header-only `Triangle`/`Frustum`. Any future out-of-line call from `PartitionGizmoVisualizer.cpp` or `PartitionGizmoDemo.cpp` into `MeshSplitter`/`PartitionGizmo`/`ViewAlignedSplitter` recreates the exact silent-link bug just fixed — and the new `link-dependency-guard` will NOT catch it unless a `NOSP_MODULE_LINK_DEPS` row is added (Difficulty: Low, Effort: Low — `CMakeLists.txt`, `src/render/PartitionGizmoVisualizer.cpp`, `src/render/PartitionGizmoDemo.cpp`) — plan: .ignore/implementation/plan_render_demo_link_graph_latent_gap.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - The invariant "these targets are render-only and link no spatial/gizmo module" is enforced by the build check, not assumed.
    - `link-dependency-guard` covers the render-layer edges, not only the `PartitionGizmo.cpp` -> spatial edge.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `guard-rows-for-visualizer-edges`: add `NOSP_MODULE_LINK_DEPS` rows (or a documented exemption) for `PartitionGizmoVisualizer.cpp` and `PartitionGizmoDemo.cpp` so a new out-of-line call fails at configure instead of at link in one target.
    - [ ] `demo-meshsplitter-include-audit`: decide whether `PartitionGizmoDemo.cpp` should link `MeshSplitter.cpp` (it includes the header) or drop the include; it compiles today only because it never calls an out-of-line `MeshSplitter` symbol.
  - **Done when:** the render-only link surface is either guarded by the build check or explicitly documented as intentional.

- [ ] **test-suite-load-flakiness**: A full `ctest` run immediately after a full `ninja` build failed 5/38 — `compact_bvh_compressor`, `viewpoint_metric_profiler`, `dynamic_partition_controller` reported **Not Run**, and `split_constrained_builder`, `batch_data_collector` **Failed** — yet all five pass in isolation and in a calm full run (39/39 green). `split_constrained_builder` asserts a wall-clock budget (~350 ms) and `batch_data_collector` spawns the `nosp_datagen` subprocess, so both are load/timing-sensitive; the "Not Run" trio suggests cold-start/contention under load (Difficulty: Medium, Effort: Medium — `tests/spatial/test_split_constrained_builder.cpp`, `tests/spatial/test_batch_data_collector.cpp`, `CMakeLists.txt`)
  - **Targeted Goals:**
    - Timing-budget assertions cannot fail purely because the machine is busy (generous bound, or report-not-assert).
    - The "Not Run" cold-start failures are diagnosed rather than dismissed as flaky noise.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `timing-budget-robustness`: for wall-clock budgets like `split_constrained_builder`'s, assert a much looser bound, assert a machine-independent metric, or report the figure without failing under load.
    - [ ] `not-run-diagnosis`: reproduce the "Not Run" trio under induced load and capture whether it is a startup timeout, a crash, or the executable being momentarily locked (AV/Defender scan right after a build).
  - **Done when:** a full `ctest` run right after a full build is green, or any remaining variance is a diagnosed, documented non-flake.

- [ ] **partition-gizmo-vs-visualizer-name-collision**: `PartitionGizmo` (`include/nosp/render/PartitionGizmo.hpp`, `src/render/PartitionGizmo.cpp`) and `PartitionGizmoVisualizer` (`include/nosp/render/PartitionGizmoVisualizer.hpp`, `src/render/PartitionGizmoVisualizer.cpp`) are two DISTINCT classes with overlapping roles. The `demo-target-link-audit` sub-task above asserted that `nosp_partition_gizmo_demo` "compiles `PartitionGizmo.cpp`", which is false — that target compiles the standalone `PartitionGizmoVisualizer` and never touches `PartitionGizmo`, so it was never affected; the real defect was confined to `nosp_benchmark_gui_demo`. The mis-identification nearly caused adding spatial sources to a target that does not need them (Difficulty: Low, Effort: Low — `include/nosp/render/`, `src/render/`, this file) — plan: .ignore/implementation/plan_partition_gizmo_vs_visualizer_name_collision.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - The two classes' roles/ownership are unambiguous from their names or header docs.
    - Backlog claims about which target compiles which TU are verified against `CMakeLists.txt` before being quoted (a concrete instance of `unverified-backlog-blocker-claims`).
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `document-or-rename`: rename one class (e.g. the lighter `PartitionGizmoVisualizer`) or add header doc-comments stating which is the full-featured `PartitionGizmo` vs the standalone demo visualizer.
    - [ ] `correct-demo-target-link-audit`: annotate the `demo-target-link-audit` note above with the verified finding that only `nosp_benchmark_gui_demo` had the link defect.
  - **Done when:** a reader cannot mistake which class `nosp_partition_gizmo_demo` uses, and the backlog claim is corrected.

- [ ] **headroom-grep-misattribution**: Harness-side finding (DeepSeek Harness tooling, outside NOSP code; same class as `headroom-ccr-compression-lossy`): the `grep` tool returned matches attributed to `src/render/PartitionGizmoVisualizer.cpp` at line numbers beyond that file's length (268-382 for a 340-line file) containing symbols that exist nowhere in the repo (`gizmo_.SetViewDepthPlane`, `gizmo_.AddBoundingBox`); a subsequent clean grep and a `read` of the file found none of it. This nearly led to the wrong conclusion that `PartitionGizmoVisualizer` uses `PartitionGizmo` and depends on the spatial splitter (Difficulty: Low, Effort: Low — harness tooling; tracked here per "all findings recorded in tracker") — plan: .ignore/implementation/plan_headroom_grep_misattribution.md (Stage 1, Item 1)
  - **Note:** the misattribution surfaced only because a `read` of the same file contradicted it (line numbers past EOF are a strong tell). Confirm a surprising grep result with `read` before drawing a dependency conclusion.

## Real-Data Pipeline Runners & Architectural Remediation (2026-10-06): mirrors of `todo.md`

> Master entries, the Heightened Test Protocol (HTP) and the verified findings live in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) under *Real-Data Pipeline Runners & Architectural Remediation (2026-10-06 investigation)*. Tick here only when the master entry is ticked.

- [ ] **pipeline-runner-orchestrator**: `scripts
osp_pipeline.ps1`: 10 hash-chained stages, resume-by-hash, `-Visual <stage>`; retires the silent-success `train_models.ps1` — plan: [`.ignore/implementation/plan_pipeline_runner_orchestrator.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_pipeline_runner_orchestrator.md) — mirror of `todo.md`
- [ ] **collection-flow-viewer**: `nosp_collection_viewer`: live orbit/rays/cost-heatmap/family planes on the bunny; replay a `.nospds` with per-pose parity badge and `--verify-all` — plan: [`.ignore/implementation/plan_collection_flow_viewer.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_collection_flow_viewer.md) — mirror of `todo.md`
- [ ] **split-gallery-viewer**: `nosp_split_gallery`: bunny cut by every family side by side, candidate scrubber, camera-to-object forward-slide panel — plan: [`.ignore/implementation/plan_split_gallery_viewer.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_split_gallery_viewer.md) — mirror of `todo.md`
- [ ] **runtime-inference-replay-runner**: `nosp_runtime_replay`: real ONNX model on scripted camera paths through refit gate → cache → inference → stabilizer → rebuild; measures inferences/frame and cost vs SAH; removes `StubPredictor` — plan: [`.ignore/implementation/plan_runtime_inference_replay_runner.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_runtime_inference_replay_runner.md) — mirror of `todo.md`
- [ ] **placeholder-elimination-guard**: Remove synthetic scenes, stub predictors, dummy ONNX and silent-success scripts from all runtime/demo/CLI paths; CTest lint with an owner-mapped allowlist — plan: [`.ignore/implementation/plan_placeholder_elimination_guard.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_placeholder_elimination_guard.md) — mirror of `todo.md`
- [ ] **plane-validity-radius-heatmap**: Hold the best plane fixed while the camera moves around its pose; heat map of the radius where it keeps ≥ 97% of the gain over SAH; `.nospvrm` map + `RadiusMapGate` that skips inference inside it; path test vs every-frame and fixed gates — plan: [`.ignore/implementation/plan_plane_validity_radius_heatmap.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_plane_validity_radius_heatmap.md) — mirror of `todo.md`
- [ ] **cached-partition-buckets**: Suggest the optimal n cached splits from a pose × candidate gain-retention matrix (≥ 90% of the gain over SAH), coverage curve with knee + full-coverage n, region map, and a no-inference `BucketPartitionCache` that flips between prebuilt trees by camera region; compared with Model 1 / Model 2 on paths — plan: [`.ignore/implementation/plan_cached_partition_buckets.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_cached_partition_buckets.md) — mirror of `todo.md`
- [ ] **examples-category-folders**: Examples built into `build/examples/<category>/` (7 categories incl. Data Collection, Training & Evaluation) via `nosp_add_example`; manifest-driven dashboard + launcher (Difficulty: Medium, Effort: Medium — `CMakeLists.txt`, `cmake/NospExamples.cmake`, `scripts/dashboard.html`, `scripts/dashboard_server.ps1`) — plan: .ignore/implementation/plan_examples_category_folders.md (Stage 1, Item 1) — mirror of `todo.md`
- [ ] **example-step-player-framework**: Delay-stepped, self-verifying example framework (StepPlayer, narration, live invariants, pipeline strip, `--verify`, snapshots, hoisted SceneDraw) (Difficulty: Hard, Effort: High — `include/nosp/render/example/*.hpp`, `src/render/example/*.cpp`) — plan: .ignore/implementation/plan_example_step_player_framework.md (Stage 1, Item 1) — mirror of `todo.md`
- [ ] **pipeline-stage-examples**: One example per pipeline piece E01–E12 (mesh, Fibonacci orbit tour, rays, candidate sweep, forced build + traversal, collection loop, split gallery, audit, training replay, inference + rebuild, instance culling, backend comparison), each delay-stepped and self-verifying (Difficulty: Hard, Effort: High — `src/examples/<category>/*.cpp`, `src/render/example/models/*.cpp`) — plan: .ignore/implementation/plan_pipeline_stage_examples.md (Stage 1, Item 1) — mirror of `todo.md`
- [x] **demo-scenedraw-helper-migration**: Legacy demos' private orbit / model / plane / frustum helpers → SceneDraw, legacy feel preserved (`kLegacyDemoProfile`), pixel parity, duplication lint (mirror of todo.md, 2026-10-07) — plan: [`.ignore/implementation/plan_demo_scenedraw_helper_migration.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_demo_scenedraw_helper_migration.md)
- [x] **invariant-not-applicable-status**: Tri-state invariant results (`n/a` is never a pass), P/F/A counts, vacuity rule under `--verify-all-levels` (mirror of todo.md, 2026-10-07) — plan: [`.ignore/implementation/plan_invariant_not_applicable_status.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_invariant_not_applicable_status.md)
- [x] **example-hud-overlay-layout**: Shell-owned `HudLayout` with free slots, pure overlay rects, collision tests over a resolution grid, text ellipsis / wrap; fixes the E02/E04 overlaps (mirror of todo.md, 2026-10-07) — plan: [`.ignore/implementation/plan_example_hud_overlay_layout.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_example_hud_overlay_layout.md)
- [x] **neural-index-demo-bunny-instances**: `NOSPNeuralIndexDemo` on bunny instances from `test-scene-generator` instead of 500 random boxes; honest heuristic label; set-exact oracle parity (mirror of todo.md, 2026-10-07) — plan: [`.ignore/implementation/plan_neural_index_demo_bunny_instances.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_neural_index_demo_bunny_instances.md)
- [ ] **partitioner-gradient**: Runtime side of Phase 1: `StructureSwitchController` (all bucket structures prebuilt; ONNX or lookup predictor; per-cell hysteresis; switch = index swap, zero allocation) and `GradientSwitchIndex : SpatialIndex` registered in `ComparisonHarness`; `nosp_runtime_replay --predictor gradient` (Difficulty: Hard, Effort: High — `src/neural/StructureSwitchController.cpp`, `src/spatial/GradientSwitchIndex.cpp`, `src/tools/RuntimeReplay.cpp`) — plan: [`.ignore/implementation/plan_partitioner_gradient.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient.md) (Stage 1, Item 7) — mirror of `todo.md`
- [ ] **scenedraw-parity-evidence-correction**: Rewrite the parity report from measured output (222/373/460 px in timing text, not a 'lit shader'); re-capture 3 baselines (mirror of todo.md, 2026-10-07 audit follow-up) — plan: [`.ignore/implementation/plan_scenedraw_parity_evidence_correction.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_scenedraw_parity_evidence_correction.md)
- [ ] **viewerpresets-orbit-adapter-unification**: Remove ViewerPresets' private +X camera writer; `YawOrigin` in SceneDraw; extend the duplication lint (mirror of todo.md, 2026-10-07 audit follow-up) — plan: [`.ignore/implementation/plan_viewerpresets_orbit_adapter_unification.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewerpresets_orbit_adapter_unification.md)
- [ ] **e09-held-out-absence-invariant**: Restore E09's 3 honest-absence checks as an always-applicable invariant (mirror of todo.md, 2026-10-07 audit follow-up) — plan: [`.ignore/implementation/plan_e09_held_out_absence_invariant.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_e09_held_out_absence_invariant.md)
- [ ] **hud-overlay-rects-single-source**: Views draw from the declared overlay rects; text extents checked; fix the E09 overflow (mirror of todo.md, 2026-10-07 audit follow-up) — plan: [`.ignore/implementation/plan_hud_overlay_rects_single_source.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_hud_overlay_rects_single_source.md)
- [ ] **example-panel-text-fitting**: Narration ellipsis, invariant 2-line wrap, '+N more'; no mid-glyph cuts (mirror of todo.md, 2026-10-07 audit follow-up) — plan: [`.ignore/implementation/plan_example_panel_text_fitting.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_example_panel_text_fitting.md)
- [ ] **followup-backlog-tick-correction**: Re-derive the four premature ticks from fresh evidence; untick HUD; add Result blocks (mirror of todo.md, 2026-10-07 audit follow-up) — plan: [`.ignore/implementation/plan_followup_backlog_tick_correction.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_followup_backlog_tick_correction.md)
- [ ] **e12-backend-table-column-layout**: E12 table columns from the text bound; bars no longer cover the digits (mirror of todo.md, 2026-10-07 audit follow-up) — plan: [`.ignore/implementation/plan_e12_backend_table_column_layout.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_e12_backend_table_column_layout.md)
- [ ] **example-pfa-counts-pinned-all**: Pin the exact P/F/A for the 9 unpinned examples, plus a mutation check (mirror of todo.md, 2026-10-07 audit follow-up) — plan: [`.ignore/implementation/plan_example_pfa_counts_pinned_all.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_example_pfa_counts_pinned_all.md)
- [ ] **dispatch-debris-cleanup**: Delete ~2 GB of build trees, root logs, probe files and debug PNGs; ignore `build-*.log` (mirror of todo.md, 2026-10-07 audit follow-up) — plan: [`.ignore/implementation/plan_dispatch_debris_cleanup.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_dispatch_debris_cleanup.md)
