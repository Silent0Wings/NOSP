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

- [x] **hierarchical-split-recursion**: Extend ground truth from a single root split to greedy top-down labels up to depth D (Difficulty: Hard, Effort: Medium — `src/spatial/HierarchicalLabeler.cpp`, `include/nosp/spatial/HierarchicalLabeler.hpp`) — plan: `.ignore/implementation/plan_hierarchical_split_recursion.md` **Completed 2026-10-06:** implemented in `include/nosp/spatial/HierarchicalLabeler.hpp` + `src/spatial/HierarchicalLabeler.cpp` (sub-tasks `recursive-ray-filter`, `child-slice-evaluator`, greedy recursion + screen-space depth clamp) and `include/nosp/spatial/HierarchicalDatasetExporter.hpp` + `src/spatial/HierarchicalDatasetExporter.cpp` (`hierarchical-dataset-exporter`); tests in `tests/spatial/test_hierarchical_labeler.cpp` registered as CTest `hierarchical_labeler` (4305 checks, 0 failures) and `tests/spatial/test_hierarchical_dataset_exporter.cpp` as CTest `hierarchical_dataset_exporter` (665 checks, 0 failures), both green alongside the `optimal_slice_evaluator` neighbor.
  - **Targeted Goals:**
    - Build recursive view-optimal trees to support multi-level spatial partitioning.
  - **Resolved Decisions ([ambiguity_hierarchical_recursion.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_hierarchical_recursion.md)):**
    - **Clamped Dynamic Tree Depth:** Range $[D_{\min}=1, D_{\max}=3]$ conditioned on screen-space instance size (small/distant objects clamp to $D=1$; large near-camera instances expand to $D=3$).
    - **Greedy Recursive Ray Filtering:** Child node labels evaluated locally against only penetrating rays ($O(\text{rays} \times \text{candidates})$ per level) rather than intractable exponential joint optimization.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `recursive-ray-filter`: Filter frustum rays to child bounding boxes.
    - [x] `child-slice-evaluator`: Evaluate candidate splits on filtered ray subsets.
    - [x] `hierarchical-dataset-exporter`: Export multi-level tree ground truth records.
  - **Status:** All three sub-tasks implemented and verified (CTest `hierarchical_labeler` 4305 checks + `hierarchical_dataset_exporter` 665 checks, both green; a full-suite run passed 55/56 — the one failure, `bunny_view_depth_headroom`'s `bandGuardRejects`, belongs to concurrently in-flight band-guard work whose test and `ViewAlignedSplitter`/`SplitConstrainedBuilder` are uncommitted-modified in the working tree and untouched by this entry). Deliberate decisions: per-node labels are the AXIS family only (`viewDepthSteps` forced to 0 — the flat v2 record owns the root depth label and no per-node depth consumer exists yet); termination follows the RESOLVED ambiguity spec (`N_Δ ≤ 64`, clamped depth, zero-rays/no-valid-split leaves), superseding the stale "leaf primitives < 8" wording in todo.md; the exporter is an INDEPENDENTLY versioned format (`kHierDatasetVersion = 1`, magic `NOSPHIE`) rather than a bump of the frozen `kDatasetSchemaVersion`, so the v2 record and its Python reader stay undisturbed; `OptimalSliceEvaluator`'s concurrent camera-parameter refactor was absorbed by threading the real camera through every entry point instead of relying on grid-shape pose recovery.

- [ ] **hierarchical-collector-integration**: Wire `HierarchicalLabeler` into the `nosp_datagen` batch pipeline so a full-orbit run emits `NOSPHIE` hierarchical records alongside the flat v2 dataset (Difficulty: Medium, Effort: Medium — `src/spatial/BatchDataCollector.cpp`, `src/spatial/DatagenMain.cpp`, `src/spatial/HierarchicalLabeler.cpp`)
  - **Why:** the completed `hierarchical-split-recursion` entry only exposes `LabelViewpoint`/`LabelViewpointWithCachedRays`; nothing in the collector emits multi-level records yet, so a whole orbit's worth of trees can only be obtained by hand-driving the API. This is also the concrete meaning of that entry's "depth-2 labels exist for full orbit" Done-when, which its Status note defers here.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `per-view-hier-export`: each collector worker labels its pose from its cached ray grid and writes `PATH.hier` next to `PATH.nospds`.
    - [ ] `resume-checkpoint-parity`: the hierarchical sidecar honours `--resume`/checkpoint semantics the same way the flat file does.
    - [ ] `determinism-contract`: same seed/config produces byte-identical `.hier` output regardless of thread count, mirroring the flat collector's contract.

- [ ] **hierarchical-dataset-python-reader**: Python/numpy mirror of the `NOSPHIE` v1 hierarchical format so the training pipeline can consume multi-level records (Difficulty: Low, Effort: Low — `tools/training/`) — plan: .ignore/implementation/plan_hierarchical_dataset_python_reader.md (Stage 1, Item 1)
  - **Why:** `HierarchicalDatasetFile` is C++-only today; the flat format has a numpy structured dtype with an `itemsize` assert (`dataset-schema-contract`), and `recursive-node-wise-predictor` cannot train until the hierarchical records are readable from Python.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `numpy-dtype-mirror`: structured dtypes for the 64-byte header, 52-byte view and 684-byte node records with an `itemsize` assert, generated from the same field list.
    - [ ] `crc-and-structure-validation`: reader rejects bit-flips, wrong version/recordSize/candidateCount and malformed parent links with actionable messages, in the C++ reader's validation order.
    - [ ] `cross-language-round-trip`: pytest reads a fixture written by `HierarchicalDatasetFile::Write` field-exact (incl. +inf leaf costs).

- [x] 🆕 **recursive-node-wise-predictor**: Version 2 shared node model applied recursively down the hierarchy (Difficulty: Hard, Effort: High — `tools/training/nosp_train/models_recursive.py`, `src/neural/RecursivePredictor.cpp`) — plan: `.ignore/implementation/plan_recursive_node_wise_predictor.md` (Stage 1, Item 1)
  - **Playground:** `c:\Users\silent\Github\NOSP-\playground\09_recursive_node_wise_predictor\` (Governed by [`playground/PLAYGROUND_RULES.md`](file:///c:/Users/silent/Github/NOSP-/playground/PLAYGROUND_RULES.md))
  - **Interface contract:** `playground/09_recursive_node_wise_predictor/CONTRACT.md` (frozen node-feature order, ONNX step-graph, CLI flags, gate metric)
  - **Depends on:** `hierarchical-split-recursion`, `view-conditioned-parameter-predictor`, `hierarchical-dataset-python-reader`
  - **Spec:** `.ignore/Spatial partitioning/view_conditioned_parameter_predictor.md` §4.2
  - **Gate (fixed before results):** depth-2 recursive cost < single-split root model cost on held-out views (mean ratio < 1.0)
  - **Status (2026-10-09, full re-run after audit fixes): PASS — mean ratio 0.6138, 12/12 held-out views** (model / heuristic d2 reference 0.9717; the earlier 0.6462 is superseded). Artifacts, the pinned cost-accounting rule and the `depth-latency-budget` negative result are recorded on the primary entry in `todo.md`.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `node-feature-schema`: Local AABB, primitive count, centroid, covariance, PCA axis, and projected screen size.
    - [x] `recurrent-hidden-state`: `h_child = f(h_parent, g_local, v_cam)`, with a fixed max depth for ONNX export (unrolled).
    - [x] `batched-node-inference`: Evaluate one batched ORT call per tree level rather than one per node.
    - [ ] `depth-latency-budget`: Total inference for D = 4 is < 0.2 ms on CPU. — **NOT MET, measured**: four autoregressive Runs, mean 616.7 µs / p99 988.9 µs (full run `LATENCY_JSON`) against the 200 µs budget.
  - **Done when:** the depth-2 cost is lower than the single-split model on held-out views. — **MET**: ratio 0.6138 on 12/12.

- [x] **hierarchical-footprint-threshold-tuning**: The depth-clamp bands `footprintSmallMax = 0.06` / `footprintMediumMax = 0.30` are unvalidated defaults (Difficulty: Low, Effort: Low — `include/nosp/spatial/HierarchicalLabeler.hpp`, `tests/spatial/test_hierarchical_labeler.cpp`) — plan: .ignore/implementation/plan_hierarchical_footprint_threshold_tuning.md (Stage 1, Item 1)
  - **Why:** the suite forces each band synthetically instead of exercising the defaults, and the only real number ever measured was one synthetic scene at footprint 0.1641 (band D=2). Whether real bunny-orbit poses ever land in the D=1 or D=3 bands under these defaults is unknown — yet the resolved spec requires small/distant -> D=1 and large/near -> D=3, so the defaults are load-bearing for the spec's qualitative behavior.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `measure-orbit-footprints`: record the footprint distribution across the real bunny orbit (48 poses, `rayGrid = 64`).
    - [x] `band-calibration`: re-tune the two thresholds so near/far poses land in the intended D bands, or document the measured distribution as the justification for keeping them.

- [ ] **hierarchical-export-write-diagnostics**: `HierarchicalDatasetFile::Write` returns a bare `bool`, so a refused write is indistinguishable from an I/O failure (Difficulty: Low, Effort: Low — `include/nosp/spatial/HierarchicalDatasetExporter.hpp`, `src/spatial/HierarchicalDatasetExporter.cpp`) — plan: .ignore/implementation/plan_hierarchical_export_write_diagnostics.md (Stage 1, Item 1)
  - **Why:** `Read` has a full actionable-`outError` contract while `Write` silently refuses (wrong cost-vector size, unopenable path) — a caller cannot tell "your data is malformed" from "the disk is full".
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `out-error-channel`: give `Write` the same `std::string* outError` contract as `Read`, one actionable sentence per refusal path.
    - [ ] `refusal-path-tests`: extend `test_hierarchical_dataset_exporter` to assert the error text for each refusal, not just the `false`.

- [x] **stale-depth-clamping-wording**: `todo.md`'s checked `dynamic-depth-clamping` box updated to match RESOLVED spec ($N_\Delta \le 64$ + footprint clamp, no cost-reduction clause) (Difficulty: Low, Effort: Low — `.ignore/todo/todo.md`) — plan: .ignore/implementation/plan_stale_depth_clamping_wording.md (Stage 1, Item 1)
  - **Why:** the Status note documents the divergence, but the literal criterion text misleads a future reader into implementing rules the shipped labeler does not have; the box is `[x]` while its words were never literally satisfied.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `reword-or-defer`: align the criterion text with `ambiguity_hierarchical_recursion.md`, or split the "< 5% cost reduction" clause into its own genuinely-open entry.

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
    - [x] `camera-relative-plane-builder`: Build an oriented `SplitPlane` with $\mathbf{n} = -\hat{\mathbf{v}}$ (so $h \ge 0$ is the NEAR side, matching `MeshSplitter`) and offset $d = -(\mathbf{p}_{\text{cam}} \cdot \hat{\mathbf{v}} + d_{\text{split}})$. `SpatialSplit` cannot express an oriented normal, so it was left axis-only rather than given an oriented mode.
    - [x] `near-far-primitive-partition`: Two-pointer in-place partitioning into Front (near camera) and Back (far camera) subsets with zero heap allocations.
    - [x] `depth-candidate-sweeper`: Augment `OptimalSliceEvaluator` to sweep candidate distances along the view ray to score ray traversal cost curves.
    - [x] `dataset-schema-depth-head`: Extend dataset schema and training pipeline to record and predict optimal view-depth split distance.
    - [x] `gizmo-depth-visualizer`: Render sliding view-aligned plane in Raylib with real-time distance readouts and manual sliding controls.
  - **Done when:** 100% oracle parity against `BruteForceIndex`, zero allocations in traversal queries, and $\ge 15\%$ traversal reduction on views with high depth complexity.
  - **Status:** All six sub-tasks are implemented and verified — 38/38 CTest suites green (`view_aligned_depth_slicing` alone running 103032 checks) plus 121 Python tests passing (3 skipped). Three deviations from this entry's wording, all deliberate: the plane is built as `SplitPlane::Oriented` with $\mathbf{n} = -\hat{\mathbf{v}}$ (same plane, sign chosen so the NEAR side is the `h >= 0` side `MeshSplitter` already defines — no second partition implementation); `SpatialSplit` stays axis-only since it cannot express an oriented normal; and acceptance criterion 3 was finally measured against the **real** bunny rather than the synthetic stand-in.
  - **Criterion 3 is UNMET.** The earlier claim that the Stanford Bunny "is not loadable in this repo (no `.obj` asset)" was **false**: the asset has always been present at `external/3d/bunny.obj.txt` (2,503 vertices / 4,968 triangles, SHA-256 `e4bfe098950c61c4…`), and eight demo executables load it. What was missing was a loader reachable from a *test*; `mesh-asset-pipeline` now provides one. On views with high depth complexity (14 of 48 poses, top quartile by brute-force mean triangle intersections per ray) the view-aligned family changes box traversal tests by **−4.13%** (median −5.83%) against the median world-axis baseline, −6.55% against the best-tuned world-axis baseline, and −2.93% on composite cost — slightly **worse**, despite having 19 candidates to the baseline's 3. Report: `.ignore/benchmark_results/bunny_view_depth_headroom.md`.
  - **Withdrawn result.** A first version of this benchmark reported **+23.09% and a MET verdict**; that figure was an artifact and is withdrawn. The depth family was minimising box tests by choosing candidates whose forced root left one side empty, which makes `SplitConstrainedBuilder` fall back to a single-leaf tree — exactly one box test per ray, the global minimum, while testing all 4,968 triangles per ray. `triTests` was not measured and the soundness gate accepted a one-node tree. 133 of 912 depth candidates (≈14.6%) were such fallbacks. See the open entries `view-depth-degenerate-split-guard` and `box-test-metric-is-gameable` in `todo.md`.

- [x] **spatial-feature-example-demos**: Standalone interactive Raylib executables for new spatial features (Difficulty: Medium, Effort: Medium — `src/spatial/*Demo.cpp`, `CMakeLists.txt`) — plan: [`.ignore/implementation/plan_feature_example_demos.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_feature_example_demos.md) (Stage 2, Item 1)
  - [x] `nosp_neural_index_demo`: Visualizer for `NOSPNeuralIndex` demonstrating view-adaptive sub-volumes and 100% oracle parity (`src/spatial/NOSPNeuralIndexDemo.cpp` $\to$ `build/examples/nosp_neural_index_demo.exe`; 2,050,880 bytes).
  - [x] `nosp_tinybvh_demo`: Visualizer for `TinyBVHIndex` exploring binned-SAH hierarchy levels and culling (`src/spatial/TinyBVHDemo.cpp` $\to$ `build/examples/nosp_tinybvh_demo.exe`; 2,027,909 bytes).
  - [x] `nosp_headroom_evaluator_demo`: Continuous SAH vs Neural Prediction efficiency ratio ($\eta$) visualizer graphing ray cost curves (`src/spatial/HeadroomEvaluatorDemo.cpp` $\to$ `build/examples/nosp_headroom_evaluator_demo.exe`; 1,655,002 bytes).
  - **Status:** All three targets build and are CMake-integrated (Stage 3 Item 3.1, `CMakeLists.txt`).
  - **Verified:** each runs `--smoke 30` to `SMOKE OK` with **exit code 0** and a clean teardown (textures and shaders unloaded, "Window closed successfully"). The TinyBVH demo additionally prints `depth levels=10, last query parity=OK`.
  - **Defects fixed on the way in (all four were real, not cosmetic):** (1) `CYAN` is not defined by this raylib version — only `MAGENTA`, `SKYBLUE`, etc. — so the NEAR sub-volume colour was pinned to an explicit `Color{0,255,255,255}` constant; (2) two `DrawLine(x1,y1,x2,color)` calls in the headroom demo were missing the second x coordinate that raylib's 5-argument signature requires; (3) `DrawCircleGradient` was called with four scalars instead of `(Vector2 center, float radius, Color, Color)`; (4) **the TinyBVH demo's `--smoke` path never terminated** — its loop condition was `while (smokeMode || !WindowShouldClose())`, an infinite loop under `--smoke`, and it ignored a frame count. It now follows the repo convention `--smoke <frames>` (as in `src/render/ViewpointRadarDemo.cpp`), runs exactly N frames, and prints `SMOKE OK`.
  - **Note:** the other demos in the repo (e.g. `src/spatial/MeshSplitterDemo.cpp`, `OrientedSplitDemo.cpp`, `OptimalSliceEvaluatorDemo.cpp`) still have NO `--smoke` path at all and will open a real window and block forever if invoked headlessly. See the open entry `smoke-flag-coverage-across-demos`.

- [x] **oriented-split-plane-contract**: Formalize the oriented split-plane contract — `SpatialSplit` is axis-only and cannot express an oriented normal, so view-aligned slicing builds `SplitPlane::Oriented` with $\mathbf{n} = -\hat{\mathbf{v}}$ (Difficulty: Low, Effort: Low — `include/nosp/Core.hpp`, `include/nosp/spatial/MeshSplitter.hpp`)
  - **Targeted Goals:**
    - One documented, authoritative way to express an oriented split plane, so no reader has to guess which struct to reach for.
    - State the sign convention ($h \ge 0$ is the NEAR side) in exactly one place and reference it from every consumer.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `spatial-split-oriented-capability`: `SpatialSplit` stays AXIS-ONLY (axis 0/1/2 + normalized offset in parent bounds); `SplitPlane` is declared the single oriented-plane type. `Core.hpp` carries the decision on the struct itself, including a cross-reference to `SplitPlane::Oriented(n, d)`.
    - [x] `sign-convention-doc`: The convention is stated **once**, as the `AUTHORITATIVE SIGN CONVENTION` block on `SplitPlane::Oriented` in `include/nosp/spatial/MeshSplitter.hpp` (lines 34-38): $\mathbf{n} = -\hat{\mathbf{v}}$, $h(x) = \mathbf{n}\cdot x - d = d_{\text{split}} - z(x)$, $h \ge 0$ is NEAR. Every other site cross-references it.
    - [x] `plan-wording-correction`: Correct the plane equation in `.ignore/implementation/plan_view_aligned_depth_slicing.md` §2.2 and in the `camera-relative-plane-builder` sub-task of `view-aligned-depth-slicing`. Both now state $\mathbf{n} = -\hat{\mathbf{v}}$ and $d = -(\mathbf{p}_{\text{cam}} \cdot \hat{\mathbf{v}} + d_{\text{split}})$, matching the code. Stage 1 Item 2 also corrected to show `BuildViewDepthSplit` returning `SplitPlane`, not `SpatialSplit`.
  - **Done when:** a reader can tell from the headers alone which struct expresses an oriented plane and which side is NEAR, and no plan or backlog text states a plane formula that contradicts the implementation. **Both satisfied.**
  - **Verified:** a grep for the sign formula (`n = -viewForward`, `d_split - z(x)`, `h(x) = n`) across `Core.hpp`, `ViewAlignedSplitter.hpp` and `NOSPNeuralIndex.hpp` returns **no matches** — the formula exists only in `MeshSplitter.hpp`. `ViewAlignedSplitter.hpp` has four pure cross-references (lines 12, 108, 137, 152) and no restatement. The residual duplicate — a one-line restatement of the formula in the header's top comment block — was found and removed during this pass. Compilation and all 38 suites unaffected (comment-only).

- [x] **measure-view-depth-traversal-headroom**: Measure the $\ge 15\%$ traversal-reduction acceptance criterion for view-aligned depth splits against median world-axis splits (Difficulty: Medium, Effort: Medium — `tests/spatial/test_view_aligned_splitter.cpp`, `.ignore/benchmark_results/`)
  - **Depends on:** `mesh-asset-pipeline`
  - **Targeted Goals:**
    - A measured traversal-reduction figure on a real high-depth-complexity mesh across the full viewing sphere.
    - Replace the informational in-suite delta with a reported benchmark artefact under `.ignore/benchmark_results/`.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `real-mesh-traversal-benchmark`: Depth-family vs axis-family box-test comparison over the real imported Stanford Bunny, using the production builder (`SplitConstrainedBuilder::BuildWithSplit`) and the production traversal kernel (`TraceRaySet`) for every family so only the root plane varies.
    - [x] `viewing-sphere-sweep`: Distribution reported over equatorial, helical and polar trajectories (16 poses each) rather than a single pose, with mean/median/min/max and a per-family breakdown.
    - [x] `acceptance-criterion-verdict`: Recorded **UNMET** against the $15\%$ threshold, on evidence, in `.ignore/benchmark_results/bunny_view_depth_headroom.md` and `.csv`.
  - **Done when:** a benchmark report states the traversal-reduction percentage on a real mesh and the criterion is marked met or unmet on evidence.
  - **Result: UNMET.** −4.13% mean box-test reduction on the high-depth-complexity subset (median −5.83%), −6.55% against the best-tuned world-axis baseline, and −2.93% on composite cost. The entry's goal — a measured figure and an evidence-backed verdict — is achieved; the criterion it was measured against is not met.
  - **Correction:** the previous "**Blocked:** … there is no `.obj` asset" note was factually wrong and has been removed. The bunny was present the whole time; no test could reach it because CTest runs suites from the build tree and every suite generated a synthetic stand-in instead. `mesh-asset-pipeline` fixed that, not the asset.

- [x] **shared-no-alloc-test-harness**: Extract one shared zero-allocation test harness — `NOSP_EXPECT_NO_ALLOC` is named by the view-aligned plan but does not exist anywhere in this repo (Difficulty: Low, Effort: Medium — `tests/` shared header, `tests/spatial/*.cpp`, `tests/render/*.cpp`, `tests/neural/*.cpp`)
  - **Targeted Goals:**
    - One shared allocation-counting fixture replacing the duplicated counters, so the zero-allocation invariant is declared once rather than restated per suite.
    - Consistent handling of the aligned `operator new` overloads, which matter for `alignas(32)` types such as `BvhNode`.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `no-alloc-harness-header`: `tests/NoAllocTestHarness.hpp` provides the process-wide counters (`nosp::test::g_allocCount`, `g_failureCount`), `ResetAllocCounters()`, `CaptureAllocSnapshot()`, `GetFailureCount()`, `WarmUpAllocator()`, and the `NOSP_EXPECT_NO_ALLOC(statement)` macro. It replaces plain, array, aligned (`std::align_val_t`, both `new` and `new[]`) and nothrow operator new, plus every matching delete form — including the sized-and-aligned deletes that `alignas(32)` types such as `BvhNode` actually use.
    - [x] `migrate-spatial-suites`: `test_baseline_static_partitioner`, `test_compact_bvh_compressor`, `test_nosp_neural_index`, `test_oriented_tree_wrapper`, `test_pca_oriented_index` and `test_view_aligned_splitter` all now source the shared counter.
    - [x] `migrate-render-neural-suites`: `tests/neural/test_dynamic_partition_controller.cpp` and `tests/camera/test_viewpoint_metric_profiler.cpp` migrated (the profiler suite lives under `tests/camera/`, not `tests/render/`).
    - [x] `document-zero-alloc-invariant`: `plan_view_aligned_depth_slicing.md` Stage 5 Item 2 and the Execution Status now name `tests/NoAllocTestHarness.hpp` rather than the previously non-existent macro.
  - **Done when:** no test file defines its own `operator new` counter and the zero-allocation gate is one shared facility. **Satisfied and verified.**
  - **Verified:** a grep for `void* operator new` / `void operator delete` definitions across the whole `tests/` tree returns exactly **one** file — `tests/NoAllocTestHarness.hpp` (12 definitions). Eight suites reference the harness, and each was checked to genuinely *use* it (`include=2 use>=1`), not merely to have had its counter deleted: a suite with its counter removed but the harness never wired in would silently lose its gate entirely. `test_view_aligned_splitter` additionally switches its two loops from manual `before`/`after` counter diffing to `NOSP_EXPECT_NO_ALLOC`, and the suite still reports `zero-allocation: 1000 partitions + 1000 interval/plane builds, 0 allocations`.
  - **Note:** `test_mesh_splitter` was named in this entry as duplicating the counter but in fact never defined one; there was nothing to migrate there. `test_nosp_neural_index` was not named but did duplicate it.
  - **Note:** `operator new`/`delete` replacement works here because every test is a single-TU executable with its own `main()`. Any future suite that links the harness into a multi-TU binary must ensure only one TU sees the definitions, or the compiler will emit duplicate-symbol errors.
  - **Note (ODR risk):** because these are *global replacement* operators with external linkage defined in a header, including the header in more than one translation unit of the same executable is an ODR violation waiting to happen. It is safe today for the single-TU reason above, but it is a sharp edge — see the open entry `no-alloc-harness-odr-guard`.

- [x] **oracle-parity-trajectory-families**: Complete the `plan_view_aligned_depth_slicing` plan's acceptance-criterion-4 oracle parity across the full 1,024 orbit viewpoints and the equatorial, helical and polar holdout trajectories it names — the parity sweep today covers 32 fixed-seed orbit poses times 19 depth candidates (Difficulty: Medium, Effort: Medium — `tests/spatial/test_view_aligned_splitter.cpp`)
  - **Targeted Goals:**
    - 100% visible-set parity against `BruteForceIndex` over all 1,024 orbit viewpoints named in plan stage 5 item 3.
    - Parity proven SEPARATELY on equatorial, helical and polar holdout trajectories rather than one blended sampler.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `full-orbit-parity-sweep`: The conservation/containment/determinism loop now runs at `kFullOrbitPoseCount = 1024` rather than 32. The RNG is still seeded from `kPartPoseSeed`, so the historical first 32 poses are byte-identical and the change is purely additive coverage. Result: **19,456 candidates over 1,024 poses** (19,259 of which cut strictly through the centroid range), oracle parity holds.
    - [x] `trajectory-family-fixtures`: `TrajectoryFamily{Equatorial, Helical, Polar}` with a deterministic `MakeTrajectoryCamera(family, index, count)` sampler — no RNG, so any failure is reproducible from family name and index alone. Equatorial is a constant-elevation great circle; helical ramps elevation monotonically over four turns; polar sweeps pole to pole at near-fixed azimuth, which is the one family where the depth ordering of the mesh genuinely inverts.
    - [x] `per-family-parity-report`: `TestTrajectoryFamilyParity()` runs each family independently at 1,024 poses x 19 candidates and counts parity failures, leaks and duplicates separately.
  - **Done when:** each of the three trajectory families and the full 1,024-viewpoint sweep reports 100% parity with `BruteForceIndex` and zero dropped or duplicated primitives. **Satisfied.**
  - **Verified output** (`build/tests/nosp_view_depth_tests.exe`, exit 0, **524,843 checks**):
    - `trajectory[equatorial]: 1024 poses x 19 candidates, parity 100% (leaks=0 duplicates=0, 19456/19456 candidates matched)`
    - `trajectory[helical   ]: 1024 poses x 19 candidates, parity 100% (leaks=0 duplicates=0, 19456/19456 candidates matched)`
    - `trajectory[polar     ]: 1024 poses x 19 candidates, parity 100% (leaks=0 duplicates=0, 19456/19456 candidates matched)`
  - **Note:** check count rose from 103,032 to 524,843, a ~5.1x increase in assertion coverage. Suite runtime is correspondingly longer.
  - **Note:** the unreachable-state guard matters here — each family asserts `!iv.degenerate` per pose, because a degenerate interval routes every primitive to NEAR and would make the parity claim vacuously true.
  - **Note:** group 5 in the same file still measures depth-vs-axis through a **test-local** BVH and reports ~11.6%, which is unrelated to this parity work but is the figure the 15% criterion was historically quoted against. It is tracked separately as `test-local-bvh-in-view-depth-suite`.

- [ ] **depth-sweep-latency-budget**: Meet the `plan_view_aligned_depth_slicing` plan's performance goal of evaluating a full 20-position depth sweep in under 50 microseconds — today 19 candidates take roughly 0.4 to 1.0 milliseconds, about 20x over budget (Difficulty: Medium, Effort: Medium — `src/spatial/OptimalSliceEvaluator.cpp`, `tests/spatial/test_optimal_slice_evaluator.cpp`)
  - **Targeted Goals:**
    - A full depth sweep on a bunny-scale scene completes inside the 50 microsecond budget.
    - A regression gate so the budget cannot silently erode.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `sweep-cost-profile`: Profiled. The per-candidate cost is **not** spread evenly and is **not** dominated by the classifier: on a 1,500-triangle mesh at the default 64x64 ray grid, per candidate it is ~16.5 us classification (1%), ~718 us binned-SAH BVH rebuild (52%), ~655 us 4096-ray trace (47%) — ~1,390 us total, i.e. ~26.4 ms for 19 candidates. The entry's "22 to 54 microseconds PER candidate" figure was measured at a much smaller ray grid and understated the real cost by roughly 25-60x.
    - [x] `sweep-latency-optimisation`: Landed one real, correctness-preserving win. `SplitConstrainedBuilder::PrepareArena` recomputed its per-primitive record (a 3-way double centroid division plus a 9-`isfinite` vertex fold per primitive) on **every** candidate, although that derivation is a pure function of the triangle span and not of the candidate plane. It is now cached, keyed on data pointer, count and a strided content fingerprint that still detects in-place mutation. Measured **-24.0%** per candidate (1,830.7 us -> 1,390.3 us) and -24.1% per sweep (34,783 us -> 26,416 us). All 38 suites stayed green, including the oracle-parity, conservation and determinism invariants that would expose a stale cache hit.
    - [x] `latency-budget-gate`: The evaluator suite's tightness was raised from 5.0 ms to **2.0 ms** on its 64-triangle fixture, and the measured figure is reported in the test output. Verified non-flaky across 8 consecutive runs (0.373-0.479 ms, i.e. 4-5x headroom). Deliberately NOT set to 50 us — see the verdict below.
  - **Done when:** a full depth sweep measures under 50 microseconds on a bunny-scale scene and the evaluator suite enforces it. **NOT SATISFIED.**
  - **Result: UNMET — 15.8 ms warm, 317x over the 50 us budget.** Evidence: `.ignore/benchmark_results/depth_sweep_latency.md`.
  - **Why micro-optimisation cannot close it.** The sweep is *defined* as scoring each candidate by building the tree that candidate forces and tracing the ray set against it, so its cost is structurally 19 x (one BVH build + one full ray trace). Neither term can be shared across candidates: the candidate plane is forced at the root, which changes the root partition and therefore every descendant's primitive range, so the 19 trees are genuinely different trees, and the ray trace is the quantity being measured. At 4096 rays the floor is ~26 ms of real work — reaching 50 us would require all 19 candidates to cost less than a *single* candidate's build costs today, a factor of ~500. Only a redesign that scores candidates **without constructing a tree** (e.g. estimating traversal cost analytically from partition statistics) could approach the budget, and that would invalidate the existing ground-truth labels. The entry should therefore be re-scoped or the plan's §1.2 goal revised; leaving it open as written is not actionable.
  - **Note:** the in-suite assertion today is deliberately loose (under 5 ms) to avoid flakiness on loaded machines, while the plan's real budget is 50 microseconds — this entry closes that gap. It now asserts 2.0 ms and reports the figure; the 50 us plan goal is recorded as unmet in the artefact rather than asserted falsely in the suite, since a permanently-failing gate protects nothing.

- [x] **smoke-flag-coverage-across-demos**: Only four of the repo's demo executables implement a `--smoke` headless path, so the plan's "verify non-crashing initialization and clean RAII shutdown across all targets" step cannot actually be run against the rest (Difficulty: Low, Effort: Low — `src/camera/*Demo.cpp`, `src/spatial/*Demo.cpp`, `src/render/*Demo.cpp`)
  - **Targeted Goals:**
    - Every demo target can be exercised headlessly in CI, so a demo that hangs or crashes on startup is caught by a test rather than by a human noticing.
    - One convention, not several: `--smoke <frames>` printing `SMOKE OK`, as `src/render/ViewpointRadarDemo.cpp` defines it.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `audit-demo-smoke-coverage`: Walk every `*Demo.cpp` under `src/` and record which implement `--smoke`, which implement it with a DIFFERENT argument shape, and which have none at all.
    - [x] `add-missing-smoke-paths`: Add the convention to `MeshSplitterDemo.cpp`, `OptimalSliceEvaluatorDemo.cpp`, `OrientedSplitDemo.cpp`, `PartitionGizmoDemo.cpp`, `TelemetryHudDemo.cpp`, `OrbitRigDemo.cpp`, `TrajectorySmootherDemo.cpp` and `ViewpointProfilerDemo.cpp`.
    - [x] `ctest-smoke-tests`: Register one CTest entry per demo target that runs the smoke path with a frame count and a timeout, so a regression that makes a demo loop forever fails the suite instead of wedging CI.
  - **Done when:** every demo executable has a `--smoke <frames>` path and a CTest entry that runs it under a timeout.
  - **Note:** this was found by accident. `src/spatial/TinyBVHDemo.cpp` had a `--smoke` flag whose loop condition was `while (smokeMode || !WindowShouldClose())` — an unconditional infinite loop under smoke mode that also ignored any frame count. It hung until killed. Any hand-rolled smoke flag is a candidate for the same defect, which is exactly why the convention should be one shared shape and every target should be covered by a timeout-bounded test.

- [ ] **smoke-flag-coverage-plan-wording**: The `plan_feature_example_demos.md` stage-3 verification step claims visual and headless verification of "all 6 targets" but never specifies the invocation, and the demos disagree about the flag (Difficulty: Low, Effort: Low — `.ignore/implementation/plan_feature_example_demos.md`) — plan: .ignore/implementation/plan_smoke_flag_coverage_plan_wording.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - The plan states the exact command that constitutes headless verification, so "verified" means one reproducible thing.
    - Stage 3's completion claim is checkable rather than asserted.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `document-smoke-invocation`: Add the literal command (`<target> --smoke 30` -> exit 0 and `SMOKE OK`) to stage 3 item 3.2.
    - [ ] `record-per-target-evidence`: Record, per target, the observed exit code and output line, so the stage-1 "verified" annotation is backed by evidence like the stage-2 work now is.
  - **Done when:** stage 3 names the command and every target's verification result is recorded against it.
  - **Note:** stage 1 is annotated "✅ Completed (verified 2026-10-05: all three targets build to `build/examples/`, zero warnings, `--smoke` clean-shutdown pass)". The stage-1 trio does implement `--smoke`, but the note does not record the command, and one of the stage-2 demos did not terminate under it — so the same claim was true for stage 1 by luck of implementation rather than by a check anyone could re-run.

- [x] **no-alloc-harness-odr-guard**: `tests/NoAllocTestHarness.hpp` defines global replacement `operator new`/`delete` with external linkage in a header, which is an ODR violation the moment two translation units of one executable include it (Difficulty: Low, Effort: Low — `tests/NoAllocTestHarness.hpp`)
  - **Targeted Goals:**
    - The harness cannot be misused into a duplicate-symbol build failure or, worse, a silently non-counting one.
    - The single-TU precondition is enforced by the build rather than by convention.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `split-declaration-from-definition`: Move the operator definitions into a single `.cpp` (or mark them `inline`) so the header carries only declarations and the counters.
    - [x] `guard-the-invariant`: Add a compile-time or link-time guard, or at minimum a prominent comment plus a note in the CMake test-target block, stating that each test executable owns exactly one `main()` and one inclusion of this header.
    - [x] `verify-against-a-multi-tu-suite`: Prove the guard works by attempting to add the harness to a two-TU test target and confirming it fails loudly rather than silently.
  - **Done when:** including the harness from two TUs in one binary either works correctly or fails at build time with a clear message.
  - **Note:** safe today because every suite is a single-TU executable with its own `main()`. This is a latent trap, not an active bug — but the harness is now the single definition point for allocation counting across eight suites, so the blast radius of getting it wrong later is the whole zero-allocation gate silently reporting zero.
  - **Verified (2026-10-06):** closed via the *works correctly* branch of **Done when**, with both failure modes reproduced first. `tests/NoAllocTestHarness.hpp` is now declarations-only (extern counters, four helper declarations, `NOSP_EXPECT_NO_ALLOC`, ownership-contract comment); the counters, helpers and all twelve replacement `operator new`/`delete` overloads live in exactly one place — `tests/NoAllocTestHarness.cpp` — which `CMakeLists.txt` compiles into the eight harness consumers plus a new two-TU regression target `nosp_noalloc_harness_tests` (ctest `noalloc_harness_multi_tu`, 3/3 checks: cross-TU counter sharing, positive gate, cross-TU detection). Baseline proof (`build/odr_guard_check/baseline/`, `build/odr_guard_check/silent/`): the old header fails to link from two TUs (12× `multiple definition`), and the naive per-TU `static` counter fix links cleanly but reports `0` for a real allocation. Post-fix misuse proof (`build/odr_guard_check/misuse_check/`): omitting the harness `.cpp` fails at link with `undefined reference to 'nosp::test::...'`, and with it two-TU inclusion counts one shared counter correctly. ctest 10/10 for the harness-related suites (all eight zero-allocation gates green); zero warnings under `-Wall -Wextra -Wpedantic`. Plan: `.ignore/implementation/plan_no_alloc_harness_odr_guard.md`.

- [ ] **noalloc-harness-missing-sized-aligned-delete**: `tests/NoAllocTestHarness.cpp` replaces twelve allocation/deallocation forms but NOT the sized-aligned deletes `operator delete(void*, std::size_t, std::align_val_t)` / `operator delete[](void*, std::size_t, std::align_val_t)`, even though the closed `no-alloc-harness-header` entry claims "every matching delete form — including the sized-and-aligned deletes" (Difficulty: Low, Effort: Low — `tests/NoAllocTestHarness.cpp`) — plan: .ignore/implementation/plan_noalloc_harness_missing_sized_aligned_delete.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - Deallocation of over-aligned types (`alignas(32)` types such as `BvhNode`) always reaches the harness's `_aligned_free`/`free` path, regardless of which `operator delete` form the compiler emits.
    - No closed entry claims coverage the code does not have.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `probe-emitted-deallocation-forms`: Compile a TU that `new`/`delete` and `new[]`/`delete[]` an `alignas(32)` type, and record which `operator delete` overload each toolchain actually emits (MinGW g++ 16.1.0 with/without `-fsized-deallocation`; MSVC `/W4` if it becomes available).
    - [ ] `add-sized-aligned-delete-overloads`: Define `(void*, std::size_t, std::align_val_t)` and `(void[], std::size_t, std::align_val_t)` in `tests/NoAllocTestHarness.cpp`, forwarding to the same `_aligned_free`/`free` logic as the existing aligned deletes; explicitly decide whether the nothrow-aligned `new` overloads need replacement or their default forwarding into the counted aligned `new` is acceptable.
    - [ ] `fix-the-stale-claim`: Correct the "every matching delete form — including the sized-and-aligned deletes" wording in the closed `no-alloc-harness-header` entries (this file and `.ignore/todo/todo.md`) to describe the forms actually replaced.
  - **Done when:** every deallocation form a compiler can emit for over-aligned `new`/`new[]` allocations resolves to a harness replacement, and no closed entry overstates the replaced set.
  - **Note:** no active failure observed — all suites pass on MinGW g++ 16.1.0 — so this is latent and toolchain-dependent: if an emitted sized-aligned delete resolves to a runtime default that frees with plain `free()`, memory from the harness's `_aligned_malloc`-backed aligned `new` goes through the wrong deallocation API on Windows (heap corruption/leak) instead of the harness's `_aligned_free`. Found while auditing the twelve moved definitions during `no-alloc-harness-odr-guard`.

- [ ] **noalloc-guard-comment-names-wrong-symbol**: the ownership-contract comment (`tests/NoAllocTestHarness.hpp`) and the CMake wiring banner promise that forgetting `tests/NoAllocTestHarness.cpp` fails with "unresolved external naming `nosp::test::g_allocCount`", but the reproduced failure names `nosp::test::ResetAllocCounters()`, `nosp::test::CaptureAllocSnapshot()` and `nosp::test::g_failureCount` — `g_allocCount` itself is only touched through the helpers (Difficulty: Low, Effort: Low — `tests/NoAllocTestHarness.hpp`, `CMakeLists.txt`) — plan: .ignore/implementation/plan_noalloc_guard_comment_names_wrong_symbol.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - The documented misuse diagnostic is exactly what a mis-wired target actually produces.
    - The guard's promise stays true as the macro evolves.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `choose-the-fix`: either reword both comment blocks to name the symbols the linker actually prints (reference transcript: `build/odr_guard_check/misuse_check/link_error_clean.txt`) or make `NOSP_EXPECT_NO_ALLOC` reference `g_allocCount` directly (not only via `CaptureAllocSnapshot()`) so the promised symbol is literally the one named.
    - [ ] `re-run-the-misuse-check`: rebuild the two-TU-without-harness-.cpp link and diff its verbatim diagnostic against the comment's wording.
  - **Done when:** the diagnostic described in the comments and an actually reproduced link failure agree verbatim on the named symbols.
  - **Note:** loudness is unaffected — any unresolved `nosp::test::` symbol is unmissable — but this guard's entire product is its failure message, and a comment naming a symbol the linker never prints is the kind of detail that later erodes trust in the contract. Recorded from the `no-alloc-harness-odr-guard` verification pass (the fixer chose to document `g_allocCount` while ld prints the helpers).

- [ ] **expected-violation-pollutes-gate-signature**: `nosp_noalloc_harness_tests` prints `ALLOCATION VIOLATION at ...` on every GREEN run (check (c) deliberately trips `NOSP_EXPECT_NO_ALLOC`), so the one string that must mean "the zero-allocation gate tripped" now also appears in healthy output (Difficulty: Low, Effort: Low — `tests/test_noalloc_harness_multitu.cpp`) — plan: .ignore/implementation/plan_expected_violation_pollutes_gate_signature.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - A human scanning `ctest -V` output, or any log/CI grep for `ALLOCATION VIOLATION`, cannot mistake this test's expected line for a real gate trip.
    - The gate's failure signature stays unambiguous across the suite.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `disambiguate-the-expected-line`: print an unmistakable banner around check (c) (e.g. `EXPECTED ALLOCATION VIOLATION follows (check c of noalloc_harness_multi_tu) ... END EXPECTED`) or capture/suppress the macro's stderr for that single invocation — without changing the macro's wording for real violations.
    - [ ] `define-the-real-failure-signature`: if any tooling greps for the string, document what a genuine failure looks like (a non-expecting suite name plus its `file:line`) so the expectation can never be scraped as success or failure by accident.
  - **Done when:** the expected diagnostic is visually and mechanically distinguishable from a real violation, and no green run prints a bare `ALLOCATION VIOLATION at` line without meaning it.
  - **Note:** found during `no-alloc-harness-odr-guard`: the line is documented in the source and the plan, but documentation does not protect a log-scraping gate or a tired reviewer — the string itself is the interface.

- [ ] **warning-levels-unenforced-and-msvc-unverified**: `execute_prompt.md` demands "zero warnings under MSVC `/W4` and Clang/GCC `-Wall -Wextra`", but `CMakeLists.txt` sets no warning flags at all and this machine only has MinGW g++ — the requirement is convention-only and no build here has ever exercised MSVC (Difficulty: Medium, Effort: Medium — `CMakeLists.txt`)
  - **Targeted Goals:**
    - A default build compiles at the warning level the repo promises, so new warnings are caught by the build rather than by reviewer vigilance.
    - The MSVC `/W4` half of the promise is either verified or explicitly scoped out of the supported toolchains.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `add-warning-flags`: wire `-Wall -Wextra` (GCC/Clang) and `/W4` (MSVC) into the CMake build for `src/`, `include/`, and `tests/` — plausibly behind an option first (e.g. `NOSP_ENABLE_PROMISED_WARNINGS`) so existing warning debt becomes visible without blocking builds; keep `external/` excluded via `SYSTEM`/`-isystem`.
    - [ ] `pay-down-or-baseline-the-debt`: fix or explicitly baseline whatever the newly visible warnings flag.
    - [ ] `msvc-toolchain-pass`: build at least the test targets once under MSVC `/W4` (the sized-delete and `_aligned_malloc` paths in `tests/NoAllocTestHarness.cpp` are the MSVC-sensitive spots) and record the result.
  - **Done when:** the promised warning level is enforced by the build with zero warnings, and the MSVC claim is backed by a recorded build or removed from the standing instructions.
  - **Note:** surfaced by the `no-alloc-harness-odr-guard` verification: the new harness TU and two-TU test were proven clean only under g++ `-Wall -Wextra -Wpedantic` (stricter than the repo even asks), and that audit had to be run by hand precisely because the build enforces no warning level itself.

- [x] **prim-rec-cache-fingerprint-robustness**: The `SplitConstrainedBuilder` per-primitive record cache is keyed on a strided probe of the triangle span, so a mutation that leaves every probed triangle identical would return a stale hit (Difficulty: Low, Effort: Low — `src/spatial/SplitConstrainedBuilder.cpp`)
  - **Targeted Goals:**
    - The cache can only be hit when the records are provably still valid for the current data.
    - No silent wrong-tree path exists for any caller that mutates triangles in place between builds.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `probe-vs-exhaustive-tradeoff`: Decide between an exhaustive `memcmp`-style comparison of the span (correct, O(N)) and the current strided fingerprint (cheap, heuristic), given the derivation it guards is itself O(N).
    - [x] `adversarial-mutation-test`: Add a suite case that mutates triangles WITHOUT changing the data pointer or size, rebuilds, and asserts the tree differs appropriately from the pre-mutation tree.
    - [x] `document-the-contract`: State on the cache whether callers may mutate in place at all, or must rebuild through a fresh span.
  - **Done when:** a test proves the cache invalidates on in-place mutation, or the fingerprint is replaced by an exact comparison.
  - **Note:** this cache was introduced in this pass and delivered a measured -24% on the depth sweep. The hit requires the data pointer, the count, the endpoints, three interior samples and a 64-sample stride sum to ALL collide while the mesh has actually changed — vanishingly unlikely in practice and the oracle-parity/conservation/determinism invariants in `test_view_aligned_splitter` would fail loudly if it ever did — but "vanishingly unlikely" is not "impossible", and the upside of the alternative is only that a correctness argument becomes trivial. **Correction (prim-rec red-proof session):** the stale-hit risk was larger than this note states — a controlled run of the OLD cache against the new adversarial test showed the oracle-parity / conservation / determinism invariants pass UNCHANGED on a stale-geometry tree (only explicit geometry pins caught it); see `geometry-pins-for-staleness-blind-spot`.

- [ ] **budget-gate-wallclock-flakiness**: `TestBudget`'s depth-sweep budget gate (`ms < kBudgetMs`, 350 ms) is a single-shot wall-clock measurement — the same binary measured 211–234 ms idle but 432 ms under load and tripped the gate (Difficulty: Low, Effort: Low — `tests/spatial/test_split_constrained_builder.cpp`) — plan: .ignore/implementation/plan_budget_gate_wallclock_flakiness.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - The budget gate fails only on real regressions, never on machine load.
    - Keep the 153-build sweep measurable in CI without flaky reds.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `median-of-n-budget-sample`: time N >= 3 runs inside TestBudget and gate on the median (or min), not one sample.
    - [ ] `gate-vs-informational-split`: keep the 350 ms cap as a coarse sanity bound and report fine deltas informationally (same pattern as `depth-vs-axis [informational]` in test_view_aligned_splitter).
  - **Done when:** repeated runs under artificial load cannot flip the gate; a real 2x regression still can.
  - **Note:** observed during `prim-rec-cache-fingerprint-robustness`: run 1 of a red-proof matrix failed `ms < kBudgetMs` at 432.49 ms while runs 2–3 of the SAME binary measured 269.84/251.63 ms. Related Windows hazard: relinking a test exe while a previous run's process is still exiting fails with `Permission denied` and self-heals on retry — driver scripts should retry once.

- [ ] **depth-sweep-cache-perf-recheck**: the "-24% on the depth sweep" figure credited to the per-primitive record cache — and the "exact compare is unmeasurable" conclusion that justified replacing the fingerprint — rest on single-run samples with ~2x observed run-to-run spread (Difficulty: Low, Effort: Low — `tests/spatial/test_bunny_view_depth_headroom.cpp`, `tests/spatial/test_view_aligned_splitter.cpp`, `.ignore/benchmark_results/`) — plan: .ignore/implementation/plan_depth_sweep_cache_perf_recheck.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - Performance figures cited in tracker notes carry a sample count and a spread, not a single number.
    - Confirm or restate the record cache's depth-sweep win with statistically sound sampling (feeds the open `depth-sweep-latency-budget` goal).
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `repeat-and-report-median`: run the sweep timing >= 10x per variant and report median + spread (cache off vs fingerprint vs exact compare, or at least before/after).
    - [ ] `measure-memcmp-at-bunny-scale`: quantify the exact-compare overhead on ~70k-triangle spans; the 600-triangle budget mesh makes it invisible and cannot support a "free" claim.
  - **Done when:** every perf number in todo notes/reports states N and median/spread, and the -24% claim is confirmed or corrected.
  - **Note:** the prim-rec session's own samples — old cache 221.9/231.5/227.2 ms vs exact compare 213.4/216.5/234.0/222.9 ms — overlap too much to rank the two schemes.

- [ ] **heuristic-cache-validity-audit**: `prim-rec-cache-fingerprint-robustness` removed one heuristic cache key (strided probe with a vanishingly-likely collision story); other caches may still gate validity on probabilistic fingerprints and silently serve stale state (Difficulty: Medium, Effort: Medium — `src/neural/`, `src/spatial/`)
  - **Targeted Goals:**
    - Every cache either validates exactly (byte compare, caller-owned version) or documents why a stale hit is impossible or benign.
    - No silent wrong-state path is reachable through any public API.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `inventory-caches`: list every cache (PredictionCache, split stabilizer state, model hot-reload snapshots, neural-index depth permutation, view-depth interval caches, …) with the key that gates its validity.
    - [ ] `classify-and-fix`: per cache, prove hit validity or replace the heuristic key with an exact one.
    - [ ] `stale-hit-tests`: one adversarial invalidation test per cache, in the style of TestAdversarialMutation.
  - **Done when:** each cache carries either a written exactness argument or a passing adversarial invalidation test.

- [ ] **geometry-pins-for-staleness-blind-spot**: structural invariants (reachability, permutation, conservation) pass on a tree built from STALE geometry — the stale-probe cache produced zero structural failures and was exposed only by explicit geometry pins (Difficulty: Low, Effort: Medium — `tests/spatial/`) — plan: .ignore/implementation/plan_geometry_pins_for_staleness_blind_spot.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - Suites that rebuild over mutated input assert on geometry that depends on the mutation, not only on structure.
    - Latent cache/derivation staleness becomes visible to existing invariant suites.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `audit-rebuild-tests`: find suites that mutate inputs and rebuild (test_view_aligned_splitter parity groups, test_mesh_splitter, test_optimal_slice_evaluator, …) and check whether any geometry fact is pinned.
    - [ ] `add-geometry-pins`: add targeted pins (known vertex positions vs root/leaf box extents) wherever the rebuild-after-mutation pattern lacks one.
  - **Done when:** every rebuild-after-mutation test asserts at least one geometry value derived from the mutated data.
  - **Note:** demonstrated in the prim-rec red-proof run (old cache, new test): `FAILED: 7 of 463 checks` — all 7 in the new group's identity/geometry pins; VerifyReachability and the permutation checks stayed green on the stale tree.

- [ ] **nested-build-threadlocal-precondition**: `BuildCtx::recs` aliases `gPrimRecs.data()` while `PrepareArena` can `resize()` that thread_local buffer — a nested `Build*` call on the SAME thread (unreachable today: the build path has no callbacks) would dangle the alias and corrupt silently (Difficulty: Low, Effort: Low — `src/spatial/SplitConstrainedBuilder.cpp`) — plan: .ignore/implementation/plan_nested_build_threadlocal_precondition.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - The re-entrancy claim is precise: per-thread buffers make builds safe ACROSS threads, not re-entrant on one thread.
    - A future refactor that introduces same-thread nesting trips a loud assert instead of silent UB.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `document-no-nesting`: state the no-same-thread-nesting precondition on both Build* entry points and the prim-record cache.
    - [ ] `debug-nesting-guard`: a debug-only build-depth counter around PrepareArena/Build* that asserts on nested entry.
  - **Done when:** the precondition is documented and asserted in debug builds.

- [x] **test-local-bvh-in-view-depth-suite**: Investigate why the view-depth suite's traversal-cost comparison is scored against a TEST-LOCAL BVH instead of the repo's own `SplitConstrainedBuilder` and `TraceRaySet` (Difficulty: Low, Effort: Medium — `tests/spatial/test_view_aligned_splitter.cpp`)
  - **Targeted Goals:**
    - [x] The depth-family-versus-axis-family comparison is measured with the same instrumented traversal the rest of the repo uses, so its numbers are comparable to every other benchmark.
    - [x] No second BVH implementation sits in a test where it can silently disagree with production.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `explain-repo-builder-flag`: Document why `NOSP_VIEW_DEPTH_WITH_REPO_BUILDER` is not the default and what blocked using `SplitConstrainedBuilder::BuildWithSplit` directly.
    - [x] `switch-comparison-to-repo-builder`: Re-run the comparison through `SplitConstrainedBuilder` and `TraceRaySet`, and replace the private `local_bvh` helpers (`SlabHit`, `CountBoxTests`, `Node`) with the shared kernel.
    - [x] `reconcile-numbers`: Report the delta between the test-local measurement and the shared-kernel measurement.
  - **Done when:** the comparison runs on the shared traversal kernel and the test file contains no private BVH or traversal reimplementation. — **Done:** `local_bvh` (Node/BuildForcedRoot/SlabHit/CountBoxTests) and the `NOSP_VIEW_DEPTH_WITH_REPO_BUILDER` conditional are deleted; `nosp_view_depth_tests` links `SplitConstrainedBuilder.cpp` + `TraversalKernel.cpp` (the only two TUs the link closure needed — `Core.hpp` is header-only) and Group 5 runs `BuildWithSplit` + `TraceRaySet` unconditionally. **Number reconciliation (same pose, same 256-ray set):** the old test-local instrument reported `+11.6%` (900 vs 1018 box tests); the shared kernel reports **`-0.5%`** (19142 vs 19050 box tests; triTests 5016 vs 4839) after degenerate single-leaf roots are rejected (view=1, axis=0). The old 11.6% was not simply the same trees measured with a different ruler: the test-local traversal mis-indexed each node's right child (`leftOrFirst + 1` instead of `leftOrFirst + subtreeSize(left)`), silently skipping whole subtrees and undercounting ~20x (900 vs 19142) — which also flipped the sign of the comparison. Tree shape differed second-order too (test-local centroid-median splits, leaf 8 vs production binned SAH, leaf 4), but the mis-indexing dominates. The shared-kernel figure now agrees in sign and magnitude with the real-bunny benchmark (`-4.13%`).
  - **Why the flag existed (now documented in the test's GROUP 5 HISTORY note):** `NOSP_VIEW_DEPTH_WITH_REPO_BUILDER` was not the default because `nosp_view_depth_tests` linked only ViewAlignedSplitter/MeshSplitter/BruteForceIndex and the suite operated under a self-imposed "must not edit CMakeLists.txt" constraint (which `.agents/AGENTS.md` never imposed). Nothing technical blocked `BuildWithSplit` — `MeshSplitter::ClassifyTriangles` was already linked and `Core.hpp` is header-only — the flag was purely a build-graph workaround, introduced with the file (`1b84de9`) and never defined by any build.
  - **Safety:** the shared harness already overrides the aligned/sized delete forms `alignas(32) BvhNode` needs, and Group 4's zero-allocation gate is delta-based, so the inherently allocating Group 5 sweep is unaffected (524843 checks still pass, 0 allocations).
  - **Note:** the suite printed its figures under the label "test-local forced root", so the ~11.6% delta quoted against the plan's 15% target came from an instrument nothing else in the repo shares.

- [x] **view-depth-pose-recovery-heuristic**: Replace camera-pose recovery from a cached ray grid in `EvaluateViewpointWithCachedRays` with an explicit camera argument (Difficulty: Medium, Effort: Medium — `src/spatial/OptimalSliceEvaluator.cpp`, `include/nosp/spatial/OptimalSliceEvaluator.hpp`)
  - **Targeted Goals:**
    - The view-depth interval is computed from the camera that actually framed the viewpoint, not inferred from the rays it produced.
    - Exact under jittered ray grids as well as unjittered ones.
  - **Sub-Tasks & Implementation Steps:**
    - [x] `camera-argument-contract`: Add the camera pose to the cached-ray overload (or a parallel entry point) so the depth family never has to infer it.
    - [x] `jitter-correctness`: Verify the interval is exact at a nonzero `jitterSeed`, where the current recovery is off by up to a sub-pixel fraction.
    - [x] `remove-ray-grid-inference`: Delete the corner-ray-intersection and central-pixel-sum recovery once nothing depends on it.
  - **Done when:** the view-depth family derives `zNear` and `zFar` from a passed camera pose and is exact for every jitter seed.
  - **Note:** the recovery reconstructs the camera as the intersection of two opposite corner rays and the view axis as the sum of the two point-symmetric central pixels. That is exact only for `jitterSeed == 0`; anything else silently shifts the axis, which shifts the whole depth interval rather than failing loudly.
  - **Status:** All three sub-tasks implemented and verified — 55/55 CTest suites green (plan: `.ignore/implementation/plan_view_depth_pose_recovery_heuristic.md`). The cached-ray overload now takes `const Camera3D& camera` as its second parameter, the depth family computes `ComputeViewDepthInterval(camera, sceneBounds)`, and `RecoverViewPose` plus its `Dot3` helper are deleted. Exactness is asserted BIT-EXACT — `viewDepthBestDistance == interval.DepthAt(viewDepthBestT)`, suite-reported delta `0.00e+00` — in `TestViewDepthSweepCoverage` and in the new `TestViewDepthJitteredGridExactness` at jitter seeds 0, 1, and 0xC0FFEE. Deliberate behavior change: the ray span's shape no longer gates the depth label (the old "non-square span => no depth label" rule existed only because pose recovery needed central pixels); `TestViewDepthUnusableRayGridFallsBack` was replaced by `TestViewDepthFallbackContract`, where the remaining no-label fallback is a degenerate camera-derived interval. Two follow-ups this work surfaced are tracked below: `camera-ray-grid-coherence-guard` and `jitter-label-stability`.

- [ ] **camera-ray-grid-coherence-guard**: Tripwire for the new caller precondition that `EvaluateViewpointWithCachedRays`'s `camera` must be the pose that framed its `cachedRays` (Difficulty: Low, Effort: Low — `src/spatial/OptimalSliceEvaluator.cpp`, `tests/spatial/test_optimal_slice_evaluator.cpp`) — plan: .ignore/implementation/plan_camera_ray_grid_coherence_guard.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - A stale camera paired with a reused ray buffer is caught loudly in developer builds instead of silently producing a wrong depth label.
    - The precondition is enforced or tripped, not only documented on the overload.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `coherence-fingerprint`: A cheap fixed probe of the cached grid (a few ray origins/directions) that `GenerateRayGrid(camera, ...)` reproduces within epsilon.
    - [ ] `debug-only-guard`: Assert the fingerprint match behind a debug macro; decide and document the release-build policy (no-op, assert, or degrade to "no depth label").
    - [ ] `stale-camera-test`: Pair camera A's rays with camera B and prove the guard fires.
  - **Done when:** a mismatched (camera, rays) pair is caught in at least debug builds, with a test demonstrating it.
  - **Note:** the pre-change design recovered the pose FROM the rays precisely so the two could never disagree (its code comment called a stale-camera label "silently wrong geometry -- worse than no label at all"). `view-depth-pose-recovery-heuristic` moved that responsibility to the caller because the recovery was jitter-incorrect. Every current call site passes the framing camera today, but `BatchDataCollector` reuses ONE ray buffer across poses, so the stale-camera path is a plausible future mistake with no tripwire.

- [ ] **jitter-label-stability**: Measure how much the winning split label itself moves under sub-pixel ray-grid jitter now that the depth interval is exact for every seed (Difficulty: Low, Effort: Medium — `tests/spatial/test_optimal_slice_evaluator.cpp`, `.ignore/benchmark_results/`) — plan: .ignore/implementation/plan_jitter_label_stability.md (Stage 1, Item 1)
  - **Targeted Goals:**
    - The argmin label (`viewDepthBestT`, `bestAxis`) is either proven stable across jitter seeds or explicitly documented as sampling-noise-sensitive.
    - The dataset-generation policy (single unjittered grid, `jitterSeed = 0`) is a recorded decision rather than an accident.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `argmin-flip-rate`: Over N poses x K jitter seeds, record how often `viewDepthBestT` / `bestAxis` flips and the cost regret of the seed-0 label against the per-seed optimum.
    - [ ] `label-noise-note`: Document the implication for training labels and for the ">= 85% headroom recovery" goal.
    - [ ] `mitigation-evaluation`: If flips are frequent, evaluate a fixed multi-jitter average or stratified sampling per pose against label variance.
  - **Done when:** a measured flip-rate figure exists (bunny dataset poses) and the label policy is a recorded decision.
  - **Note:** `view-depth-pose-recovery-heuristic` made the depth INTERVAL exact for every jitter seed, but candidate COSTS are still measured over the sampled rays, so the argmin can still move between seeds. This is the label-side residual of the same jitter sensitivity and is distinct from `ray-grid-sensitivity` (which varies grid resolution M, not sub-pixel jitter).

- [ ] **neural-index-center-proxy-classification**: Investigate `NOSPNeuralIndex` classifying instances through degenerate-triangle box-CENTER proxies rather than their true extents (Difficulty: Medium, Effort: Medium — `src/spatial/NOSPNeuralIndex.cpp`, `include/nosp/spatial/NOSPNeuralIndex.hpp`)
  - **Targeted Goals:**
    - View-depth partitioning of instances reflects each instance's actual bounding box, not just its centre point.
    - Near/Far sub-volumes are tight enough that near-to-far ordering actually buys early-Z and t-max benefits.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `extent-aware-classification`: Classify an instance by where its box lies relative to the plane (fully near, fully far, straddling) instead of via a one-vertex proxy.
    - [ ] `straddle-policy`: Decide and document what happens to an instance whose box straddles the plane — today it is assigned wholly to the side its centre falls on.
    - [ ] `tight-child-box-audit`: Confirm the recomputed tight child boxes still satisfy oracle parity after the classification change.
  - **Done when:** instance classification is extent-aware, the straddle policy is documented, and oracle parity against `BruteForceIndex` still holds.
  - **Note:** the proxy feeds `PartitionTrianglesViewDepth` one degenerate triangle per object at its box centre, so the splitter classifies a point rather than a box. Oracle parity is unaffected because the visible set is preserved, but partition QUALITY is — a box straddling the plane lands entirely on one side. The cull boxes are safe: they are separately recomputed tight from the real boxes. Only the Near/Far split is coarse.

## Real-Data Pipeline Runners & Architectural Remediation (2026-10-06): mirrors of `todo.md`

> Master entries, the Heightened Test Protocol (HTP) and the verified findings live in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) under *Real-Data Pipeline Runners & Architectural Remediation (2026-10-06 investigation)*. Tick here only when the master entry is ticked.

- [ ] **split-family-registry**: One `ISplitFamily` interface + shared scorer + `.nospfam` sidecar; axis and view-depth families moved behind it bit-identically — plan: [`.ignore/implementation/plan_split_family_registry.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_split_family_registry.md) — mirror of `todo.md`
- [ ] **camera-frame-split-family**: Planes with camera right / up / forward normals (screen left|right, top|bottom, depth); equivariance-tested — plan: [`.ignore/implementation/plan_camera_frame_split_family.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_camera_frame_split_family.md) — mirror of `todo.md`
- [ ] **view-depth-camera-to-object-slide**: Forward-axis plane slid over the full camera-to-object range at 64 stations; cost curve with the degenerate camera-side zone labeled — plan: [`.ignore/implementation/plan_view_depth_camera_to_object_slide.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_view_depth_camera_to_object_slide.md) — mirror of `todo.md`
- [ ] **free-oriented-split-family**: Icosphere normals (+ world axes) × offsets with angle diagnostics; implements `oriented-label-generation` — plan: [`.ignore/implementation/plan_free_oriented_split_family.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_free_oriented_split_family.md) — mirror of `todo.md`
- [ ] **pca-split-family**: Planes along the mesh's principal axes under the shared metric, with a frame-stability flag — plan: [`.ignore/implementation/plan_pca_split_family.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_pca_split_family.md) — mirror of `todo.md`
- [ ] **multi-level-mixed-family-labels**: Depth 1–3 label trees where each node picks the best candidate across all families — plan: [`.ignore/implementation/plan_multi_level_mixed_family_labels.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_multi_level_mixed_family_labels.md) — mirror of `todo.md`
- [ ] **neural-index-real-predictor**: `NOSPNeuralIndex` requires an injected predictor; heuristic renamed `DominantAxisIndex`; instance culling-cost labels + oracle benchmarked on bunny instances — plan: [`.ignore/implementation/plan_neural_index_real_predictor.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_neural_index_real_predictor.md) — mirror of `todo.md`
- [ ] **per-view-structure-selection**: Same ray grid through every partitioning structure via one counted kernel over exported trees; per-view cheapest structure + view-dependence index — plan: [`.ignore/implementation/plan_per_view_structure_selection.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_per_view_structure_selection.md) — mirror of `todo.md`
- [ ] **collection-campaign-runner**: `nosp_collect` main entry: meshes × categories (`all` or a list) over one shared pose set; per-mesh datasets, `campaign.json`, `winners.csv`, quarantined median timing — plan: [`.ignore/implementation/plan_collection_campaign_runner.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_collection_campaign_runner.md) — mirror of `todo.md`
- [ ] **asymmetric-split-depth-experiment**: Test near-side vs far-side split depth (view-optimized levels dNear×dFar ∈ {0..3}² and per-side SAH granularity) at equal budget across 6 distances × 3 meshes; computed go/no-go before any adoption (Difficulty: Hard, Effort: High — `src/spatial/HierarchicalLabeler.cpp`, `src/spatial/SideBudgetBuilder.cpp`, `src/spatial/DepthBudgetSweep.cpp`) — plan: .ignore/implementation/plan_asymmetric_split_depth_experiment.md (Stage 1, Item 1) — mirror of `todo.md`
- [ ] **partitioner-gradient**: Phase 1 umbrella: per-domain build-once bucket of structure types, counted frustum-culling kernel, cell-layout interface, `.nospgrad` labeler (ray + cull workloads), Gate 1 tournament (Difficulty: Hard, Effort: High — `src/spatial/PartitionerBucket.cpp`, `src/spatial/CountedFrustumQuery.cpp`, `src/spatial/GradientCellLayout.cpp`, `src/spatial/PartitionerGradientLabeler.cpp`, `src/spatial/GradientTournament.cpp`) — plan: [`.ignore/implementation/plan_partitioner_gradient.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient.md) (Stage 1, Item 1) — mirror of `todo.md`
- [x] **partitioner-gradient-whole-view**: Variant A: one structure per whole view (Difficulty: Easy, Effort: Low — `src/spatial/GradientCellLayout.cpp`) — plan: [`.ignore/implementation/plan_partitioner_gradient_whole_view.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient_whole_view.md) (Stage 1, Item 1) — mirror of `todo.md` — **DONE 2026-10-07:** Gate 1 rows complete for both workloads at full scale (6,144 poses × 64² rays); W_ray pooled net oracle gain 0.000000 % on every level (NOTHING TO LEARN, view-dependence 0.000000), W_cull 0.836207 % pooled / 5.017240 % at level 0 (KEPT); workload recommendation `W_cull`; playground flow PASS exit 0; evidence `.ignore/benchmark_results/partitioner_gradient/REPORT.md`
- [x] **partitioner-gradient-mesh-chunks**: Variant B: K³ centroid chunks, each with its own bucket (Difficulty: Medium, Effort: Medium — `src/spatial/MeshChunkLayout.cpp`) — plan: [`.ignore/implementation/plan_partitioner_gradient_mesh_chunks.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient_mesh_chunks.md) (Stage 1, Item 1) — mirror of `todo.md` — **DONE 2026-10-09:** Gate 1 rows complete for all $K \in \{2, 3, 4\}$ on both workloads (`W_ray`, `W_cull`); 3/6 pairs survive (k2/W_ray depth 5: 1.83%, k2/W_cull depth 0: 4.96%, k4/W_cull depth 0: 4.87%); workload recommendation `W_cull`; 317,446 checks / 0 failures (CTest #13); playground flow PASS exit 0.
- [x] **partitioner-gradient-frustum-cells**: Variant C: screen tile × view-depth slice cells over one global bucket (Difficulty: Hard, Effort: Medium — `src/spatial/FrustumCellLayout.cpp`) — plan: [`.ignore/implementation/plan_partitioner_gradient_frustum_cells.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient_frustum_cells.md) (Stage 1, Item 1) — mirror of `todo.md`
- [ ] **oracle-integrity-and-headroom-verification**: Audit fixes and hardening for spatial partition oracle: eliminate unsigned counter underflow in repeat bookkeeping, replace exact float hit comparisons with relative tolerance, correct azimuth cone rotation in `ApplyLookOffset`, tight OBB depth intervals, SAH-forced 0% headroom control, winner's curse held-out ray check, and hardware calibration sweeps (Difficulty: Medium, Effort: Medium — `include/nosp/spatial/PartitionerGradientLabeler.hpp`, `src/spatial/PartitionerGradientLabeler.cpp`, `tests/spatial/test_oracle_integrity.cpp`) — plan: [`.ignore/implementation/plan_oracle_integrity_and_headroom_verification.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_oracle_integrity_and_headroom_verification.md) (Stage 1, Item 1) — mirror of `todo.md`
- [ ] **partitioner-gradient-algorithm-depth**: Phase 2 (linked): per-entrant depth ladders, pair bucket, `.nospgrad` v2 with the optimal depth per algorithm, Gate D, pair pruner (Difficulty: Hard, Effort: High — `src/spatial/DepthLadder.cpp`, `src/spatial/PairPruner.cpp`) — plan: [`.ignore/implementation/plan_partitioner_gradient_algorithm_depth.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient_algorithm_depth.md) (Stage 1, Item 1) — mirror of `todo.md`
- [ ] **inference-cache-interface**: `InferenceCache` seam in front of `SplitPredictor`, lookup-first refit, hit / miss / out-of-band counters (Difficulty: Medium, Effort: Medium — `include/nosp/neural/InferenceCache.hpp`) — plan: [`.ignore/implementation/plan_inference_cache_precompute.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_inference_cache_precompute.md) (Stage 1, Item 1) — mirror of `todo.md`
- [ ] **cache-heatmap-store**: Pose-keyed store that builds on `cached-partition-buckets` and `plane-validity-radius-heatmap`, filled from model predictions with fingerprint refusal (Difficulty: Hard, Effort: High — `src/spatial/RetentionMatrix.cpp`, `src/spatial/ValidityRadiusMap.cpp`) — plan: [`.ignore/implementation/plan_inference_cache_precompute.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_inference_cache_precompute.md) (Stage 2, Item 1) — mirror of `todo.md`
- [ ] **runtime-latency-zero-alloc-bridge**: Eliminate hidden heap allocations in `OnnxRuntimeBridge` and `DynamicPartitionController`, amortize refit latency via asynchronous double-buffered BVH updates with frame-boundary swaps, add predictive pose extrapolation and cooldown, eliminate $O(N)$ ascending sort overhead in `SpatialIndex::Query`, and ensure thread-safe generation stamp wrap handling (Difficulty: Hard, Effort: High — `include/nosp/neural/OnnxRuntimeBridge.hpp`, `src/neural/OnnxRuntimeBridge.cpp`, `include/nosp/neural/DynamicPartitionController.hpp`, `src/neural/DynamicPartitionController.cpp`, `include/nosp/spatial/SpatialIndex.hpp`, `src/spatial/BVHIndex.cpp`, `tests/neural/test_zero_alloc_runtime_bridge.cpp`) — plan: [`.ignore/implementation/plan_runtime_latency_zero_alloc_bridge.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_runtime_latency_zero_alloc_bridge.md) (Stage 1, Item 1) — mirror of `todo.md`
- [ ] **onion-operational-inference-layer**: Mature the Onion Solution into an operational inference layer: 16-bin anisotropic radii, 5th-percentile conformal calibration (95% confidence), Lipschitz continuous interpolation, object-space invariance, velocity-aware gating ($t_{\text{exit}}$), speculative background inference at 80% margin (0 main stalls), 3-tier cascade (Hold / 1D local refit / Full ONNX), self-healing verifier, and path replay benchmark — plan: [`.ignore/implementation/plan_onion_operational_inference_layer.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_onion_operational_inference_layer.md) — mirror of `todo.md`

