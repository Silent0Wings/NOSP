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

- [x] **compact-bvh-compressor**: Compress FlatBVH 32-byte nodes into 16-byte quantized packed structures (QuantizedAABB16) with 4 nodes per 64-byte cache line, reducing L2 miss latency during traversal (Difficulty: Medium, Effort: Medium — `include/nosp/spatial/CompactBVHCompressor.hpp`, `src/spatial/CompactBVHCompressor.cpp`) — plan: `.ignore/implementation/plan_compact_bvh_compressor.md` (Stage 1, Item 1) **Completed 2026-10-04:** implemented in `include/nosp/spatial/CompactBVHCompressor.hpp` + `src/spatial/CompactBVHCompressor.cpp`; tests in `tests/spatial/test_compact_bvh_compressor.cpp` registered as CTest `compact_bvh_compressor`; full suite 22/22 green, new suite PASS: 158 checks (0 failures); plan marked 🟢 Completed (Stage 3 Item 9 integration test deferred as STRETCH and Stage 2 Item 6 validation utilities deferred — both annotated in the plan).
  - **Depends on:** `instrumented-traversal-kernel`
  - **Targeted Goals:**
    - Reduce BVH node memory footprint by 50% while maintaining conservative AABB containment for correct traversal.
    - Enable exactly 4 nodes per 64-byte L2 cache line for improved traversal cache efficiency.
  - **Behaviors to Implement:**
    - Per-tree quantization domain with 16-bit per-coordinate quantization (0-65535 range).
    - Conservative decode: decoded AABB fully contains original AABB (floor min, ceil max).
    - Payload bit packing: isLeaf flag, axis, leftOrFirst index (29 bits), leaf count (8 bits), firstPrim (21 bits).
    - Explicit overflow status codes (never silent truncation) when values exceed bit budgets.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `quantized-aabb-struct`: Define `QuantizedAABB16` with `alignas(16)` and static_asserts for size/alignment.
    - [x] `quantization-domain`: Compute global domain from input BVH, handle degenerate axes.
    - [x] `quantization-math`: Implement conservative encode/decode with error bound ≤ extent/65535.
    - [x] `payload-packing`: Pack/unpack node metadata into 32-bit payload with overflow checks.
    - [x] `compress-api`: Implement `CompressFlatBVH` with deterministic output and explicit status codes.
    - [x] `decode-api`: Implement `DecodeNode`/`DecodeNodes` with zero heap allocations.
    - [x] `compress-tests`: Verify size reduction, conservative containment, determinism, and overflow handling.
    - [x] `zero-alloc-decode-test`: Verify decode performs zero heap allocations using allocation counter.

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

- [ ] **view-aligned-depth-slicing**: Camera-aligned slicing plane sliding forward/backward to optimize split distance from viewpoint (Difficulty: Medium, Effort: Medium — `include/nosp/spatial/ViewAlignedSplitter.hpp`, `src/spatial/ViewAlignedSplitter.cpp`) — plan: [`.ignore/implementation/plan_view_aligned_depth_slicing.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_view_aligned_depth_slicing.md) (Stage 1, Item 1)
  - **Depends on:** `camera-orbit-generator`, `mesh-slicing-engine`, `optimal-slice-evaluator`
  - **Spec:** `.ignore/design_intent.md` §1, `.ignore/Model view/03_bunny_view_dependent_splits.md` §3 (Third split: front/back cut along camera view axis)
  - **Targeted Goals:**
    - Parameterize a view-aligned slicing plane whose normal aligns with the camera look direction ($\hat{\mathbf{v}} = (\mathbf{tgt} - \mathbf{pos})/\|\mathbf{tgt} - \mathbf{pos}\|$).
    - Slide the plane forward and backward along the view axis ($d_{\text{split}} \in [z_{\min}, z_{\max}]$) to optimize the split point distance from the camera.
    - Partition primitives into Near/Front and Far/Back sub-volumes, enabling front-to-back early-Z culling and occlusion optimization.
    - Expose camera-relative split distance $t_{\text{depth}} \in [0.05, 0.95]$ as a primary training parameter for the neural prediction network.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `view-depth-interval`: Compute $[z_{\min}, z_{\max}]$ extents of bounding volumes projected onto the camera view axis.
    - [x] `camera-relative-plane-builder`: Build oriented `SpatialSplit` with $\mathbf{n} = \hat{\mathbf{v}}$ and distance offset $D = \mathbf{p}_{\text{cam}} \cdot \hat{\mathbf{v}} + d_{\text{split}}$.
    - [x] `near-far-primitive-partition`: Two-pointer in-place partitioning into Front (near camera) and Back (far camera) subsets with zero heap allocations.
    - [x] `depth-candidate-sweeper`: Augment `OptimalSliceEvaluator` to sweep candidate distances along the view ray to score ray traversal cost curves.
    - [x] `dataset-schema-depth-head`: Extend dataset schema and training pipeline to record and predict optimal view-depth split distance.
    - [x] `gizmo-depth-visualizer`: Render sliding view-aligned plane in Raylib with real-time distance readouts and manual sliding controls.
  - **Done when:** 100% oracle parity against `BruteForceIndex`, zero allocations in traversal queries, and $\ge 15\%$ traversal reduction on views with high depth complexity.
  - **Status:** All six sub-tasks are implemented and verified — 36/36 CTest suites green (`view_aligned_depth_slicing` alone running 103032 checks) plus 121/121 Python tests passing. Two deviations from this entry's wording, both deliberate: the plane is built as `SplitPlane::Oriented` with $\mathbf{n} = -\hat{\mathbf{v}}$ (same plane, sign chosen so the NEAR side is the `h >= 0` side `MeshSplitter` already defines — no second partition implementation), and `SpatialSplit` stays axis-only since it cannot express an oriented normal. The $\ge 15\%$ criterion is the one item left open and is not currently EVALUABLE: the Stanford Bunny it names is not loadable in this repo (no `.obj` asset; every suite generates a deterministic synthetic mesh instead), and the single synthetic pose measured in-suite gives $11.6\%$. Measuring it properly is blocked on `mesh-asset-pipeline`.

- [ ] **spatial-feature-example-demos**: Standalone interactive Raylib executables for new spatial features (Difficulty: Medium, Effort: Medium — `src/spatial/*Demo.cpp`, `CMakeLists.txt`) — plan: [`.ignore/implementation/plan_feature_example_demos.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_feature_example_demos.md) (Stage 2, Item 1)
  - [ ] `nosp_neural_index_demo`: Visualizer for `NOSPNeuralIndex` demonstrating view-adaptive sub-volumes and 100% oracle parity (`src/spatial/NOSPNeuralIndexDemo.cpp` $\to$ `build/examples/nosp_neural_index_demo.exe`).
  - [ ] `nosp_tinybvh_demo`: Visualizer for `TinyBVHIndex` exploring binned-SAH hierarchy levels and culling (`src/spatial/TinyBVHDemo.cpp` $\to$ `build/examples/nosp_tinybvh_demo.exe`).
  - [ ] `nosp_headroom_evaluator_demo`: Continuous SAH vs Neural Prediction efficiency ratio ($\eta$) visualizer graphing ray cost curves (`src/spatial/HeadroomEvaluatorDemo.cpp` $\to$ `build/examples/nosp_headroom_evaluator_demo.exe`).

- [ ] **oriented-split-plane-contract**: Formalize the oriented split-plane contract — `SpatialSplit` is axis-only and cannot express an oriented normal, so view-aligned slicing builds `SplitPlane::Oriented` with $\mathbf{n} = -\hat{\mathbf{v}}$ (Difficulty: Low, Effort: Low — `include/nosp/Core.hpp`, `include/nosp/spatial/MeshSplitter.hpp`)
  - **Targeted Goals:**
    - One documented, authoritative way to express an oriented split plane, so no reader has to guess which struct to reach for.
    - State the sign convention ($h \ge 0$ is the NEAR side) in exactly one place and reference it from every consumer.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `spatial-split-oriented-capability`: Decide and document whether `SpatialSplit` gains an oriented mode or `SplitPlane` is declared the single oriented-plane type, with `SpatialSplit` restricted to axis-aligned use.
    - [ ] `sign-convention-doc`: Record the $\mathbf{n} = -\hat{\mathbf{v}}$ / $h \ge 0$ is NEAR convention in a header and cross-reference it from `include/nosp/spatial/ViewAlignedSplitter.hpp`.
    - [ ] `plan-wording-correction`: Correct the plane equation in `.ignore/implementation/plan_view_aligned_depth_slicing.md` §2.2 and in the `camera-relative-plane-builder` sub-task of `view-aligned-depth-slicing` — both currently state $\mathbf{n} = \hat{\mathbf{v}}$ and $D = \mathbf{p}_{\text{cam}} \cdot \hat{\mathbf{v}} + d_{\text{split}}$, which does not match the code.
  - **Done when:** a reader can tell from the headers alone which struct expresses an oriented plane and which side is NEAR, and no plan or backlog text states a plane formula that contradicts the implementation.

- [ ] **measure-view-depth-traversal-headroom**: Measure the $\ge 15\%$ traversal-reduction acceptance criterion for view-aligned depth splits against median world-axis splits (Difficulty: Medium, Effort: Medium — `tests/spatial/test_view_aligned_splitter.cpp`, `.ignore/benchmark_results/`)
  - **Depends on:** `mesh-asset-pipeline`
  - **Targeted Goals:**
    - A measured traversal-reduction figure on a real high-depth-complexity mesh across the full viewing sphere.
    - Replace the informational in-suite delta with a reported benchmark artefact under `.ignore/benchmark_results/`.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `real-mesh-traversal-benchmark`: Run the depth-family vs axis-family box-test comparison over an imported mesh once `mesh-asset-pipeline` lands.
    - [ ] `viewing-sphere-sweep`: Report the distribution of traversal reduction over equatorial, helical and polar trajectories rather than a single pose.
    - [ ] `acceptance-criterion-verdict`: Record pass or fail against the $15\%$ threshold as a benchmark result.
  - **Done when:** a benchmark report states the traversal-reduction percentage on a real mesh and the criterion is marked met or unmet on evidence.
  - **Blocked:** the Stanford Bunny this criterion names cannot be loaded in this repository — there is no `.obj` asset, and every suite generates a deterministic synthetic mesh instead. The single synthetic pose measurable today gives $11.6\%$.

- [ ] **shared-no-alloc-test-harness**: Extract one shared zero-allocation test harness — `NOSP_EXPECT_NO_ALLOC` is named by the view-aligned plan but does not exist anywhere in this repo (Difficulty: Low, Effort: Medium — `tests/` shared header, `tests/spatial/*.cpp`, `tests/render/*.cpp`, `tests/neural/*.cpp`)
  - **Targeted Goals:**
    - One shared allocation-counting fixture replacing the duplicated counters, so the zero-allocation invariant is declared once rather than restated per suite.
    - Consistent handling of the aligned `operator new` overloads, which matter for `alignas(32)` types such as `BvhNode`.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `no-alloc-harness-header`: Provide a shared header carrying the process-wide counters, a warm-up helper and an assertion macro.
    - [ ] `migrate-spatial-suites`: Replace the hand-rolled counters in `tests/spatial/`.
    - [ ] `migrate-render-neural-suites`: Replace them in `tests/render/` and `tests/neural/`.
    - [ ] `document-zero-alloc-invariant`: Note the harness wherever the zero-allocation invariant is documented, so future plans stop naming a non-existent macro.
  - **Done when:** no test file defines its own `operator new` counter and the zero-allocation gate is one shared facility.
  - **Note:** at least seven suites duplicate this counter today — `test_mesh_splitter`, `test_baseline_static_partitioner`, `test_compact_bvh_compressor`, `test_oriented_tree_wrapper`, `test_pca_oriented_index`, `test_dynamic_partition_controller`, `test_viewpoint_metric_profiler` and the new `test_view_aligned_splitter`.

- [ ] **oracle-parity-trajectory-families**: Complete the `plan_view_aligned_depth_slicing` plan's acceptance-criterion-4 oracle parity across the full 1,024 orbit viewpoints and the equatorial, helical and polar holdout trajectories it names — the parity sweep today covers 32 fixed-seed orbit poses times 19 depth candidates (Difficulty: Medium, Effort: Medium — `tests/spatial/test_view_aligned_splitter.cpp`)
  - **Targeted Goals:**
    - 100% visible-set parity against `BruteForceIndex` over all 1,024 orbit viewpoints named in plan stage 5 item 3.
    - Parity proven SEPARATELY on equatorial, helical and polar holdout trajectories rather than one blended sampler.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `full-orbit-parity-sweep`: Extend the conservation and oracle-parity loop from 32 poses to the 1,024 viewpoints stage 5 item 3 names.
    - [ ] `trajectory-family-fixtures`: Add equatorial, helical and polar holdout samplers alongside the existing orbit sampler.
    - [ ] `per-family-parity-report`: Report parity and leak counts per trajectory family so a failure is attributable to a family.
  - **Done when:** each of the three trajectory families and the full 1,024-viewpoint sweep reports 100% parity with `BruteForceIndex` and zero dropped or duplicated primitives.

- [ ] **depth-sweep-latency-budget**: Meet the `plan_view_aligned_depth_slicing` plan's performance goal of evaluating a full 20-position depth sweep in under 50 microseconds — today 19 candidates take roughly 0.4 to 1.0 milliseconds, about 20x over budget (Difficulty: Medium, Effort: Medium — `src/spatial/OptimalSliceEvaluator.cpp`, `tests/spatial/test_optimal_slice_evaluator.cpp`)
  - **Targeted Goals:**
    - A full depth sweep on a bunny-scale scene completes inside the 50 microsecond budget.
    - A regression gate so the budget cannot silently erode.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `sweep-cost-profile`: Profile where the 0.4 to 1.0 ms goes across the 19 candidates — the current figures are 22 to 54 microseconds PER candidate.
    - [ ] `sweep-latency-optimisation`: Cut per-candidate work, since the sweep currently rebuilds and rescans per candidate.
    - [ ] `latency-budget-gate`: Assert the budget in the evaluator suite with a bound generous enough not to be flaky, and report the measured figure.
  - **Done when:** a full depth sweep measures under 50 microseconds on a bunny-scale scene and the evaluator suite enforces it.
  - **Note:** the in-suite assertion today is deliberately loose (under 5 ms) to avoid flakiness on loaded machines, while the plan's real budget is 50 microseconds — this entry closes that gap.
