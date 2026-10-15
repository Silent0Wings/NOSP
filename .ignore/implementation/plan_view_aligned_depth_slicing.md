# Implementation Plan: View-Aligned Depth Slicing & Camera-Relative Split Distance Optimization

**Feature Name:** `view-aligned-depth-slicing`  
**Plan Status:** 🟢 Completed for stages 1–4; acceptance criterion 3 of §4 (≥15% traversal reduction on the Stanford Bunny) is **MEASURED and UNMET** (38/38 CTest suites, 121 Python tests passing). The earlier statement here — that the criterion was "not evaluable in this repository" because "the bunny mesh cannot be loaded here" — was wrong. The Stanford Bunny is at `external/3d/bunny.obj.txt` (2,503 vertices / 4,968 triangles, SHA-256 `e4bfe098950c61c4…`), eight demo executables load it, and it was present the whole time; what did not exist was a loader reachable from a *test*, because CTest runs suites from the build tree and every suite generated a synthetic stand-in instead. `mesh-asset-pipeline` supplied that loader and `tests/spatial/test_bunny_view_depth_headroom.cpp` now measures the criterion headless: **−4.13%** mean box-test reduction on the high-depth-complexity subset, i.e. the view-aligned family is slightly *worse* than the median world-axis baseline. Report: `.ignore/benchmark_results/bunny_view_depth_headroom.md`. See `view-depth-traversal-optimization` in `.ignore/todo/todo.md`.  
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
  - **Update (2026-10-06 — backlog `view-depth-mode-classification-head`, `regenerate-dataset-schema-v2`, `consolidate-loss-and-architecture-duplication`):** Stage 3 Item 1's **Head A is now a LEARNED 4-way mode head** (`mode_logits`: 0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE; target `view_depth_mode_label`) in the single canonical `Model1ResMLP`, exported as `mode_logits` beside `axis_logits`/`split_offset`/`view_depth_distance` and bound by the C++ runtime (`kModel1OutputNames[3]`, `SplitPrediction::modeClass`). Held-out evaluation on the regenerated dataset: mode accuracy 0.9180, axis-vs-view-aligned family decision 99.6%. The on-disk dataset was regenerated to schema v2 (`.ignore/benchmark_results/m1_dataset_5000.nospds`, 5,000 records, CRC 0xA184FB77 — labels reflect the current evaluator). The composite loss is consolidated in `nosp_train/losses.py::composite_model1_loss` (single definition; masked non-finite cost candidates).
- [x] **Stage 4 — Runtime Controller & 3D Interactive Visualization** (`NOSPNeuralIndex`, `PartitionGizmo`). Verified by `nosp_neural_index_tests` (near-to-far submission order plus `BruteForceIndex` visible-set parity) and `nosp_partition_gizmo_tests` (readout formatting, key routing, NaN safety).
- [x] **Stage 5 — Verification, Parity & Benchmarking** (`tests/spatial/test_view_aligned_splitter.cpp`). The zero-allocation gate uses the `NOSP_EXPECT_NO_ALLOC` macro from `tests/NoAllocTestHarness.hpp` (shared zero-allocation harness).

## 1. Problem Statement & Scope

### 1.1 Context & Author Design Intent
In classical spatial partitioning (KD-trees, BVHs), splits are strictly restricted to world-space Cartesian axes ($X, Y, Z$). While effective for static geometry, camera-driven rendering exhibits strong directional asymmetry: rays originate exclusively from the camera viewpoint and propagate forward through the scene along the viewing frustum.

The author's design intent explicitly designates a **view-aligned slicing plane that aligns with the camera view and slides forward and backward (toward and away from the camera viewpoint)**:
1. **View Orientation Alignment:** The slicing plane normal is $-\hat{\mathbf{v}}$ (where $\hat{\mathbf{v}} = \frac{\mathbf{target} - \mathbf{position}}{\|\mathbf{target} - \mathbf{position}\|}$), forming an oriented plane orthogonal to the central look ray such that the NEAR side corresponds to $h \ge 0$.
2. **Camera-Relative Split Distance Parameter:** Rather than splitting at an arbitrary world coordinate, the primary continuous parameter optimized and trained is the **split point distance $d_{\text{split}}$ from the camera view** (or normalized view-depth parameter $t_{\text{depth}} \in [0, 1]$ within the target bounding volume's depth interval $[z_{\min}, z_{\max}]$).
3. **Front-to-Back Sub-Volume Partitioning:** Geometry is partitioned into a **Near / Front sub-volume** (facing the camera) and a **Far / Back sub-volume** (occluded or further down the view cone). This maximizes early-Z occlusion, shrinks traversal ray intervals $t_{\max}$ earlier, and enables front-to-back early termination.

### 1.2 Performance Goals
- **Zero-Allocation Hot Path:** Zero dynamic heap allocations during view-aligned depth classification, bounding volume refitting, or traversal queries.
- **Offline Depth-Sweep Throughput (re-scoped 2026-10-14, `depth-sweep-latency-budget`):** the depth sweep is an offline labelling step, structurally 19 × (one binned-SAH build + one 64×64-ray trace); no runtime path sweeps. Goal: report **views per second on the real bunny at 64² rays, N ≥ 10, median + spread, no threshold**. Measured 2026-10-15 on AC power (`nosp_benchmark` `BM_DepthSweepThroughput_Bunny48`, 48 poses, 4,968 triangles, single thread): **22.9 views/s** (min 22.5, max 23.4, N = 10); per candidate build 1,732 µs (76 %), trace 500 µs (22 %), classify 47 µs (2 %). (A 2026-10-14 run on throttled battery power read 8.13 views/s; superseded.) The sub-frame runtime criterion the old sentence meant is re-homed to `runtime-latency-zero-alloc-bridge`. The in-suite 2.0 ms bound on a 64-triangle fixture is a scaling guard only.
  - *Superseded sentence, quoted:* "Evaluating 20 candidate depth positions along the view ray on the Stanford Bunny must execute in $< 50\,\mu\text{s}$."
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

The world-space oriented plane equation follows the $n \cdot x - d = 0$ form with:
- Normal: $\mathbf{n} = -\hat{\mathbf{v}}$
- Plane scalar offset: $d = -(\mathbf{p}_{\text{cam}} \cdot \hat{\mathbf{v}} + d_{\text{split}})$

The signed distance to the plane for a point $x$ is:
$$h(x) = \mathbf{n} \cdot x - d = -\hat{\mathbf{v}} \cdot x + \mathbf{p}_{\text{cam}} \cdot \hat{\mathbf{v}} + d_{\text{split}} = d_{\text{split}} - (\mathbf{x} - \mathbf{p}_{\text{cam}}) \cdot \hat{\mathbf{v}} = d_{\text{split}} - z(x)$$

- **Near Child (Front):** $h(\mathbf{c}_{\Delta}) \ge 0 \implies z(\mathbf{c}_{\Delta}) \le d_{\text{split}}$ (closer than the plane)
- **Far Child (Back):** $h(\mathbf{c}_{\Delta}) < 0 \implies z(\mathbf{c}_{\Delta}) > d_{\text{split}}$ (further than the plane)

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
  - Implement `BuildViewDepthSplit(const ViewDepthInterval& interval, float tDepth) -> SplitPlane`.
  - Maps normalized $t_{\text{depth}} \in [0.05, 0.95]$ to oriented `SplitPlane { normal = -viewForward, d = ... }`.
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
  - Test `PartitionTrianglesViewDepth` using the `NOSP_EXPECT_NO_ALLOC` macro from `tests/NoAllocTestHarness.hpp` across 1,000 continuous frames. This shared harness provides process-wide operator-new counters (including aligned overloads) and a warm-up helper.
- **Stage 5, Item 3: 100% Oracle Parity Check**
  - Verify that culling query using View-Aligned Near/Far partitioning matches `BruteForceIndex` visible instances bit-for-bit across all 1,024 test orbit viewpoints.

---

## 4. Definite Acceptance Criteria

1. **Deterministic Depth Invariant:** Every sampled camera viewpoint produces a strictly valid view-depth interval with monotonic parameterization $t \in [0.05, 0.95]$.
2. **Zero Allocation:** Zero calls to `malloc`/`new` in steady-state partition updates and frustum query loops.
3. **Traversal Efficiency:** View-aligned depth partition achieves $\ge 15\%$ fewer box traversal tests on the Stanford Bunny for views with high depth complexity.
   - **Measured: UNMET.** On the real bunny, over 48 poses across equatorial, helical and polar trajectories, restricted to the 14 poses in the top quartile of depth complexity (mean triangle intersections per ray, computed brute force before any tree exists), the view-aligned root family changes box traversal tests by **−4.13%** (median −5.83%, range [−10.76%, +13.43%]) against the median world-axis baseline — despite choosing from 19 candidates where the baseline is fixed at $t = 0.5$. Against the harder best-tuned world-axis baseline (3 axes × 19 offsets) it is −6.55%, and on the composite cost $C = C_t\,\text{boxTests} + C_i\,\text{triTests}$ it is −2.93%. Evidence: `.ignore/benchmark_results/bunny_view_depth_headroom.md` and `.csv`.
   - **A withdrawn earlier figure.** A first version of the harness reported **+23.09% MET**. That was an artifact: the depth family minimised box tests by selecting candidates whose forced root left one side empty, which makes `SplitConstrainedBuilder` fall back to a single-leaf tree — one node, hence exactly one box test per ray, the global minimum, while every ray tested all 4,968 triangles. `triTests` was unmeasured and the soundness gate accepted a one-node tree. 133 of 912 depth candidates (≈14.6%) were such fallbacks. The harness now rejects them from both families, measures `triTests` and composite cost alongside `boxTests`, checks oracle parity per ray including misses, and publishes no verdict when its soundness gate fails. See `view-depth-degenerate-split-guard` and `box-test-metric-is-gameable`.
   - **Caveat on this criterion's own wording.** It is expressed in box tests alone, which is the metric a degenerate tree minimises. Any future revision should be stated in composite cost.
   - **Retired on evidence (2026-10-06), not achieved.** The follow-up benchmark `.ignore/benchmark_results/view_depth_root_plane_report.md` (CTest `bunny_view_depth_headroom`, 137,057 checks) measured all three real meshes: no view-aligned root plane beats the best world-axis root plane on box tests anywhere (mean −5.52% bunny / −10.13% elongated beam / −7.28% stacked plates), and the lone positive cell (plates top-quartile +8.65% mean composite cost) rests on sliver planes the production 5% `ValidateSplit` guard would refuse. The diagnosis attributes the loss primarily to the view-aligned ROOT PLANE itself — on the elongated beam (built for oriented splits) the axis family matches the *unconstrained* SAH root within 0.3% while the view family trails its own minimum by 11.8% composite cost, and the deficit survives a log-spaced in-band sweep fix. `.ignore/design_intent.md` §1.3 records the retirement; panel ③'s view-dependent, non-unique-optima claim is untouched. The prerequisite entries `view-depth-degenerate-split-guard` and `box-test-metric-is-gameable` are closed with evidence (band audit 0 single-leaf on all three meshes; `AcceptanceGate` gates on composite cost with the withdrawn +23.09% exploit reproduced as a must-fail test).
4. **Oracle Parity:** 100% oracle parity against `BruteForceIndex` across equatorial, helical, and polar holdout trajectories.
5. **Clean Compilation:** Zero warnings under MSVC `/W4` and Clang `-Wall -Wextra`.
