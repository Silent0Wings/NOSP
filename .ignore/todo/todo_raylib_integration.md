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

- [ ] **viewer-presets-api-defects**: Two API/contract defects in `ViewerPresets` found while building `nosp_viewer_presets_demo` (Difficulty: Low, Effort: Low — `src/render/ViewerPresets.cpp`, `include/nosp/render/ViewerPresets.hpp`)
  - [ ] `viewer-controller-input-double-run`: `ViewerController::Update()` internally calls `HandleGlobalInput()` (`src/render/ViewerPresets.cpp:264-269`), so any "HandleGlobalInput() then Update()" frame recipe double-fires every hotkey (SPACE/H/G toggle twice = no-ops, TAB cycles twice, R bumps capture twice). Split the input pass out of `Update()` or document "call `Update()` alone" in `ViewerPresets.hpp`.
  - [ ] `viewer-presets-m-hotkey-doc-mismatch`: `include/nosp/render/ViewerPresets.hpp:134` documents hotkeys "(TAB, 1-3, SPACE, H, G, M, R)" but `HandleGlobalInput()` has no `KEY_M` branch — implement `M` or fix the doc comment.

- [ ] **gizmo-depth-plane-visual-verification**: Verify the view-aligned depth-plane gizmo in a real window — the sliding plane, distance indicator, readout and the `[`, `]` and SPACE keys are implemented but only their headless no-op safety is tested (Difficulty: Low, Effort: Low — `src/render/PartitionGizmo.cpp`, `tests/render/test_partition_gizmo.cpp`)
  - **Targeted Goals:**
    - Confirm in a running window that the translucent plane is perpendicular to the camera look vector and sits at the split distance.
    - Confirm the readout renders correctly and that the three controls behave as documented.
  - [ ] `windowed-gizmo-run`: run the partition gizmo demo or the viewer and eyeball the plane, the camera-to-plane distance indicator and the readout.
  - [ ] `readout-placement-check`: confirm `RenderViewDepthReadout` is called outside `BeginMode3D` — inside it the perspective matrix skews the glyphs.
  - [ ] `interactive-key-check`: verify `[` slides toward the camera, `]` slides away, and SPACE snaps to the predicted distance, with both band ends clamping.
  - **Done when:** the plane, indicator, readout and all three controls are confirmed working in a real window and that confirmation is recorded in this entry.
  - **Note:** the pure logic — readout formatting, key routing, NaN safety and band clamping — is already covered by headless tests; what is missing is any human-visible confirmation.

- [ ] **run-app-launcher-path-defect**: Fix executable launch path in `scripts/run_app.bat` and `scripts/run_app.ps1` — engine builds to `build/bin/nosp_app.exe` but scripts look for `build/nosp_app.exe` (Difficulty: Low, Effort: Low — `scripts/run_app.bat`, `scripts/run_app.ps1`, `scripts/build.bat`)
  - **Symptom:** Running `scripts\run_app.bat` outputs `The system cannot find the file build\nosp_app.exe.` after a successful build because CMake outputs the main binary to `build\bin\nosp_app.exe`.
  - **Targeted Goals:**
    - Correct the target executable path to `build\bin\nosp_app.exe` in both batch and PowerShell launchers.
    - Synchronize the success message in `scripts/build.bat` and `scripts/build.ps1` to accurately report `build\bin\nosp_app.exe`.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `run-app-bat-path-fix`: Update `scripts/run_app.bat` check and start target from `build\nosp_app.exe` to `build\bin\nosp_app.exe`.
    - [ ] `run-app-ps1-path-fix`: Update `scripts/run_app.ps1` `$ExePath` from `build\nosp_app.exe` to `build\bin\nosp_app.exe`.
    - [ ] `build-script-echo-fix`: Update `scripts/build.bat` and `scripts/build.ps1` status message to report `build\bin\nosp_app.exe`.
  - **Done when:** `scripts\run_app.bat` and `scripts\run_app.ps1` launch `nosp_app.exe` cleanly without path errors after building.
