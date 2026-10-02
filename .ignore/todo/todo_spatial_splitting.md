# NOSP Sub-Task: Spatial Splitting & Ground Truth Slicing (`todo_spatial_splitting.md`)
> Part of [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) | Spec reference: [architectural_solution.md §3.2](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md#32-spatial-splitting-mechanics-c-mesh-slicing)

---

## Features & Task Specifications

- [x] **mesh-slicing-engine**: Partition 3D mesh geometry along axis-aligned planes into dual sub-bounding volumes (Difficulty: Hard, Effort: High — `src/spatial/MeshSplitter.cpp`, `include/nosp/spatial/MeshSplitter.hpp`) — plan: `.ignore/implementation/plan_mesh_slicing_engine.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide robust, deterministic geometric decomposition of input meshes across $X, Y, Z$ planes at continuous offsets.
    - Compute tight child Axis-Aligned Bounding Boxes (AABBs) for downstream traversal and culling testing.
  - **Behaviors to Implement:**
    - Accept a splitting plane defined by normal $\vec{n} \in \{ (1,0,0), (0,1,0), (0,0,1) \}$ and scalar offset $d \in [0, 1]$.
    - Classify mesh triangles into Sub-AABB 1 (positive half-space) and Sub-AABB 2 (negative half-space) based on centroid position.
    - Compute tight minimum/maximum world-space bounds for both resulting sub-partitions.
    - Provide polygon clipping mode splitting intersecting triangles along the plane for exact surface decomposition.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `plane-equation-definition`: Formulate plane representations.
      - [ ] Support orthogonal normal vectors $\vec{n}_X = (1,0,0), \vec{n}_Y = (0,1,0), \vec{n}_Z = (0,0,1)$.
      - [ ] Map normalized offset $t \in [0, 1]$ to world coordinate $d = b_{\min,\text{axis}} + t(b_{\max,\text{axis}} - b_{\min,\text{axis}})$.
    - [ ] `triangle-halfspace-classification`: Fast centroid-based partitioning.
      - [ ] Iterate mesh triangle index buffer.
      - [ ] Calculate triangle geometric centroid $\mathbf{c}_\Delta = \frac{1}{3}(\mathbf{v}_1 + \mathbf{v}_2 + \mathbf{v}_3)$.
      - [ ] Evaluate signed distance $h = \vec{n} \cdot \mathbf{c}_\Delta - d$ to assign triangles.
    - [ ] `sub-aabb-bounds-computation`: Compute tight child bounding volumes.
      - [ ] Compute minimal bounding extents $\mathbf{b}_{\min}^{(1)}, \mathbf{b}_{\max}^{(1)}$ and $\mathbf{b}_{\min}^{(2)}, \mathbf{b}_{\max}^{(2)}$.
      - [ ] Calculate child surface areas and bounding box overlap volume.

- [ ] **optimal-slice-evaluator**: Evaluate candidate partition splits against viewpoint profiler metrics to determine ground truth optimal slices (Difficulty: Hard, Effort: Medium — `src/spatial/OptimalSliceEvaluator.cpp`, `include/nosp/spatial/OptimalSliceEvaluator.hpp`) — plan: `.ignore/implementation/plan_optimal_slice_evaluator.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Perform systematic parameter sweeps over candidate axes $\{X, Y, Z\}$ and offsets $t \in [0.1, 0.9]$ for each camera pose.
    - Select the split configuration that minimizes viewpoint traversal cost and overdraw.
  - **Behaviors to Implement:**
    - Score candidates using the compound cost objective $C(slice \mid pose)$.
    - Record winner split $slice^* = (\text{axis}^*, \text{offset}^*)$ with corresponding cost delta over unpartitioned mesh.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `candidate-grid-generator`: Discretize candidate search space.
      - [x] Generate candidate tuples $(\text{axis}, t)$ for axes $X, Y, Z$ with step size $\Delta t = 0.05$ (17 candidate offsets per axis).
    - [x] `viewpoint-cost-evaluator`: Run metric evaluation across candidates.
      - [x] Profile each candidate using `ViewpointMetricProfiler`.
      - [x] Enforce minimum triangle ratio constraint (avoid degenerate partitions with $< 5\%$ triangles).
    - [x] `ground-truth-label-selector`: Select and record minimum-cost partition configuration.
    - [ ] `runnable-evaluator-demo`: Interactive Raylib visual demo (`nosp_evaluator_demo`) showing 3D camera path, frustum rays, candidate split plane visualization, and real-time candidate cost curve sweeps ($t \in [0, 1]$ across X, Y, Z).

- [ ] **baseline-static-partitioner**: Implement standardized C++20 spatial partition adapters behind common `SpatialIndex` interface (Difficulty: Medium, Effort: Medium — `src/spatial/BruteForceIndex.cpp`, `src/spatial/UniformGridIndex.cpp`, `src/spatial/OctreeIndex.cpp`, `src/spatial/BVHIndex.cpp`) — plan: `.ignore/implementation/plan_baseline_static_partitioner.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide four classical spatial partition backends behind the unified `SpatialIndex` interface.
    - Integrate reputable header-only C++20 libraries: `attcs/Octree` (OrthoTree), `queelius/sparse_spatial_hash`, and `madmann91/bvh`.
    - Provide `BruteForceIndex` as the correctness oracle for all query results.
  - **Behaviors to Implement:**
    - Implement `Build`, `Update`, `Query`, and `MemoryUsage` for each backend.
    - Ensure all queries output visible object IDs tested against the shared 6-plane Frustum test.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `brute-force-oracle`: Linear loop testing all bounding boxes against frustum.
    - [ ] `uniform-grid-adapter`: Wrap `sparse_spatial_hash` to index candidate cells and query frustum bounds.
    - [ ] `orthotree-octree-adapter`: Wrap `attcs/Octree` with bounding box storage and frustum traversal.
    - [ ] `bvh-adapter`: Wrap `madmann91/bvh` SAH builder with iterative frustum-versus-node-AABB visitor.
    - [ ] `indexicon-adapter`: Wrap `Indexicon` single-file templates (`kdtree.hpp`, `quadtree.hpp`, `rtree_mbr.hpp`) with coordinate-transform orientation support.

- [ ] **batch-data-collector**: Automated batch pipeline collecting thousands of `(CameraPose, OptimalSplit)` pairs across orbital samples (Difficulty: Medium, Effort: Medium — `src/spatial/BatchDataCollector.cpp`, `include/nosp/spatial/BatchDataCollector.hpp`) — plan: `.ignore/implementation/plan_batch_data_collector.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Automate offline dataset generation for machine learning training.
    - Stream generated samples into structured CSV and binary files with progress telemetry.
  - **Behaviors to Implement:**
    - Load target mesh (`external/3d/bunny.obj.txt`), initialize `OrbitRig` with $N$ viewpoints.
    - Execute `OptimalSliceEvaluator` across all viewpoints using multithreaded worker threads (`std::jthread` / OpenMP).
    - Export dataset with validation checksums.

- [ ] **pca-oriented-partitioner**: Implement fast non-neural oriented spatial partitioner using Principal Component Analysis on primitive covariance (Difficulty: Medium, Effort: Medium — `src/spatial/PCAOrientedIndex.cpp`, `include/nosp/spatial/PCAOrientedIndex.hpp`) — plan: `.ignore/implementation/plan_pca_oriented_partitioner.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide a strong, non-axis-aligned benchmark baseline by splitting geometry along dominant eigenvectors.
    - Validate oriented traversal cost improvements over standard axis-aligned KD-trees on non-orthogonal scenes.
  - **Behaviors to Implement:**
    - Calculate $3 \times 3$ centroid covariance matrix $\mathbf{C} = \frac{1}{N} \sum (\mathbf{p}_k - \bar{\mathbf{p}})(\mathbf{p}_k - \bar{\mathbf{p}})^T$.
    - Extract dominant eigenvector $\mathbf{v}_1$ as splitting plane normal $\mathbf{n} = \mathbf{v}_1$.
    - Project primitive centroids onto $\mathbf{n}$ and select median offset $d = \mathbf{n} \cdot \bar{\mathbf{p}}$.
    - Recursively partition primitives into front and back sub-nodes.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `covariance-eigen-solver`: Compute covariance matrix and dominant eigenvector.
    - [ ] `oriented-halfspace-split`: Classify primitives into oriented half-spaces.
    - [ ] `pca-spatial-index-adapter`: Wrap under unified `SpatialIndex` interface for benchmark comparison.

