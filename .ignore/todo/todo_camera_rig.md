# NOSP Sub-Task: Camera Rig & Viewpoint Sampling (`todo_camera_rig.md`)
> Part of [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) | Spec reference: [architectural_solution.md §3.1](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md#31-orbit-camera-rig--ground-truth-collector-raylib-c20)

---

## Features & Task Specifications

- [ ] **camera-orbit-generator**: Generate spherical camera orbit poses around target 3D meshes using Fibonacci spiral and spherical coordinates with Raylib Camera3D (Difficulty: Medium, Effort: Medium — `src/camera/OrbitRig.cpp`, `include/nosp/camera/OrbitRig.hpp`) — plan: `.ignore/implementation/plan_camera_orbit_generator.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide uniform, deterministic sampling of camera viewpoints across a bounding sphere enclosing any input 3D mesh.
    - Produce Raylib `Camera3D` instances oriented toward the mesh centroid with valid Up vectors.
  - **Behaviors to Implement:**
    - Calculate tight object bounding sphere (center $\mathbf{c}$, radius $R$).
    - Generate $N$ viewpoints using Fibonacci lattice: $\theta_i = \arccos(1 - 2(i + 0.5)/N)$, $\phi_i = \pi(1 + \sqrt{5})i$.
    - Compute camera positions $\mathbf{p}_i = \mathbf{c} + (R \cdot \text{zoom}) \cdot [\sin\theta\cos\phi, \sin\theta\sin\phi, \cos\theta]^T$.
    - Orient camera with target $\mathbf{c}$ and stable Up vector $\mathbf{u} = (0, 1, 0)$ (handling pole singularities).
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `bounding-sphere-fit`: Fit enclosing sphere to Raylib `Mesh` / `Model` bounds.
      - [ ] Compute AABB extents and derive circumscribed sphere radius $R = \frac{1}{2} \|\mathbf{b}_{\max} - \mathbf{b}_{\min}\|$.
      - [ ] Allow configurable distance multiplier (default $1.5 \times R$ to ensure full view coverage).
    - [ ] `fibonacci-sphere-sampler`: Discretize camera positions.
      - [ ] Implement mathematical distribution for $N \in [64, 4096]$ viewpoints (ref: [camera_viewpoint_sampling.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Camera%20sampling/camera_viewpoint_sampling.md)).
      - [ ] Validate equidistant point spread with minimum nearest-neighbor distance checks.
    - [ ] `repulsion-relaxation-optimizer`: Electrostatic annealing (Thomson/Tammes).
      - [ ] Implement simulated annealing relaxation with inverse-square repulsion forces.
      - [ ] Cool down step size over 50–100 iterations to converge to near-optimal max-min spacing.
    - [ ] `raylib-camera-builder`: Construct `Camera3D` struct instances.
      - [ ] Set `position`, `target`, `up`, and `fovy` (e.g. $45^\circ$), `projection = CAMERA_PERSPECTIVE`.
      - [ ] Compute rotation quaternion $\mathbf{q} = (q_w, q_x, q_y, q_z)$ from view matrix.

- [ ] **pose-serializer**: Serialize and deserialize camera viewpoints to JSON, CSV, and contiguous binary buffers for ML pipeline ingestion (Difficulty: Low, Effort: Low — `src/camera/PoseSerializer.cpp`, `include/nosp/camera/PoseSerializer.hpp`) — plan: `.ignore/implementation/plan_pose_serializer.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide zero-copy binary serialization and standard JSON/CSV export formats for camera pose sequences.
    - Guarantee bit-exact reconstruction of camera poses between C++ Raylib sampling and Python PyTorch training.
  - **Behaviors to Implement:**
    - Export 7D pose vector $[p_x, p_y, p_z, q_w, q_x, q_y, q_z]$ alongside camera metadata (FOV, aspect ratio).
    - Provide high-throughput binary dump for fast batch loading during training dataset creation.
    - Validate schema consistency and floating-point precision tolerances ($< 10^{-6}$).
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `pose-binary-format`: Define compact binary record structure.
      - [ ] Fixed 32-byte POD struct: `float pos[3]`, `float rot[4]`, `float fov`.
      - [ ] Contiguous memory dumping via `std::ofstream::write`.
    - [ ] `pose-csv-json-exporter`: Structured dataset export for offline tools.
      - [ ] Export CSV with columns `pos_x,pos_y,pos_z,rot_w,rot_x,rot_y,rot_z,fov`.
      - [ ] JSON export with viewpoint index and bounding sphere metadata.

- [x] **viewpoint-metric-profiler**: Measure viewpoint-specific rendering metrics including traversal depth, overdraw, and ray intersections (Difficulty: Hard, Effort: High — `src/camera/ViewpointMetricProfiler.cpp`, `include/nosp/camera/ViewpointMetricProfiler.hpp`) — plan: `.ignore/implementation/plan_viewpoint_metric_profiler.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Quantify the spatial partition efficiency of candidate split planes from the exact perspective of a given camera viewpoint.
    - Provide ground truth objective loss metrics driving optimal split selection.
  - **Behaviors to Implement:**
    - Cast an $M \times M$ grid of camera rays through the camera frustum into partitioned bounding boxes.
    - Count total Ray-AABB intersection evaluations and triangle intersection tests.
    - Estimate occlusion potential by measuring front-to-back sub-box overlap along view rays.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `camera-ray-grid-generator`: Generate frustum ray grid.
      - [x] Sample $M \times M$ rays (e.g. $32 \times 32$ or $64 \times 64$) across normalized screen coordinates.
      - [x] Construct Ray using `GetScreenToWorldRay` or Raylib matrix unprojection.
    - [x] `ray-box-traversal-counter`: Count ray traversal steps through candidate sub-volumes.
      - [x] Test ray against Sub-AABB 1 and Sub-AABB 2.
      - [x] Record early-exit opportunities when front box completely obscures back box.
    - [x] `viewpoint-cost-scoring`: Compute compound objective score for candidate partition.
      - [x] Score $C = w_1 N_{\text{box\_hits}} + w_2 N_{\text{tri\_tests}} + w_3 A_{\text{overlap}}$.
