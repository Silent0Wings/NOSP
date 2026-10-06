# NOSP Sub-Task: Camera Rig & Viewpoint Sampling (`todo_camera_rig.md`)
> Part of [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) | Spec reference: [architectural_solution.md §3.1](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md#31-orbit-camera-rig--ground-truth-collector-raylib-c20)

---

## Features & Task Specifications

- [x] **camera-orbit-generator**: Generate spherical camera orbit poses around target 3D meshes using Fibonacci spiral and spherical coordinates with Raylib Camera3D (Difficulty: Medium, Effort: Medium — `src/camera/OrbitRig.cpp`, `include/nosp/camera/OrbitRig.hpp`) — plan: `.ignore/implementation/plan_camera_orbit_generator.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide uniform, deterministic sampling of camera viewpoints across a bounding sphere enclosing any input 3D mesh.
    - Produce Raylib `Camera3D` instances oriented toward the mesh centroid with valid Up vectors.
  - **Behaviors Implemented:**
    - Calculate tight object bounding sphere (center $\mathbf{c}$, radius $R$).
    - Generate $N$ viewpoints using Fibonacci lattice: $\theta_i = \arccos(1 - 2(i + 0.5)/N)$, $\phi_i = \pi(1 + \sqrt{5})i$.
    - Compute camera positions $\mathbf{p}_i = \mathbf{c} + (R \cdot \text{zoom}) \cdot [\sin\theta\cos\phi, \sin\theta\sin\phi, \cos\theta]^T$.
    - Orient camera with target $\mathbf{c}$ and stable Up vector $\mathbf{u} = (0, 1, 0)$ with pole singularity handling.
    - Verified by `tests/camera/test_orbit_rig.cpp` and `nosp_orbit_demo.exe`.

- [x] **pose-serializer**: Serialize and deserialize camera viewpoints to JSON, CSV, and contiguous binary buffers for ML pipeline ingestion (Difficulty: Low, Effort: Low — `src/camera/PoseSerializer.cpp`, `include/nosp/camera/PoseSerializer.hpp`) — plan: `.ignore/implementation/plan_pose_serializer.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide zero-copy binary serialization and standard JSON/CSV export formats for camera pose sequences.
    - Guarantee bit-exact reconstruction of camera poses between C++ Raylib sampling and Python PyTorch training.
  - **Behaviors Implemented:**
    - Export 7D pose vector $[p_x, p_y, p_z, q_w, q_x, q_y, q_z]$ alongside camera metadata (FOV, aspect ratio).
    - Compact binary record format (`PoseBinaryRecord`) for high-throughput batch loading.
    - Verified by `tests/camera/test_pose_serializer.cpp`.

- [x] **viewpoint-metric-profiler**: Measure viewpoint-specific rendering metrics including traversal depth, overdraw, and ray intersections (Difficulty: Hard, Effort: High — `src/camera/ViewpointMetricProfiler.cpp`, `include/nosp/camera/ViewpointMetricProfiler.hpp`) — plan: `.ignore/implementation/plan_viewpoint_metric_profiler.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Quantify the spatial partition efficiency of candidate split planes from the exact perspective of a given camera viewpoint.
    - Provide ground truth objective loss metrics driving optimal split selection.
  - **Behaviors Implemented:**
    - Cast an $M \times M$ grid of camera rays through the camera frustum into partitioned bounding boxes.
    - Count total Ray-AABB intersection evaluations and triangle intersection tests.
    - Estimate occlusion potential by measuring front-to-back sub-box overlap along view rays.
    - Verified by `tests/camera/test_viewpoint_metric_profiler.cpp`.

## Real-Data Pipeline Runners & Architectural Remediation (2026-10-06): mirrors of `todo.md`

> Master entries, the Heightened Test Protocol (HTP) and the verified findings live in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) under *Real-Data Pipeline Runners & Architectural Remediation (2026-10-06 investigation)*. Tick here only when the master entry is ticked.

- [ ] **orbit-repulsion-relaxation**: Fibonacci + 50–100 annealed Thomson repulsion steps (design_intent §2), with spacing telemetry; `camera-orbit-generator` shipped without it — plan: [`.ignore/implementation/plan_orbit_repulsion_relaxation.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_orbit_repulsion_relaxation.md) — mirror of `todo.md`
- [ ] **multi-distance-orbit-sampling**: Fibonacci camera rig over many camera distances (shells sharing one direction set, or log-uniform radii); the fixed auto-fit radius was a bootstrap value. Measured: 4/6 distance shells LEARNABLE, pooled oracle gain 1.25 % (`radius_sweep/RADIUS_SWEEP_REPORT.md`) — plan: [`.ignore/implementation/plan_multi_distance_orbit_sampling.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_multi_distance_orbit_sampling.md) — mirror of `todo.md`
