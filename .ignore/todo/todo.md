# NOSP Master Task Tracker (`todo.md`)
## Neural Optimal Spatial Partitioning Implementation Plan (Raylib & C++20 High-Performance Engine)

> **Traceability Root:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) | **Operating Protocols:** [WORKFLOW_PROMPTS.md](file:///c:/Users/silent/Github/NOSP-/.ignore/WORKFLOW_PROMPTS.md)

---

## Sub-Category Index

- [todo_camera_rig.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_camera_rig.md) — Orbit Camera Rig & Viewpoint Sampling
- [todo_spatial_splitting.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_spatial_splitting.md) — Spatial Splitting & Ground Truth Slicing
- [todo_models_ml.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_models_ml.md) — Neural Models & Machine Learning Pipeline
- [todo_raylib_integration.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_raylib_integration.md) — Raylib Engine Integration & Runtime Inference
- [todo_benchmarking.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_benchmarking.md) — Comparative Benchmarking & Telemetry

---

## Master Feature Roadmap & Implementation Tasks

### Phase 0: Architecture Scaffolding & Specialization Directories
- [ ] **scripts-specialization-scaffolding**: Establish C++20 directory layout, include guards, namespaces, and core type definitions across `include/nosp/` and `src/` (Difficulty: Low, Effort: Low — `include/nosp/`) — plan: `.ignore/implementation/plan_scripts_specialization_scaffolding.md` (Stage 1, Item 1)

### Phase 1: Viewpoint Sampling & Data Engine
- [ ] **camera-orbit-generator**: Generate spherical camera orbit poses around target 3D meshes using Fibonacci spiral and spherical coordinates with Raylib Camera3D (Difficulty: Medium, Effort: Medium — `src/camera/OrbitRig.cpp`, `include/nosp/camera/OrbitRig.hpp`) — plan: `.ignore/implementation/plan_camera_orbit_generator.md` (Stage 1, Item 1)
- [ ] **pose-serializer**: Serialize and deserialize camera viewpoints to JSON, CSV, and contiguous binary buffers for ML pipeline ingestion (Difficulty: Low, Effort: Low — `src/camera/PoseSerializer.cpp`, `include/nosp/camera/PoseSerializer.hpp`) — plan: `.ignore/implementation/plan_pose_serializer.md` (Stage 1, Item 1)
- [ ] **viewpoint-metric-profiler**: Measure viewpoint-specific rendering metrics including traversal depth, overdraw, and ray intersections (Difficulty: Hard, Effort: High — `src/camera/ViewpointMetricProfiler.cpp`, `include/nosp/camera/ViewpointMetricProfiler.hpp`) — plan: `.ignore/implementation/plan_viewpoint_metric_profiler.md` (Stage 1, Item 1)
- [ ] **mesh-slicing-engine**: Partition 3D mesh geometry along axis-aligned planes into dual sub-bounding volumes (Difficulty: Hard, Effort: High — `src/spatial/MeshSplitter.cpp`, `include/nosp/spatial/MeshSplitter.hpp`) — plan: `.ignore/implementation/plan_mesh_slicing_engine.md` (Stage 1, Item 1)
- [ ] **optimal-slice-evaluator**: Evaluate candidate partition splits against viewpoint profiler metrics to determine ground truth optimal slices (Difficulty: Hard, Effort: Medium — `src/spatial/OptimalSliceEvaluator.cpp`, `include/nosp/spatial/OptimalSliceEvaluator.hpp`) — plan: `.ignore/implementation/plan_optimal_slice_evaluator.md` (Stage 1, Item 1)
- [ ] **baseline-static-partitioner**: Implement standardized C++20 spatial partition adapters behind common `SpatialIndex` interface: Brute Force oracle, Uniform Grid (`sparse_spatial_hash`), Octree (`attcs/Octree`), and BVH (`madmann91/bvh`) (Difficulty: Medium, Effort: Medium — `src/spatial/`) — plan: `.ignore/implementation/plan_baseline_static_partitioner.md` (Stage 1, Item 1)
- [ ] **batch-data-collector**: Automated batch pipeline collecting thousands of `(CameraPose, OptimalSplit)` pairs across orbital samples (Difficulty: Medium, Effort: Medium — `src/spatial/BatchDataCollector.cpp`, `include/nosp/spatial/BatchDataCollector.hpp`) — plan: `.ignore/implementation/plan_batch_data_collector.md` (Stage 1, Item 1)
- [ ] **pca-oriented-partitioner**: Implement fast non-neural oriented spatial partitioner using Principal Component Analysis on primitive covariance (Difficulty: Medium, Effort: Medium — `src/spatial/PCAOrientedIndex.cpp`, `include/nosp/spatial/PCAOrientedIndex.hpp`) — plan: `.ignore/implementation/plan_pca_oriented_partitioner.md` (Stage 1, Item 1)

### Phase 2: Machine Learning & Model Training
- [ ] **dataset-preprocessor**: Ingest raw dataset files, apply feature normalization, and construct PyTorch Datasets/DataLoaders (Difficulty: Low, Effort: Low — `tools/training/dataset_preprocessor.py`) — plan: `.ignore/implementation/plan_dataset_preprocessor.md` (Stage 1, Item 1)
- [ ] **model1-generalizer**: Design and train Model 1 for continuous spatial split generalization across unseen camera trajectories (Difficulty: Medium, Effort: Medium — `tools/training/model1_generalizer.py`) — plan: `.ignore/implementation/plan_model1_generalizer.md` (Stage 1, Item 1)
- [ ] **model2-learned-lut**: Implement Model 2 as a high-capacity memorized lookup table for discrete camera trajectories (Difficulty: Medium, Effort: Low — `tools/training/model2_learned_lut.py`) — plan: `.ignore/implementation/plan_model2_learned_lut.md` (Stage 1, Item 1)
- [ ] **onnx-exporter-validator**: Export trained PyTorch models to ONNX and validate execution consistency via ONNX Runtime (Difficulty: Low, Effort: Low — `tools/training/export_onnx.py`) — plan: `.ignore/implementation/plan_onnx_exporter_validator.md` (Stage 1, Item 1)
- [ ] **view-conditioned-parameter-predictor**: Implement neural parameter proposal network predicting oriented split parameters wrapped around deterministic C++ partition builder (Difficulty: Hard, Effort: High — `tools/training/view_parameter_predictor.py`, `src/neural/ViewParameterPredictor.cpp`, `include/nosp/neural/ViewParameterPredictor.hpp`) — plan: `.ignore/implementation/plan_view_conditioned_parameter_predictor.md` (Stage 1, Item 1)

### Phase 3: Raylib Engine Integration & Runtime Inference
- [ ] **onnxruntime-runtime-bridge**: Configure ONNX Runtime C++ environment and execute low-latency neural forward passes (Difficulty: Medium, Effort: Medium — `src/neural/OnnxRuntimeBridge.cpp`, `include/nosp/neural/OnnxRuntimeBridge.hpp`) — plan: `.ignore/implementation/plan_onnxruntime_runtime_bridge.md` (Stage 1, Item 1)
- [ ] **pose-tensor-encoder**: Transform real-time Raylib Camera3D state into model-compatible normalized 7D input tensors (Difficulty: Low, Effort: Low — `src/neural/PoseTensorEncoder.cpp`, `include/nosp/neural/PoseTensorEncoder.hpp`) — plan: `.ignore/implementation/plan_pose_tensor_encoder.md` (Stage 1, Item 1)
- [ ] **dynamic-partition-controller**: Bridge ONNX predictions to real-time spatial partition bounds and sub-volume selection (Difficulty: Hard, Effort: High — `src/neural/DynamicPartitionController.cpp`, `include/nosp/neural/DynamicPartitionController.hpp`) — plan: `.ignore/implementation/plan_dynamic_partition_controller.md` (Stage 1, Item 1)
- [ ] **raylib-instanced-renderer**: High-performance Raylib rendering pipeline using DrawMeshInstanced with controlled submission (Difficulty: Hard, Effort: Medium — `src/render/InstancedRenderer.cpp`, `include/nosp/render/InstancedRenderer.hpp`) — plan: `.ignore/implementation/plan_raylib_instanced_renderer.md` (Stage 1, Item 1)
- [ ] **partition-gizmo-visualizer**: Raylib 3D wireframe visualizer for bounding volumes, splitting planes, and frustum lines (Difficulty: Low, Effort: Low — `src/render/PartitionGizmoVisualizer.cpp`, `include/nosp/render/PartitionGizmoVisualizer.hpp`) — plan: `.ignore/implementation/plan_partition_gizmo_visualizer.md` (Stage 1, Item 1)
- [ ] **telemetry-overlay-hud**: On-screen 2D HUD displaying real-time metrics, active backend, and framerate (Difficulty: Low, Effort: Low — `src/render/TelemetryOverlayHud.cpp`, `include/nosp/render/TelemetryOverlayHud.hpp`) — plan: `.ignore/implementation/plan_telemetry_overlay_hud.md` (Stage 1, Item 1)

### Phase 4: Comparative Benchmarking (`compare`)
- [ ] **comparison-harness**: Unified test harness executing side-by-side benchmarking across all spatial partition backends (Difficulty: Medium, Effort: Medium — `src/benchmark/ComparisonHarness.cpp`, `include/nosp/benchmark/ComparisonHarness.hpp`) — plan: `.ignore/implementation/plan_comparison_harness.md` (Stage 1, Item 1)
- [ ] **metrics-telemetry-collector**: Collect isolated CPU/GPU timings using Google Benchmark and Tracy profiler zones (Difficulty: Medium, Effort: Medium — `src/benchmark/MetricsCollector.cpp`, `include/nosp/benchmark/MetricsCollector.hpp`) — plan: `.ignore/implementation/plan_metrics_telemetry_collector.md` (Stage 1, Item 1)
- [ ] **automated-report-exporter**: Generate publication-ready CSV and Markdown performance comparison reports (Difficulty: Low, Effort: Low — `src/benchmark/ReportExporter.cpp`, `include/nosp/benchmark/ReportExporter.hpp`) — plan: `.ignore/implementation/plan_automated_report_exporter.md` (Stage 1, Item 1)
