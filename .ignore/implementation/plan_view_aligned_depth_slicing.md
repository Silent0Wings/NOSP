# Implementation Plan: View-Aligned Depth Slicing & Camera-Relative Split Distance Optimization

**Feature Name:** `view-aligned-depth-slicing`  
**Plan Status:** 🟢 Completed — all five stages implemented and verified (36/36 CTest suites, 121/121 Python tests). Acceptance criterion 3 of §4 (≥15% traversal reduction on the Stanford Bunny) is the one item not demonstrated and is not evaluable in this repository: the bunny mesh cannot be loaded here, so that measurement is blocked on `mesh-asset-pipeline`.  
**Target Files:**  
- `include/nosp/spatial/ViewAlignedSplitter.hpp` (New Header)  
- `src/spatial/ViewAlignedSplitter.cpp` (New Implementation)  
- `include/nosp/spatial/OptimalSliceEvaluator.hpp` & `src/spatial/OptimalSliceEvaluator.cpp` (Evaluation Extension)  
- `include/nosp/spatial/DatasetSchema.hpp` & `tools/training/nosp_schema.py` (Schema Extension)  
- `tools/training/nosp_train/model1.py` & `tools/training/train_model1.py` (Depth Head & Loss)  
- `include/nosp/render/PartitionGizmo.hpp` & `src/render/PartitionGizmo.cpp` (Depth Plane Gizmo)  
- `tests/spatial/test_view_aligned_splitter.cpp` (Unit & Parity Tests)  
**Architectural References:**  
- Master Design Intent: [`.ignore/design_intent.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/design_intent.md) §1 ("Author's intentions: one slice per viewpoint", §3 "Stanford Bunny Splits: third split along depth axis")  
- Bunny Splits Design Note: [`.ignore/Model view/03_bunny_view_dependent_splits.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/Model%20view/03_bunny_view_dependent_splits.md) §2–§3 (Third promised split: front/back cut along camera view axis)  
- Supervised Brute Force Search: [`.ignore/Spatial partitioning/supervised_brute_force_search_pipeline.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/supervised_brute_force_search_pipeline.md) §2  
- Operating Protocols: [`.agents/plan_prompt.md`](file:///c:/Users/silent/Github/NOSP-/.agents/plan_prompt.md)  

---

## Execution Status

- [x] **Stage 1 — Core View-Depth Math & Slicing** (`include/nosp/spatial/ViewAlignedSplitter.hpp`, `src/spatial/ViewAlignedSplitter.cpp`). Verified by `tests/spatial/test_view_aligned_splitter.cpp` (103032 checks): depth-interval math over 1024 orbit poses, degenerate-pose handling, conservation/containment/determinism over 608 candidate splits, and a zero-allocation gate (1000 partitions + 1000 interval/plane builds, 0 allocations).
- [x] **Stage 2 — Ground Truth Depth Sweeps & Schema** (`OptimalSliceEvaluator`, `DatasetSchema` v2, `BatchDataCollector`). Verified by `nosp_evaluator_tests`, `nosp_dataset_schema_tests`, `nosp_collector_tests`. Both candidate families are scored by one shared cost function ($C = c_t\,\text{boxTests} + c_i\,\text{triTests}$), so their costs are directly comparable.
- [x] **Stage 3 — Neural Model Training with Distance Head** (`nosp_train/model1.py`, `train_model1.py`, `nosp_schema.py`). Both architectures (`SplitResMLP` and `Model1ResMLP`) emit $t_{\text{depth}}$ squashed into $[0.05, 0.95]$, the composite loss carries a MASKED SmoothL1 depth term (unlabelled viewpoints contribute zero gradient rather than teaching a constant), and the exported graph carries `axis_logits`, `split_offset`, `view_depth_distance`. The `nosp_schema.py` mirror is cross-checked byte-exact against the C++ `DatasetRecord` (684 bytes; `viewDepthBestT`/`viewDepthBestDistance`/`viewDepthHeadroomPct` at offsets 672/676/680).
- [x] **Stage 4 — Runtime Controller & 3D Interactive Visualization** (`NOSPNeuralIndex`, `PartitionGizmo`). Verified by `nosp_neural_index_tests` (near-to-far submission order plus `BruteForceIndex` visible-set parity) and `nosp_partition_gizmo_tests` (readout formatting, key routing, NaN safety).
- [x] **Stage 5 — Verification, Parity & Benchmarking** (`tests/spatial/test_view_aligned_splitter.cpp`). Note that the `NOSP_EXPECT_NO_ALLOC` macro named in stage 5 below does not exist in this repository; the zero-allocation gate uses the repo's established process-wide `operator new` counter instead.

## 1. Problem Statement & Scope

### 1.1 Context & Author Design Intent
In classical spatial partitioning (KD-trees, BVHs), splits are strictly restricted to world-space Cartesian axes ($X, Y, Z$). While effective for static geometry, camera-driven rendering exhibits strong directional asymmetry: rays originate exclusively from the camera viewpoint and propagate forward through the scene along the viewing frustum.

The author's design intent explicitly designates a **view-aligned slicing plane that aligns with the camera view and slides forward and backward (toward and away from the camera viewpoint)**:
1. **View Orientation Alignment:** The slicing plane normal is collinear with the camera view direction ($\hat{\mathbf{v}} = \frac{\mathbf{target} - \mathbf{position}}{\|\mathbf{target} - \mathbf{position}\|}$), forming an oriented plane orthogonal to the central look ray.
2. **Camera-Relative Split Distance Parameter:** Rather than splitting at an arbitrary world coordinate, the primary continuous parameter optimized and trained is the **split point distance $d_{\text{split}}$ from the camera view** (or normalized view-depth parameter $t_{\text{depth}} \in [0, 1]$ within the target bounding volume's depth interval $[z_{\min}, z_{\max}]$).
3. **Front-to-Back Sub-Volume Partitioning:** Geometry is partitioned into a **Near / Front sub-volume** (facing the camera) and a **Far / Back sub-volume** (occluded or further down the view cone). This maximizes early-Z occlusion, shrinks traversal ray intervals $t_{\max}$ earlier, and enables front-to-back early termination.

### 1.2 Performance Goals
- **Zero-Allocation Hot Path:** Zero dynamic heap allocations during view-aligned depth classification, bounding volume refitting, or traversal queries.
- **Microsecond Depth Sweep:** Evaluating 20 candidate depth positions along the view ray on the Stanford Bunny must execute in $< 50\,\mu\text{s}$.
- **100% Oracle Parity:** Dual Near/Far sub-volumes must encompass all active primitives with zero leaks or dropped triangles.
- **Measurable Headroom Improvement:** Front-to-back view-depth partitioning must demonstrate $\ge 15\%$ traversal ray-box reduction over standard median world-axis splits on complex viewing angles.

---

## 2. Mathematical Formulation & Geometric Invariants

### 2.1 View-Depth Projection
Given camera position $\mathbf{p}_{\text{cam}} \in \mathbb{R}^3$ and target $\mathbf{p}_{\text{tgt}} \in \mathbb{R}^3$:
$$\hat{\mathbf{v}} = \frac{\mathbf{p}_{\text{tgt}} - \mathbf{p}_{\text{cam}}}{\|\mathbf{p}_{\text{tgt}} - \mathbf{p}_{\text{cam}}\|}$$

For any 3D point $\mathbf{x} \in \mathbb{R}^3$, its signed view depth from the camera along the viewing axis is:
$$z(\mathbf{x}) = (\mathbf{x} - \mathbf{p}_{\text{cam}}) \cdot \hat{\mathbf{v}}$$

For a target mesh or instance collection with world bounding box $B = [\mathbf{b}_{\min}, \mathbf{b}_{\max}]$ (or bounding sphere with center $\mathbf{c}$ and radius $R$):
$$z_{\min} = \min_{i \in \{0..7\}} [(\mathbf{corner}_i(B) - \mathbf{p}_{\text{cam}}) \cdot \hat{\mathbf{v}}]$$
$$z_{\max} = \max_{i \in \{0..7\}} [(\mathbf{corner}_i(B) - \mathbf{p}_{\text{cam}}) \cdot \hat{\mathbf{v}}]$$
$$\Delta z = z_{\max} - z_{\min}$$

### 2.2 Slicing Plane Equation & Sliding Parameter
Let $t_{\text{depth}} \in [t_{\min}, t_{\max}] \subset [0.05, 0.95]$ represent the normalized split position sliding forward and backward:
$$d_{\text{split}} = z_{\min} + t_{\text{depth}} \cdot \Delta z$$

The world-space oriented plane equation is:
$$\hat{\mathbf{v}} \cdot \mathbf{x} - D = 0, \quad \text{where } D = \mathbf{p}_{\text{cam}} \cdot \hat{\mathbf{v}} + d_{\text{split}}$$

- Normal: $\mathbf{n} = \hat{\mathbf{v}}$
- Plane scalar offset: $D \in \mathbb{R}$
- Primitive centroid signed distance:
  $$h(\mathbf{c}_{\Delta}) = \hat{\mathbf{v}} \cdot \mathbf{c}_{\Delta} - D = z(\mathbf{c}_{\Delta}) - d_{\text{split}}$$
- **Near Child (Front):** $h(\mathbf{c}_{\Delta}) \le 0 \implies z(\mathbf{c}_{\Delta}) \le d_{\text{split}}$ (closer to camera)
- **Far Child (Back):** $h(\mathbf{c}_{\Delta}) > 0 \implies z(\mathbf{c}_{\Delta}) > d_{\text{split}}$ (further from camera)

---

## 3. Staged Implementation Breakdown

### Stage 1: Core View-Aligned Depth Math & Slicing (`include/nosp/spatial/ViewAlignedSplitter.hpp`, `src/spatial/ViewAlignedSplitter.cpp`)

- **Stage 1, Item 1: `ViewDepthInterval` Struct & Range Extraction**
  ```cpp
  namespace nosp::spatial {
  struct ViewDepthInterval {
      float zNear{0.0f};      // Minimum depth along view forward vector
      float zFar{0.0f};       // Maximum depth along view forward vector
      float depthExtent{0.0f};// zFar - zNear
      Vector3 viewForward{0.0f, 0.0f, -1.0f}; // Normalized camera forward vector
      Vector3 cameraPos{0.0f, 0.0f, 0.0f};
  };

  ViewDepthInterval ComputeViewDepthInterval(const Camera3D& camera, const BoundingBox& bounds) noexcept;
  }
  ```
- **Stage 1, Item 2: Plane Construction & Parameter Mapping**
  - Implement `BuildViewDepthSplit(const ViewDepthInterval& interval, float tDepth) -> SpatialSplit`.
  - Maps normalized $t_{\text{depth}} \in [0.05, 0.95]$ to oriented `SpatialSplit { axis = AXIS_ORIENTED, normal = viewForward, offset = D }`.
- **Stage 1, Item 3: Zero-Allocation Triangle & Instance Partitioning**
  - Implement `PartitionTrianglesViewDepth(std::span<const Triangle> tris, std::span<uint32_t> indices, const ViewDepthInterval& interval, float tDepth, SubAABBResult& outResult)`.
  - Reorders indices in-place using two-pointer partitioning with zero heap allocations.
  - Computes tight sub-bounding boxes for both Near and Far sets.

### Stage 2: Ground Truth Dataset Evaluation & Distance Sweeps (`include/nosp/spatial/OptimalSliceEvaluator.hpp`, `src/spatial/OptimalSliceEvaluator.cpp`)

- **Stage 2, Item 1: View-Depth Sweep Candidate Generator**
  - Add `SweepViewDepthCandidates(const Camera3D& camera, const BoundingBox& bounds, int numSteps = 19)`:
    - Generates $t_{\text{depth}} \in [0.05, 0.95]$ with step $0.05$.
- **Stage 2, Item 2: Front-to-Back Traversal Metric Profiling**
  - Evaluate `TraceRaySet` on `SplitConstrainedBuilder::BuildWithSplit` using the view-aligned split at each depth.
  - Measure front-to-back early termination advantages (near child traversed before far child).
  - Record the optimal depth parameter $t_{\text{depth, opt}}$ and absolute distance from camera $d_{\text{opt}} = z_{\min} + t_{\text{depth, opt}} \Delta z$.
- **Stage 2, Item 3: Schema Contract Extension**
  - Extend `DatasetRecord` in `include/nosp/spatial/DatasetSchema.hpp` and `tools/training/nosp_schema.py` to record:
    - `view_depth_best_t`: Float32 optimal normalized depth split point.
    - `view_depth_best_distance`: Float32 absolute distance from camera position.
    - `view_depth_headroom_pct`: Traversal cost improvement vs static SAH.

### Stage 3: Neural Model Training with Camera-Relative Distance Head (`tools/training/nosp_train/model1.py`, `tools/training/train_model1.py`)

- **Stage 3, Item 1: Multi-Head Architecture Expansion**
  - Add `depth_offset_head` to `Model1` neural network:
    - Input: Camera pose tensor $[\mathbf{p}, \mathbf{q}, \text{fov}]$ with Fourier positional encoding.
    - Backbone: 3-layer MLP with LayerNorm and SiLU activations.
    - Head A: Split mode classification (Axis-aligned $X, Y, Z$ vs. View-Aligned Depth Split).
    - Head B: Axis-aligned offset $t_{\text{axis}} \in [0, 1]$.
    - Head C: View-aligned split distance $t_{\text{depth}} \in [0, 1]$ (sliding toward/away from camera).
- **Stage 3, Item 2: Hybrid View-Depth Loss Formulation**
  $$\mathcal{L} = \mathcal{L}_{\text{mode}} + \lambda_{\text{axis}} \mathcal{L}_{\text{axis\_offset}} + \lambda_{\text{depth}} \text{SmoothL1}(t_{\text{depth\_pred}}, t_{\text{depth\_gt}}) + \mathcal{L}_{\text{cost}}$$
- **Stage 3, Item 3: ONNX Runtime Export & Bridge Binding**
  - Export ONNX computational graph with output tensor `view_depth_distance` alongside `axis_logits` and `split_offset`.

### Stage 4: Runtime Controller & 3D Interactive Visualization (`src/spatial/NOSPNeuralIndex.cpp`, `src/render/PartitionGizmo.cpp`)

- **Stage 4, Item 1: View-Conditioned Front/Back Instance Culling in `NOSPNeuralIndex`**
  - When view-aligned depth partitioning is active, test Near sub-volume and Far sub-volume against camera frustum.
  - Enforce near-to-far query submission ordering for hardware Early-Z efficiency.
- **Stage 4, Item 2: 3D Gizmo Sliding Plane Visualizer**
  - Update `PartitionGizmo` with dedicated visualizer mode:
    - Renders the view-aligned translucent plane perpendicular to camera look vector.
    - Draws distance scale vector from camera position to split plane with real-time numeric readout: `Split Distance: d = X.XX m (t = Y.YY)`.
    - Interactive keys: `[` / `]` to manually slide the split forward and backward; `SPACE` to snap to neural predicted optimal distance.

### Stage 5: Verification, Parity & Benchmarking (`tests/spatial/test_view_aligned_splitter.cpp`)

- **Stage 5, Item 1: Math & Invariant Unit Tests**
  - Verify that for any camera pose on the bounding sphere, $z_{\min} < z_{\max}$, and $d_{\text{split}}$ lies strictly within $[z_{\min}, z_{\max}]$.
  - Verify degenerate camera checks (camera inside bounding box, camera at target).
- **Stage 5, Item 2: Zero-Allocation Verification**
  - Test `PartitionTrianglesViewDepth` inside `NOSP_EXPECT_NO_ALLOC` harness across 1,000 continuous frames.
- **Stage 5, Item 3: 100% Oracle Parity Check**
  - Verify that culling query using View-Aligned Near/Far partitioning matches `BruteForceIndex` visible instances bit-for-bit across all 1,024 test orbit viewpoints.

---

## 4. Definite Acceptance Criteria

1. **Deterministic Depth Invariant:** Every sampled camera viewpoint produces a strictly valid view-depth interval with monotonic parameterization $t \in [0.05, 0.95]$.
2. **Zero Allocation:** Zero calls to `malloc`/`new` in steady-state partition updates and frustum query loops.
3. **Traversal Efficiency:** View-aligned depth partition achieves $\ge 15\%$ fewer box traversal tests on the Stanford Bunny for views with high depth complexity.
4. **Oracle Parity:** 100% oracle parity against `BruteForceIndex` across equatorial, helical, and polar holdout trajectories.
5. **Clean Compilation:** Zero warnings under MSVC `/W4` and Clang `-Wall -Wextra`.
