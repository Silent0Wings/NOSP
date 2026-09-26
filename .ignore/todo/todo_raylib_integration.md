# NOSP Sub-Task: Raylib Engine Integration & Runtime Inference (`todo_raylib_integration.md`)
> Part of [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) | Spec reference: [architectural_solution.md §4](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md#4-technical-implementation-plan-in-c20--raylib)

---

## Features & Task Specifications

- [ ] **onnxruntime-runtime-bridge**: Configure ONNX Runtime C++ environment and execute low-latency neural forward passes (Difficulty: Medium, Effort: Medium — `src/neural/OnnxRuntimeBridge.cpp`, `include/nosp/neural/OnnxRuntimeBridge.hpp`) — plan: `.ignore/implementation/plan_onnxruntime_runtime_bridge.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide a zero-allocation, thread-safe C++ interface to load and execute `.onnx` models.
    - Support CPU execution provider with optional DirectML/CUDA acceleration.
  - **Behaviors to Implement:**
    - Initialize `Ort::Env` and configure `Ort::SessionOptions` (graph optimization `ORT_ENABLE_ALL`, intra-op threads).
    - Load `.onnx` models (`assets/neural/nosp_model1.onnx` or `nosp_model2.onnx`).
    - Allocate persistent input/output float arrays and construct non-owning `Ort::Value` tensor views.
    - Execute forward pass synchronously in `< 0.05ms` on CPU.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `ort-environment-init`: Initialize `Ort::Env` and session options.
    - [ ] `model-loading-and-validation`: Load model file and inspect input/output node names and tensor shapes.
    - [ ] `zero-alloc-tensor-buffer`: Bind persistent memory buffers via `Ort::Value::CreateTensor`.
    - [ ] `inference-execution`: Execute `session.Run()` and expose raw float output pointers.

- [ ] **pose-tensor-encoder**: Transform real-time Raylib Camera3D state into model-compatible normalized 7D input tensors (Difficulty: Low, Effort: Low — `src/neural/PoseTensorEncoder.cpp`, `include/nosp/neural/PoseTensorEncoder.hpp`) — plan: `.ignore/implementation/plan_pose_tensor_encoder.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Convert Raylib `Camera3D` position, target, and up vectors into a normalized 7D vector $[p_x, p_y, p_z, q_w, q_x, q_y, q_z]$.
    - Guarantee zero dynamic memory allocation per frame.
  - **Behaviors to Implement:**
    - Extract view orientation quaternion from `MatrixLookAt(camera.position, camera.target, camera.up)`.
    - Normalize position by scene bounding radius: $\hat{\mathbf{p}} = (\mathbf{p} - \mathbf{c}) / R$.
    - Ensure quaternion canonicalization ($q_w \ge 0$).
    - Write directly into pre-allocated memory buffer.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `camera-to-quaternion`: Implement robust conversion from view matrix to unit quaternion.
    - [ ] `feature-normalization`: Apply bounding sphere center and scale transformation.
    - [ ] `direct-buffer-write`: Write directly into `std::array<float, 7>` target buffer.

- [ ] **dynamic-partition-controller**: Bridge ONNX predictions to real-time spatial partition bounds and sub-volume selection (Difficulty: Hard, Effort: High — `src/neural/DynamicPartitionController.cpp`, `include/nosp/neural/DynamicPartitionController.hpp`) — plan: `.ignore/implementation/plan_dynamic_partition_controller.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Consume predicted split parameters $(\text{axis}, \text{offset})$ and dynamically reconstruct view-optimal child bounding boxes.
    - Enable real-time dynamic switching between Model 1 (continuous) and Model 2 (LUT).
  - **Behaviors to Implement:**
    - Decode output tensors: find $\arg\max$ of axis logits $\in \{0, 1, 2\}$ and clamp offset $t \in [0.05, 0.95]$.
    - Recompute child AABBs for the target mesh based on predicted split plane.
    - Expose predicted split to rendering and culling subsystems.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `split-parameter-decoder`: Extract axis index and offset value from logits.
    - [ ] `runtime-aabb-rebuilder`: Compute updated child AABBs using mesh bounds.
    - [ ] `model-switch-handler`: Allow runtime toggling between Model 1, Model 2, and static baseline.

- [ ] **raylib-instanced-renderer**: High-performance Raylib rendering pipeline using DrawMeshInstanced with controlled submission (Difficulty: Hard, Effort: Medium — `src/render/InstancedRenderer.cpp`, `include/nosp/render/InstancedRenderer.hpp`) — plan: `.ignore/implementation/plan_raylib_instanced_renderer.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Eliminate draw call bottlenecks by rendering visible instances via Raylib `DrawMeshInstanced()`.
    - Provide transparent, explicit submission with zero hidden engine culling.
  - **Behaviors to Implement:**
    - Extract 6 frustum clipping planes from Raylib Camera view & projection matrices.
    - Run standardized AABB-Frustum intersection test across partitioned sub-volumes or candidate instances.
    - Collect visible instance transform matrices into contiguous pre-allocated buffer.
    - Submit single `DrawMeshInstanced()` call per mesh group.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `frustum-extractor`: Implement Gribb-Hartmann 6-plane extraction from view-projection matrix.
    - [ ] `common-aabb-frustum-test`: Implement shared intersection test for exact comparability.
    - [ ] `instanced-mesh-submission`: Fill transform buffer and call `DrawMeshInstanced()`.

- [ ] **partition-gizmo-visualizer**: Raylib 3D wireframe visualizer for bounding volumes, splitting planes, and frustum lines (Difficulty: Low, Effort: Low — `src/render/PartitionGizmoVisualizer.cpp`, `include/nosp/render/PartitionGizmoVisualizer.hpp`) — plan: `.ignore/implementation/plan_partition_gizmo_visualizer.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Render real-time visual feedback of active spatial partitioning structures.
    - Visually differentiate visible vs culled sub-volumes and camera viewing frustum.
  - **Behaviors to Implement:**
    - Draw wireframe bounding boxes (`DrawBoundingBox`) with color coding (Green = visible, Red = culled).
    - Draw semi-transparent slicing plane at predicted position and orientation.
    - Draw camera orbit trajectory path and viewpoint sample points.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `wireframe-box-drawer`: Render bounding boxes with visibility color coding.
    - [ ] `slice-plane-drawer`: Render planar quad or wireframe grid at split offset.
    - [ ] `frustum-wireframe-drawer`: Render camera frustum edges in 3D space.

- [ ] **telemetry-overlay-hud**: On-screen 2D HUD displaying real-time metrics, active backend, and framerate (Difficulty: Low, Effort: Low — `src/render/TelemetryOverlayHud.cpp`, `include/nosp/render/TelemetryOverlayHud.hpp`) — plan: `.ignore/implementation/plan_telemetry_overlay_hud.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Present live performance metrics and partitioning states directly in the Raylib window.
  - **Behaviors to Implement:**
    - Render FPS, frame time (ms), spatial query latency (µs), and neural inference latency (µs).
    - Display visible instance count vs total instance count and culled percentage.
    - Show current active backend name (`Brute Force`, `Uniform Grid`, `Octree`, `BVH`, `NOSP Model 1`, `NOSP Model 2`).
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `hud-text-rendering`: Render stats using Raylib `DrawText()` / `DrawTextEx()`.
    - [ ] `hud-panel-styling`: Glassmorphism / semi-transparent background card.
    - [ ] `interactive-toggle`: Toggle HUD visibility with keyboard shortcut (e.g. `F1` or `H`).

- [ ] **scripts-specialization-scaffolding**: C++20 directory layout, include guards, namespaces, and core type definitions (Difficulty: Low, Effort: Low — `include/nosp/`) — plan: `.ignore/implementation/plan_scripts_specialization_scaffolding.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Establish clean architecture, common types, and compile-time constants for the entire C++ codebase.
  - **Behaviors to Implement:**
    - Define namespaces: `nosp::camera`, `nosp::spatial`, `nosp::neural`, `nosp::render`, `nosp::benchmark`.
    - Provide shared structs: `Frustum`, `FrustumPlane`, `SpatialSplit`, `CameraPoseRecord`.
    - Ensure clean compilation with MSVC, Clang, and GCC under `-std=c++20`.
