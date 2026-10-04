# NOSP Sub-Task: Spatial Splitting & Ground Truth Slicing (`todo_spatial_splitting.md`)
> Part of [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) | Spec reference: [architectural_solution.md §3.2](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md#32-spatial-splitting-mechanics-c-mesh-slicing)

---

## Features & Task Specifications

- [x] **mesh-slicing-engine**: Partition 3D mesh geometry along axis-aligned planes into dual sub-bounding volumes (Difficulty: Hard, Effort: High — `src/spatial/MeshSplitter.cpp`, `include/nosp/spatial/MeshSplitter.hpp`) — plan: `.ignore/implementation/plan_mesh_slicing_engine.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide robust, deterministic geometric decomposition of input meshes across $X, Y, Z$ planes at continuous offsets.
    - Compute tight child Axis-Aligned Bounding Boxes (AABBs) for downstream traversal and culling testing.
  - **Behaviors Implemented:**
    - Accept a splitting plane defined by normal $\vec{n} \in \{ (1,0,0), (0,1,0), (0,0,1) \}$ and scalar offset $d \in [0, 1]$.
    - Classify mesh triangles into Sub-AABB 1 and Sub-AABB 2 based on centroid signed distance.
    - Compute tight minimum/maximum world-space bounds for child sub-partitions.

- [x] **optimal-slice-evaluator**: Evaluate candidate partition splits against viewpoint profiler metrics to determine ground truth optimal slices (Difficulty: Hard, Effort: Medium — `src/spatial/OptimalSliceEvaluator.cpp`, `include/nosp/spatial/OptimalSliceEvaluator.hpp`) — plan: `.ignore/implementation/plan_optimal_slice_evaluator.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Perform systematic parameter sweeps over candidate axes $\{X, Y, Z\}$ and offsets $t \in [0.1, 0.9]$ for each camera pose.
    - Select the split configuration that minimizes viewpoint traversal cost and overdraw.
  - **Behaviors Implemented:**
    - Discretize candidate search space (153 candidate evaluations per pose).
    - Score candidates using the compound cost objective $C(slice \mid pose)$.
    - Record winner split $slice^* = (\text{axis}^*, \text{offset}^*)$ with corresponding cost delta over unpartitioned mesh.
    - Runnable interactive visualizer `nosp_evaluator_demo.exe` verified.

- [x] **baseline-static-partitioner**: Implement standardized C++20 spatial partition adapters behind common `SpatialIndex` interface (Difficulty: Medium, Effort: Medium — `src/spatial/BruteForceIndex.cpp`, `src/spatial/UniformGridIndex.cpp`, `src/spatial/OctreeIndex.cpp`, `src/spatial/BVHIndex.cpp`, `src/spatial/IndexiconAdapters.cpp`) — plan: `.ignore/implementation/plan_baseline_static_partitioner.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide classical spatial partition backends behind the unified `SpatialIndex` interface.
    - Integrate reputable header-only C++20 libraries: `attcs/Octree` (OrthoTree), `queelius/sparse_spatial_hash`, `madmann91/bvh`, and `Indexicon` (`kdtree.hpp`, `quadtree.hpp`, `rtree_mbr.hpp`).
    - Provide `BruteForceIndex` as the correctness oracle for all query results with 100% parity assertion.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `brute-force-oracle`: Linear loop testing all bounding boxes against frustum.
    - [x] `uniform-grid-adapter`: Wrap `sparse_spatial_hash` to index candidate cells and query frustum bounds.
    - [x] `orthotree-octree-adapter`: Wrap `attcs/Octree` with bounding box storage and frustum traversal.
    - [x] `bvh-adapter`: Wrap `madmann91/bvh` SAH builder with iterative frustum-versus-node-AABB visitor.
    - [x] `indexicon-adapter`: Wrap `Indexicon` single-file templates (`KDTree`, `Quadtree`, `RTreeMBR`) with zero-allocation query buffers.

- [x] **batch-data-collector**: Automated batch pipeline collecting thousands of `(CameraPose, OptimalSplit)` pairs across orbital samples (Difficulty: Medium, Effort: Medium — `src/spatial/BatchDataCollector.cpp`, `include/nosp/spatial/BatchDataCollector.hpp`) — plan: `.ignore/implementation/plan_batch_data_collector.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Automate offline dataset generation for machine learning training.
    - Stream generated samples into structured CSV and binary files with progress telemetry.
  - **Behaviors Implemented:**
    - Load target mesh (`external/3d/bunny.obj.txt`), initialize `OrbitRig` with $N$ viewpoints.
    - Execute `OptimalSliceEvaluator` across all viewpoints with multithreaded evaluation.
    - Export dataset with validation checksums.

- [x] **pca-oriented-partitioner**: Implement fast non-neural oriented spatial partitioner using Principal Component Analysis on primitive covariance (Difficulty: Medium, Effort: Medium — `src/spatial/PCAOrientedIndex.cpp`, `include/nosp/spatial/PCAOrientedIndex.hpp`) — plan: `.ignore/implementation/plan_pca_oriented_partitioner.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide a strong, non-axis-aligned benchmark baseline by splitting geometry along dominant eigenvectors.
    - Validate oriented traversal cost improvements over standard axis-aligned KD-trees on non-orthogonal scenes.
  - **Resolved Decisions ([ambiguity_oriented_split_strategy.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_oriented_split_strategy.md)):**
    - **OBVH Mode Strictly Default:** Use primitive splitting with zero geometry duplication, avoiding BSP triangle clipping blowup (2–5×) and maintaining the zero-allocation render loop guarantee.
    - **AABB Inflation Tolerance $\le 20\%$:** Trigger PCA covariance refit when $V_{\text{inflated}} / V_{\text{tight}} > 1.20$ ($\approx 30^\circ$ orientation drift). Rebuild if orientation delta $> 15^\circ$; otherwise lazily fall back to axis-aligned BVH.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `covariance-eigen-solver`: Compute covariance matrix and dominant eigenvector.
    - [x] `oriented-halfspace-split`: Classify primitives into oriented half-spaces.
    - [x] `pca-spatial-index-adapter`: Wrap under unified `SpatialIndex` interface for benchmark comparison.

- [ ] **hierarchical-split-recursion**: Extend ground truth from a single root split to greedy top-down labels up to depth D (Difficulty: Hard, Effort: Medium — `src/spatial/HierarchicalLabeler.cpp`, `include/nosp/spatial/HierarchicalLabeler.hpp`) — plan: _pending_
  - **Targeted Goals:**
    - Build recursive view-optimal trees to support multi-level spatial partitioning.
  - **Resolved Decisions ([ambiguity_hierarchical_recursion.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_hierarchical_recursion.md)):**
    - **Clamped Dynamic Tree Depth:** Range $[D_{\min}=1, D_{\max}=3]$ conditioned on screen-space instance size (small/distant objects clamp to $D=1$; large near-camera instances expand to $D=3$).
    - **Greedy Recursive Ray Filtering:** Child node labels evaluated locally against only penetrating rays ($O(\text{rays} \times \text{candidates})$ per level) rather than intractable exponential joint optimization.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `recursive-ray-filter`: Filter frustum rays to child bounding boxes.
    - [ ] `child-slice-evaluator`: Evaluate candidate splits on filtered ray subsets.
    - [ ] `hierarchical-dataset-exporter`: Export multi-level tree ground truth records.
