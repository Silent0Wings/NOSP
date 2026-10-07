# Implementation Plan: Partitioner Gradient (learn which cached spatial partitioning structure to use per camera pose × depth level)

**Feature Name:** `partitioner-gradient`
**Plan Status:** 🟡 Planned
**Type:** umbrella entry. Owns the shared contracts (structure bucket, counted workloads, dataset, tournament, Model 4, runtime switch controller). Three **variant entries** define what a "cell" of the dataset is; they are tested against each other and the worst is dropped by measurement (§4, Stage 2, Item 5):
- `partitioner-gradient-whole-view` (variant A): [plan_partitioner_gradient_whole_view.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient_whole_view.md)
- `partitioner-gradient-mesh-chunks` (variant B): [plan_partitioner_gradient_mesh_chunks.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient_mesh_chunks.md)
- `partitioner-gradient-frustum-cells` (variant C): [plan_partitioner_gradient_frustum_cells.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient_frustum_cells.md)

**Phase 2 (separate linked entry, user 2026-10-06):** `partitioner-gradient-algorithm-depth`: [plan_partitioner_gradient_algorithm_depth.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient_algorithm_depth.md). It collects data over many (algorithm × build depth) picks, records the optimal depth per algorithm, and trains a second-stage model that predicts **both the optimal algorithm and the recommended depth of that algorithm**. This entry (Phase 1) predicts the algorithm only, at each algorithm's default depth. Phase 2 reuses every Phase 1 contract and runs on the variant(s) that survive Phase 1's Gate 1.

**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, section J (entry `partitioner-gradient`); mirrored in `todo_models_ml.md`, `todo_spatial_splitting.md`, `todo_raylib_integration.md`.

**Depends on:**
- `per-view-structure-selection` (hard): `CountedTree`, `CountedGrid`, the exporters, the frozen entrant ids, and the single counted ray kernel. This entry does **not** re-implement any of them.
- `multi-distance-orbit-sampling` (hard): the distance shells **are** the depth levels.
- `runtime-inference-replay-runner` (for Gate 2 path replay), `dataset-fingerprint-chain` (implemented), `headroom-ceiling-precheck` (implemented).
- Reuses: `SplitStabilizerConfig` (`include/nosp/neural/SplitStabilizer.hpp:9`), `PredictionCache` dirtiness thresholds, `SplitPredictor` (`include/nosp/neural/DynamicPartitionController.hpp:68`), `Frustum::Intersects` (`include/nosp/spatial/SpatialIndex.hpp:24`), `CompositeTraversalCost` (`include/nosp/spatial/TraversalKernel.hpp:64`).

**Compared against:** the single best global structure (the status quo: one structure for every view), the per-cell oracle, a non-neural nearest-pose lookup (the `cached-partition-buckets` idea applied to structure ids), random choice, and, as a reference row only, NOSP-oracle (view-dependent root plane, not cacheable).

**Target Files:**
- `include/nosp/spatial/PartitionerBucket.hpp`, `src/spatial/PartitionerBucket.cpp` (new: the cached bucket x_00..x_0n per domain, built once)
- `include/nosp/spatial/CountedFrustumQuery.hpp`, `src/spatial/CountedFrustumQuery.cpp` (new: counted frustum query over `CountedTree` / `CountedGrid`)
- `include/nosp/spatial/GradientCellLayout.hpp`, `src/spatial/GradientCellLayout.cpp` (new: the layout interface + `WholeViewLayout`; B and C add their own files)
- `include/nosp/spatial/PartitionerGradientLabeler.hpp`, `src/spatial/PartitionerGradientLabeler.cpp` (new: per pose × depth × cell × entrant counts, both workloads)
- `include/nosp/spatial/PartitionerGradientDataset.hpp`, `src/spatial/PartitionerGradientDatasetFile.cpp` (new `.nospgrad` format)
- `include/nosp/spatial/GradientTournament.hpp`, `src/spatial/GradientTournament.cpp` (new: Gate 1 oracle headroom + elimination)
- `src/tools/PartitionerGradientMain.cpp` (new executable `nosp_partitioner_gradient`)
- `include/nosp/neural/StructureSwitchController.hpp`, `src/neural/StructureSwitchController.cpp` (new: runtime "when to switch")
- `include/nosp/spatial/GradientSwitchIndex.hpp`, `src/spatial/GradientSwitchIndex.cpp` (new: `SpatialIndex` adapter so the harness can compare it fairly)
- `src/tools/RuntimeReplay.cpp` (`--predictor gradient`, `--predictor gradient-lookup`)
- `tools/training/nosp_gradient_schema.py`, `tools/training/nosp_train/model4_structure_selector.py`, `tools/training/train_model4.py`, `tools/training/export_model4_onnx.py`, `tools/training/configs/model4_structure_selector.yaml`, `tools/training/plot_partitioner_gradient.py` (new)
- `assets/neural/nosp_model4_structure_<variant>_<workload>.onnx` (generated, provenance-stamped)
- Tests: `tests/spatial/test_partitioner_bucket.cpp`, `tests/spatial/test_counted_frustum_query.cpp`, `tests/spatial/test_partitioner_gradient_labeler.cpp`, `tests/spatial/test_gradient_tournament.cpp`, `tests/neural/test_structure_switch_controller.cpp`, `tools/training/tests/test_gradient_schema.py`, `tools/training/tests/test_model4_structure_selector.py`
- `CMakeLists.txt`

**Architectural References:**
- `architectural_solution.md` §3.1 (ray grid, cost objective; viewpoint sampling), §3.3 (dual models; **Model 1/2 contracts untouched**, Model 4 has its own ONNX file and tensor names, keeps the frozen 7-D `camera_pose` input), §3.4 (comparison suite, `SpatialIndex` interface, BruteForce oracle), §3.5 (shared frustum extraction and exact AABB-frustum test).
- `design_intent.md` §1.2 (fair comparison; one label per view by measurement; non-unique optima → near-tie-aware loss), §1.3 (root-plane identity washes out under SAH; this entry moves the choice from *plane* to *whole structure*), §3 (Stanford Bunny is the scene).
- `.agents/AGENTS.md` (zero allocation in query/render loops; oracle parity; RAII ONNX sessions; namespaces).

---

## 1. Problem Statement & Scope

### 1.1 Problem (user, 2026-10-06)
Keep a **bucket of spatial partitioning structures**, each built once and cached: `[x_00, x_01, …, x_0n]`. For each camera view of the bunny, measure which structure is cheapest. The measurements form a dataset that, laid out per depth level, looks like a grid of cells. The user drew it as a "city block", but that was an analogy; there is **no city**:

```
input                                         label
[camera position (3), orientation (4), depth level]  ->  x_0V   (index into the bucket)

depth level d_01 (very close) ... d_0k (very far)  =  the multi-distance orbit shells
per depth level, the poses form a 2-D map; each cell holds its winning structure:

  d_01:  |x_06||x_06||x_02||x_00| ...      d_02:  |x_01||x_07||x_02||x_00| ...
         |x_06||x_01||x_04||x_04| ...             |x_02||x_01||x_04||x_04| ...
```

A model trained on this dataset tells the runtime **when to switch** to another cached structure, so the renderer always queries with the structure that is cheapest for the current view. The label map changes across the pose sphere and across depth levels. That change is the "gradient" of recommended partitioners.

### 1.2 Decisions (user, 2026-10-06)
| Question | Decision |
|---|---|
| What is in the bucket | **Structure types** (BVH variants, octree, uniform grid, k-d, R-tree, PCA-oriented, BruteForce), each built once, from `per-view-structure-selection`'s entrant table |
| Which cost defines "best" | **Both workloads**, labeled and reported separately, never mixed: (W_ray) triangle ray traversal, (W_cull) frustum culling. Narrowed to one later, from the Gate 1 numbers |
| What one dataset cell is | **All three readings are planned as separate entries** (A: whole view, B: mesh chunk, C: frustum cell). Test first, keep the best, drop the worst by quantitative evaluation |
| Scene | **The Stanford Bunny** (`external/3d/bunny.obj.txt`). "City" was an analogy for the grid-shaped dataset only |

### 1.3 Definitions
- **Bucket** `X = {x_0 … x_{n−1}}`: the frozen entrant ids of `per-view-structure-selection` whose export status is `Ok`. NOSP-oracle is view-dependent (built per pose), so it cannot be cached and is **not** in the bucket. It appears only as a reference row. An `Uncounted` entrant is never labeled and never predicted.
- **Domain**: a set of triangles that gets its own bucket. A and C have one domain (the whole bunny). B has one domain per mesh chunk.
- **Cell**: the unit that receives one label. A: the whole view (1 cell). B: a mesh chunk (cell = domain). C: a screen tile × view-depth slice of the current frustum.
- **Depth level** `ℓ`: the index of the camera distance shell from `multi-distance-orbit-sampling` (`--radius-scales 0.4,0.6,1,2,4,8` × auto-fit radius → ℓ = 0..5, very close to very far). It is an **explicit model input**, as the user specified. Under look-at-center poses, ℓ is also encoded in ‖p − c‖, so an ablation without the ℓ input is run and reported (Stage 2, Item 6). The ablation result is a measurement, not a reason to remove the input.
- **Terminology warning (user, 2026-10-06):** "depth" has two meanings in this feature. **Depth level** here = camera-to-object **distance**. The **split depth** (an algorithm's max split depth) is a separate quantity that Phase 2 (`partitioner-gradient-algorithm-depth`) captures and predicts; Phase 1 keeps every algorithm at its default split depth.
- **Orientation**: the camera quaternion. With look-at-center poses it is a function of position, so it carries information only when the look direction is offset. The dataset therefore has a `lookOffsetsDeg` dimension (default `{0}` for the canonical set, plus a recorded sweep `{0, 5, 10}` × 4 azimuths). Its effect is measured, not assumed.
- **Cost of a cell under structure v**: W_ray → `Ct·nodeTests + Ci·triTests` from the counted ray kernel (weights from `CompositeTraversalCost`). W_cull → `Cn·nodeFrustumTests + Co·objectTests` from the counted frustum query; `Cn = Co = 1` by default, ratio swept {0.5, 1, 2}. Any dispatch overhead a layout adds (chunk-box tests, per-slice restarts, duplicate object tests) is counted by the same kernels and charged to that layout.
- **Oracle**: per cell, `argmin_v cost(cell, v)`, ties within 0.1% go into a `tieMask`.
- **Global best**: the single structure with the lowest total cost over the whole dataset (per workload), used for every view **on the whole bunny, with no layout overhead**. This is the status quo every variant must beat.
- **Net oracle gain** of a variant: `1 − C_oracle(variant) / C_globalBest`, where `C_oracle` includes the variant's own dispatch overhead.

### 1.4 Goals
1. A cached bucket of structure types per domain, built once, with memory reported.
2. Counted, deterministic costs per (pose, depth level, look offset, cell, structure) for both workloads.
3. The `.nospgrad` dataset per (variant, workload), with the "gradient map" plots per depth level (the user's grid picture, drawn from real data).
4. **Gate 1 (before any training):** tournament of the three variants × two workloads on net oracle gain. The worst variant is dropped. The workload recommendation is recorded for the user's later narrowing.
5. **Model 4** (PyTorch → ONNX): `[camera_pose, depth_level] → structure logits per cell`.
6. **Runtime** `StructureSwitchController`: all structures prebuilt; per cell, switch only when the prediction holds (hysteresis); a switch is an index swap with zero allocation.
7. **Gate 2 (after training):** held-out and replayed-path evaluation of the surviving variants; the best one is picked.

### 1.5 Non-Goals
- No city scene, no procedural scene, no multi-instance scene. The bunny only; the two contrasting meshes (`elongated_diagonal`, `high_depth_complexity`) are used only for the generalization row in the evidence report, once the campaign runner provides them.
- No new structure types. The bucket is exactly the `per-view-structure-selection` entrant table.
- No change to the Model 1, Model 2 or Model 3 contracts, or to the `SpatialIndex` interface.
- No silent workload merge. A blended cost of W_ray and W_cull is not computed.
- `per-view-structure-selection` §1.4 lists "a model that predicts the structure class" as a non-goal, to be opened only if the view-dependence index is non-trivial. This entry is that follow-up, opened on the user's request on 2026-10-06, and it uses the **same condition** as its Gate 1. No model is trained for a variant whose oracle gain fails Gate 1.

---

## 2. Architectural Principles & Golden Rules
1. **One counting kernel per workload.** Ray costs come only from `TraverseCountedTree` / `TraverseCountedGrid` (`per-view-structure-selection`). Culling costs come only from `QueryCountedTree` / `QueryCountedGrid` (this entry). Layouts only split rays into segments or frusta into sub-frusta. They never increment a counter (static check `single_counter_enforced`).
2. **Shared intersection math.** The culling kernel calls `Frustum::Intersects` for every node and object box. No second AABB-frustum test exists.
3. **Oracle parity always.** For every structure, every layout and both workloads, the result (closest hit per ray; visible object set per frustum) equals BruteForce. A structure choice changes cost, never correctness.
4. **Build once, choose per view.** Every bucket structure is view-independent and built at load. The per-view work is counting (offline) or an index swap (runtime). Nothing is rebuilt per frame.
5. **Zero allocation** in the counted kernels, the labeler's per-pose loop after warm-up, `StructureSwitchController::Update`, and `GradientSwitchIndex::Query` (`NOSP_EXPECT_NO_ALLOC`). Stacks, mailboxes, dedup stamps and per-cell arrays are sized at build.
6. **Cells must be separable, and it is tested.** Each variant must show that the sum of per-cell argmins equals the joint optimum over all label combinations (exhaustive check on a small fixture). This makes per-cell labels exact rather than greedy.
7. **Gates decide, not expectations.** Gate 1 runs before training and can stop the whole entry with a recorded negative result. Gate 2 picks the variant. Every number is stated per workload, per depth level, and pooled.
8. **Fingerprint chain** (`dataset-fingerprint-chain`): mesh → `.nospgrad` → run manifest → ONNX metadata → predictions → report; exit 4 on mismatch.
9. **RAII** ONNX sessions through `OnnxRuntimeBridge`. **Namespaces:** bucket, kernels, layouts, labeler, dataset, tournament, `GradientSwitchIndex` in `nosp::spatial`; controller in `nosp::neural`.
10. **Determinism:** `.nospgrad`, the tournament table and the plots are byte-identical across thread counts and reruns.

---

## 3. Already-Implemented / Baseline State (verified 2026-10-06)
- `SpatialIndex` with `Build / Update / Query / MemoryUsage / Name`; `Frustum::Intersects(const BoundingBox&)` at `include/nosp/spatial/SpatialIndex.hpp:24`; `BruteForceIndex` is the oracle (`SpatialIndex.hpp:70`).
- Backends present in `src/spatial/`: `BVHIndex`, `TinyBVHIndex`, `BinnedSAHSplitter` (`FlatBVH`), `OctreeIndex`, `UniformGridIndex`, `IndexiconAdapters` (kd / quad / R-tree), `PCAOrientedIndex`, `BruteForceIndex`.
- `TraversalKernel.hpp`: `TraverseRay<Count>`, `TraversalStats`, `CompositeTraversalCost` (line 64). No frustum counting exists; `MetricsCollector::TraversalCounters` exists but no backend fills it.
- `CountedTree`, `CountedGrid`, exporters, `StructureSelector`: **planned, not implemented** (`plan_per_view_structure_selection.md`). This entry blocks on them.
- `OrbitRig` (relaxed Fibonacci, fixed radius today); distance shells **planned** (`plan_multi_distance_orbit_sampling.md`).
- `SplitStabilizer` / `SplitStabilizerConfig{consecutiveFrameThreshold = 3, ...}` (`include/nosp/neural/SplitStabilizer.hpp:9`); `PredictionCache` (dirty check 0.05·R / 2.5°); `DynamicPartitionController` with `SplitPredictor` slots (`DynamicPartitionController.hpp:68`); `OnnxRuntimeBridge`.
- Training side: Model 1 ResMLP trunk + Fourier lift (`tools/training/nosp_train/model1_architecture.py`), `losses.py`, `onnx_provenance.py`, `nosp_eval`, splits `interleaved` / `cap_holdout` / `distance_holdout` (the last planned in `multi-distance-orbit-sampling`).
- Tests: `tests/spatial/`, `tests/neural/`, `tools/training/tests/` exist; none covers structure selection or frustum counting.

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures

**Stage 1, Item 1: `PartitionerBucket`** (`nosp::spatial`)
```cpp
namespace nosp::spatial {
struct BucketEntry {
    std::uint16_t   entrantId;          // frozen id from per-view-structure-selection
    std::string_view name;
    ExportStatus    status;             // Ok | Uncounted | NotApplicable
    std::string     reason;             // non-empty unless Ok
    std::size_t     memoryBytes;        // exported counted form + native backend
    double          buildMs;            // diagnostic only
};
class PartitionerBucket {
public:
    // Builds every entrant over the domain's triangles once; exports to counted form.
    static PartitionerBucket Build(std::span<const Triangle> domainTris,
                                   std::span<const std::uint32_t> callerIds,   // ids in mesh space
                                   const PartitionConfig&);
    [[nodiscard]] std::span<const BucketEntry> Entries() const noexcept;
    [[nodiscard]] std::uint16_t Size() const noexcept;                         // n (Ok entries only)
    [[nodiscard]] const CountedTree* Tree(std::uint16_t slot) const noexcept;  // nullptr for the grid
    [[nodiscard]] const CountedGrid* Grid(std::uint16_t slot) const noexcept;
    [[nodiscard]] BoundingBox DomainBounds() const noexcept;
    [[nodiscard]] std::size_t TotalMemoryBytes() const noexcept;
};
}
```
Bucket slot order is the ascending frozen entrant id over `Ok` entries; the slot ↔ entrant table is written into every dataset and ONNX file.

**Stage 1, Item 2: Counted frustum query** (`nosp::spatial`)
```cpp
struct CullStats { std::uint64_t nodeTests = 0, objectTests = 0, visible = 0; };
struct CullScratch {                      // per worker, sized once
    std::vector<std::uint32_t> stack;
    std::vector<std::uint32_t> stamp;     // per object id, dedup for overlapping cells
    std::uint32_t epoch = 0;
};
template <bool Count>
void QueryCountedTree(const CountedTree&, std::span<const BoundingBox> objectBoxes,
                      const Frustum&, CullScratch&, std::span<std::uint32_t> visibleOut,
                      std::uint32_t& visibleCount, CullStats*) noexcept;
template <bool Count>
void QueryCountedGrid(const CountedGrid&, std::span<const BoundingBox> objectBoxes,
                      const Frustum&, CullScratch&, std::span<std::uint32_t> visibleOut,
                      std::uint32_t& visibleCount, CullStats*) noexcept;
[[nodiscard]] inline double CompositeCullCost(const CullStats& s, double cn = 1.0, double co = 1.0) noexcept;
```
Rules: each node box tested with `Frustum::Intersects` counts 1 node test. A node fully inside the frustum still descends (no "fully inside" shortcut in v1, so every backend is charged the same way; a shortcut variant may be added later as a separately named rule). Each leaf object box tested counts 1 object test. Grid: each cell overlapping the frustum's AABB-clipped extent counts 1 node test; per-query mailboxing via `stamp`/`epoch` so an object is tested at most once per query. Objects are the 4,968 per-triangle AABBs of the bunny, the same build input as W_ray.

**Stage 1, Item 3: Cell layout interface** (`nosp::spatial`)
```cpp
enum class GradientVariant  : std::uint8_t { WholeView = 0, MeshChunks = 1, FrustumCells = 2 };
enum class GradientWorkload : std::uint8_t { RayTraversal = 0, FrustumCulling = 1 };
struct CellSegment { std::uint32_t cell; float tMin, tMax; };   // ray workload
struct CellFrustum { std::uint32_t cell; Frustum frustum; bool active; };
struct LayoutFrame { Camera3D camera; Frustum full; float nearT, farT; };  // per pose, computed once
class GradientCellLayout {
public:
    virtual ~GradientCellLayout() = default;
    [[nodiscard]] virtual GradientVariant Variant() const noexcept = 0;
    [[nodiscard]] virtual std::uint32_t   CellCount() const noexcept = 0;
    [[nodiscard]] virtual std::uint32_t   DomainCount() const noexcept = 0;        // A,C: 1; B: chunks
    [[nodiscard]] virtual std::uint32_t   DomainOf(std::uint32_t cell) const noexcept = 0;
    [[nodiscard]] virtual bool            ViewDependentCells() const noexcept = 0; // C: true
    // Front-to-back segments of one ray; out sized to CellCount(); no allocation.
    virtual std::uint32_t SegmentRay(const Ray&, const LayoutFrame&, std::span<CellSegment> out) const noexcept = 0;
    // One sub-frustum per cell (inactive cells skipped); no allocation.
    virtual void CellFrusta(const LayoutFrame&, std::span<CellFrustum> out) const noexcept = 0;
    // Layout-level overhead (e.g. chunk-box tests), counted by the shared kernels.
    virtual void CountOverhead(const Ray&, const LayoutFrame&, TraversalStats&) const noexcept = 0;
    virtual void CountOverhead(const LayoutFrame&, CullStats&) const noexcept = 0;
};
class WholeViewLayout final : public GradientCellLayout { /* 1 cell, 1 domain, no overhead */ };
```
`MeshChunkLayout` (variant B) and `FrustumCellLayout` (variant C) implement this interface in their own entries. The ray kernel must honor `Ray::tMin/tMax` (segment traversal). If the current `Ray` lacks `tMin`, it is added with a default of 0, bit-identical for existing callers (test `ray_tmin_default_bit_identical`).

**Stage 1, Item 4: Labeler + record** (`nosp::spatial`)
```cpp
struct GradientConfig {
    GradientVariant variant; GradientWorkload workload;
    std::vector<float> radiusScales{0.4f, 0.6f, 1.0f, 2.0f, 4.0f, 8.0f};   // depth levels
    std::uint32_t directions = 1024;                                          // per shell
    std::vector<float> lookOffsetsDeg{0.0f};                                  // sweep run: {0,5,10}
    std::uint32_t lookAzimuths = 4;                                           // per non-zero offset
    std::uint32_t rays = 64;                                                  // M (M×M grid)
    double ct = 1.0, ci = 1.0, cn = 1.0, co = 1.0;                            // stored; costs recomputed at train time
    std::uint64_t seed = 1337;
};
struct CellCounts { std::uint32_t nodeTests, leafTests; };                    // per entrant per cell
struct GradientRecord {                                                        // fixed size per (variant, n, cells)
    std::array<float, 7> cameraPose;      // p_x,p_y,p_z,q_w,q_x,q_y,q_z (frozen 7-D layout)
    std::uint8_t depthLevel; std::uint8_t lookOffsetIdx; std::uint16_t lookAzimuthIdx;
    std::uint32_t poseId;
    // followed by cells × n CellCounts, cells × overhead CellCounts, cells × {winnerSlot, tieMask, marginPct}
};
class PartitionerGradientLabeler {
public:
    PartitionerGradientLabeler(std::span<const Triangle>, const GradientCellLayout&,
                               const PartitionConfig&, const GradientConfig&);  // builds one bucket per domain
    void LabelPose(const LayoutFrame&, std::span<const Ray>, GradientScratch&, GradientRecordView out) const noexcept;
};
```

**Stage 1, Item 5: `.nospgrad` v1 format.** Header: magic `NOSPGRAD`, version 1, variant, workload, n, entrant table {slot, entrantId, name, status, reason, memoryBytes}, cellCount, domainCount, depth-level table (scale, absolute radius), look-offset table, ray count, stored weights, mesh SHA-256, `PartitionConfig` string, per-variant layout parameters, then fixed-size records, then CRC32. Raw counts are stored, so weights (`Ct/Ci`, `Cn/Co`) can be swept at train/eval time without recollecting. Python mirror `nosp_gradient_schema.py` with an `itemsize` assert. Provenance sidecar reuses `DatasetProvenance` fields plus variant, workload, layout parameters.

**Stage 1, Item 6: Model 4 ONNX contract.** File `assets/neural/nosp_model4_structure_<variant>_<workload>.onnx`.
- Inputs: `camera_pose [B, 7]` (same normalization as Model 1, distance-preserving), `depth_level [B, 1]` (float; ℓ / (L−1)).
- Output: `structure_logits [B, C, n]`, where C = cell count (A: 1). Slots whose entrant is not `Ok` are masked to −inf inside the graph.
- Variant C adds no extra input: its cells are view-relative, so the pose already defines them.
- Metadata: `nosp.dataset_sha256`, `nosp.mesh_sha256`, `nosp.checkpoint_sha256`, `nosp.variant`, `nosp.workload`, `nosp.cells`, `nosp.bucket_table` (slot → entrant id JSON), `nosp.depth_scales`.

**Stage 1, Item 7: Runtime switch controller** (`nosp::neural`)
```cpp
struct SwitchConfig {
    SplitStabilizerConfig hysteresis{};   // consecutiveFrameThreshold = 3 by default
    float marginThreshold = 0.0f;         // switch only if softmax(new) − softmax(active) ≥ margin; swept {0, 0.05, 0.1}
    bool  inferOnlyWhenDirty = true;      // PredictionCache dirty thresholds (0.05·R, 2.5°)
};
struct SwitchTelemetry { std::uint64_t frames, inferences, switches, heldFrames; };
class StructureSwitchController {
public:
    StructureSwitchController(std::span<const spatial::PartitionerBucket> buckets,  // one per domain
                              const spatial::GradientCellLayout&, StructurePredictor&, SwitchConfig);
    void Update(const Camera3D&, std::uint8_t depthLevel) noexcept;                 // may infer; applies hysteresis
    [[nodiscard]] std::span<const std::uint16_t> ActiveSlots() const noexcept;      // per cell
    [[nodiscard]] const SwitchTelemetry& Telemetry() const noexcept;
};
class StructurePredictor {                                                          // ONNX or lookup
public:
    virtual ~StructurePredictor() = default;
    virtual void Predict(const Camera3D&, std::uint8_t depthLevel, std::span<float> logitsOut) noexcept = 0; // C × n
};
```
Two implementations: `OnnxStructurePredictor` (Model 4 via `OnnxRuntimeBridge`, preallocated tensors) and `LookupStructurePredictor` (the non-neural baseline: nearest dataset pose in the same depth level, through a cube-map table like `cached-partition-buckets`, 6 × 64 × 64 cells per level). At runtime, `depthLevel` is the shell nearest to the camera's distance in log-radius; a distance outside the shell range clamps and is counted as out-of-band.

**Stage 1, Item 8: `GradientSwitchIndex : SpatialIndex`** — `Build` builds the buckets; `SetView(const Camera3D&)` calls the controller; `Query` dispatches per cell to the active structure's native backend and dedups. It registers in `ComparisonHarness` next to the static backends, so it is measured with the same frusta and the same exact test.

### Stage 2: Core Algorithm & Implementation

**Stage 2, Item 1: Counted frustum kernel.** `QueryCountedTree`: iterative stack, `Frustum::Intersects` per popped node, leaves test each object box; `QueryCountedGrid`: clip the frustum's AABB to the grid bounds, visit overlapping cells, mailbox objects. First gate before anything else: BruteForce parity and an exact hand-count on fixtures.

**Stage 2, Item 2: Bucket.** Build every entrant once per domain from the same per-triangle AABB list in the same order; export with the `per-view-structure-selection` exporters; record memory and build time. The uniform grid enters at three cell sizes (backend default, √n-per-axis, best of a 5-point sweep), each a separate labeled slot, as in that plan (§6). This is the only place where one backend contributes more than one slot.

**Stage 2, Item 3: Labeling.** For each depth level ℓ, each relaxed direction, each look offset: build the `LayoutFrame` and ray grid once; for each cell and slot, count the cost:
- W_ray: for each ray, `SegmentRay` → for each segment in front-to-back order, `TraverseCountedTree<true>` on the cell's active-candidate structure with `[tMin, min(tMax, closestSoFar)]`; stop at the first segment with a hit. Because the closest hit is the same for every correct structure, the `tMax` entering each segment does not depend on which structure the earlier cells used. That is why per-cell costs can be computed independently per slot.
- W_cull: for each `CellFrustum`, `QueryCountedTree<true>` per slot; union with the stamp array.
- Plus `CountOverhead` once per pose (structure-independent, stored separately).
Winner per cell = argmin; tie mask within 0.1%; margin = winner vs runner-up. Parallel over poses, ordered writer, checkpoint/resume (the `.nospds` contracts).

**Stage 2, Item 4: Gradient maps (the user's grid, from real data).** `plot_partitioner_gradient.py DIR`:
- `gradient_d<ℓ>.png` per depth level: equirectangular map of the pose sphere, one categorical color per slot (winner), hatch where `tieMask` has > 1 bit;
- `switch_boundaries_d<ℓ>.png`: poses whose winner differs from a Fibonacci-graph neighbor;
- `margin_d<ℓ>.png`: winner margin, sequential palette;
- `gradient_d<ℓ>.txt`: a latitude × longitude binned majority-label table (6 × 12 bins) in the same `|x_06||x_02|…` style as the user's sketch, so the data can be read the way it was imagined;
- for B and C, one map per cell (or a cell-grid small-multiple).

**Stage 2, Item 5: Gate 1 — tournament (before training).** `nosp_partitioner_gradient --tournament DIR_A DIR_B DIR_C` reads the six `.nospgrad` files and writes `tournament.md` + `tournament.json`:
| column | meaning |
|---|---|
| net oracle gain (pooled, per ℓ) | `1 − C_oracle(variant, incl. overhead) / C_globalBest` |
| gross oracle gain | the same without overhead (diagnostic) |
| view-dependence index | share of cells whose winner ≠ the variant's own global-best slot |
| oracle switch rate | label changes per 100 frames along the 5 scripted paths (from the dataset's nearest poses) |
| runtime memory | Σ bucket memory over domains |
| flat share | share of cells whose oracle beats global best by < 0.5% |

Rules, computed, not judged:
1. A (variant, workload) pair is **NOTHING TO LEARN** if its net oracle gain is < 1% on every depth level. It is dropped from model training for that workload.
2. Per workload, the variant with the **lowest pooled net oracle gain** is dropped (the "omit the worst" rule). Ties → higher memory is dropped.
3. A variant dropped under both workloads is closed with its numbers recorded.
4. Workload narrowing: the workload whose best surviving variant has the higher pooled net gain is written as the **recommendation**. The narrowing decision is the user's (2026-10-06: "we later narrow"). Until the user decides, both workloads continue.
5. If every pair is NOTHING TO LEARN, the report states plainly that per-view structure switching has no value on the bunny under either workload; no model is trained, and the entry closes as a negative result.

**Stage 2, Item 6: Model 4 training.** Trunk = Model 1 ResMLP + Fourier lift (shared code); input = normalized 7-D pose ⊕ depth level; head = `C × n` logits.
- Loss: per-cell **expected cost** `Σ_v softmax(z)_v · cost_v / cost_oracle`, which tolerates near-ties (`design_intent.md` §1.2); optional cross-entropy auxiliary on the hard winner; weights from config, swept.
- Seeds 1337 / 2024 / 7; splits `interleaved`, `cap_holdout`, `distance_holdout` (holds out a whole depth level).
- Ablations, all reported: without the `depth_level` input; without look-offset poses; cost-weight ratios.
- `train_model4.py` refuses to start for a pair that Gate 1 marked NOTHING TO LEARN, unless `--force-train` is given and recorded in the manifest.

**Stage 2, Item 7: Export + runtime.** `export_model4_onnx.py` with contract validation and provenance stamping; `OnnxStructurePredictor`; `LookupStructurePredictor`; `StructureSwitchController` (infer when dirty; per-cell argmax; hysteresis per cell; switch = write the slot into `ActiveSlots`); `GradientSwitchIndex`; `nosp_runtime_replay --predictor gradient|gradient-lookup|gradient-oracle|global-best`.

**Stage 2, Item 8: Gate 2 — pick the best variant (after training).** For each surviving (variant, workload), on held-out poses and on the 5 scripted paths (slow-orbit, fast-orbit, jitter, revisit, teleport), report:
- realized cost of the predicted slots / `C_globalBest` (mean ± std over 3 seeds), per depth level and pooled;
- the same for the per-cell oracle, the lookup baseline, random, and the NOSP-oracle reference row;
- top-1 accuracy and "within-tie" accuracy;
- replay: per-frame cost including inference time (wall-clock, quarantined median, diagnostic), inferences, switches per second, memory.
Pick rule: the variant with the highest pooled held-out realized gain over global best (mean of 3 seeds) wins, per workload. If it does not beat the lookup baseline by ≥ 0.5%, the report says plainly that the model adds nothing over a lookup on the bunny.

### Stage 3: Verification, Parity & Benchmarking
CTest targets: `nosp_partitioner_bucket_tests`, `nosp_counted_frustum_query_tests`, `nosp_partitioner_gradient_labeler_tests`, `nosp_gradient_tournament_tests`, `nosp_structure_switch_controller_tests`, plus the smoke `nosp_partitioner_gradient_smoke`. Python: `test_gradient_schema.py`, `test_model4_structure_selector.py`.

| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| G | `test_counted_frustum_query.cpp :: bruteforce_parity_all_entrants` | every `Ok` slot, bunny, 6 levels × 16 directions × 3 look offsets: visible set == `BruteForceIndex::Query` (sorted compare), 100% |
| U | `... :: hand_count_fixture` | 8-object, 3-level hand-built tree, known frustum: exact nodeTests / objectTests |
| U | `... :: grid_mailbox` | an object spanning 4 cells is tested once per query |
| G | `... :: single_counter_enforced` | static check: no counter increments outside `TraversalKernel`, `CountedTree.cpp`, `GridDdaTraversal.cpp`, `CountedFrustumQuery.cpp` |
| U | `... :: ray_tmin_default_bit_identical` | existing `TraverseRay` / `TraverseCountedTree` callers: identical hits and counts with `tMin = 0` |
| G | `test_partitioner_bucket.cpp :: slot_table_frozen` | slot ↔ entrant id table equals the frozen list; `Uncounted` entries carry a reason and never get a slot |
| U | `... :: built_once` | building a bucket then labeling 64 poses performs exactly one build per entrant (build counter) |
| G | `test_partitioner_gradient_labeler.cpp :: whole_view_equals_structure_selector` | variant A, W_ray: per-slot costs bit-equal `StructureSelector::Evaluate` for the same rays (ties this entry to `per-view-structure-selection`) |
| G | `... :: separability_exhaustive` | per variant, small fixture (≤ 8 cells, n = 3): the sum of per-cell argmins == the minimum over all nᶜ joint assignments, both workloads |
| U | `... :: winner_argmin_ties` | winner == argmin; `tieMask` marks exactly the slots within 0.1% |
| D | `... :: thread_invariant` | 1 vs 8 threads → identical `.nospgrad` bytes |
| U | `... :: no_alloc_per_pose` | `NOSP_EXPECT_NO_ALLOC` around `LabelPose` after warm-up |
| N | `test_gradient_schema.py :: rejects_crc_and_unknown_entrant` | flipped byte / unknown entrant id → raises |
| U | `test_gradient_tournament.cpp :: rules_on_fixture` | hand-built 3 × 2 table: the NOTHING TO LEARN pairs, the dropped variant per workload, the recommendation and the all-fail negative path match expectations |
| U (py) | `test_model4_structure_selector.py :: shapes_and_mask` | logits `[B, C, n]`; non-`Ok` slots never selected; expected-cost loss equals the analytic value on a hand batch |
| G (py) | `... :: refuses_nothing_to_learn` | training refuses for a Gate-1-dropped pair unless `--force-train` (recorded) |
| D (py) | `... :: deterministic_training_and_export` | same seed → identical metrics (1e-6) and ONNX graph hash |
| N | `test_structure_switch_controller.cpp :: contract_validation` | wrong `C` or `n`, missing metadata, unbound model → refused with the tensor or key named; no fallback |
| U | `... :: hysteresis_no_flicker` | prediction oscillating every frame for 100 frames → 0 switches; a stable change → exactly 1 switch after 3 frames |
| U | `... :: switch_is_index_swap` | `NOSP_EXPECT_NO_ALLOC` around 10k `Update` calls including switches; bucket structure addresses stable |
| G | `... :: switch_index_parity` | `GradientSwitchIndex::Query` visible set == BruteForce for 256 frusta along the jitter + teleport paths |
| V | `nosp_partitioner_gradient --smoke` (CTest) | variant A, 2 levels × 16 directions × 16² rays, both workloads, exit 0 |
| I | `bunny_gradient_A` | full chain on 3 levels × 32 directions: `.nospgrad` → tournament (A only) → train 1 epoch → export → replay; provenance MATCH |
| E | `.ignore/benchmark_results/partitioner_gradient/REPORT.md` | commands; bucket table (slots, memory, uncounted reasons); gradient maps per level; Gate 1 tournament table with the computed drops; Gate 2 table (3 seeds × 3 splits, per level and pooled); ablations; replay table; the generalization row on the two contrasting meshes when available |

---

## 5. Definite Acceptance Criteria
- 100% BruteForce parity for every `Ok` slot, every variant and both workloads; variant A W_ray costs bit-equal `StructureSelector`.
- Separability holds exhaustively on every variant's fixture.
- `.nospgrad` byte-identical across thread counts; `NOSP_EXPECT_NO_ALLOC` passes for the labeler per-pose loop, the counted kernels, `Update` and `Query`.
- Gate 1 tournament table exists with the computed drops and the workload recommendation. If all pairs fail, the negative result is recorded and no training happens; that is a valid closing outcome.
- If trained: Gate 2 table on held-out poses and the 5 paths, 3 seeds, per level and pooled. The winning variant beats global best by ≥ 0.5% pooled realized cost; its result vs the lookup baseline is stated whichever way it falls. Jitter path: ≤ 1 switch per cell. Model 4 inference < 0.1 ms on CPU (M3 gate).
- 0 warnings under MSVC `/W4 /WX`; all tests above pass; `pipeline_e2e` passes on the closing commit.

## 6. Risks & Mitigations
- **Far shells may make W_cull trivial** (the whole bunny is inside the frustum, so every structure tests all objects). Mitigation: the flat share is reported per level; look-offset poses keep close shells informative; no claim is made from flat levels.
- **The bucket may have one dominant structure** (the view-dependence index ≈ 0). Gate 1 catches it before any training.
- **Grid cell size dominates grid cost.** Three labeled grid slots, as in `per-view-structure-selection`.
- **Layout overhead can exceed the gain** (B and C). It is charged to the layout by the same kernels, so the tournament sees it.
- **Upstream not landed** (`per-view-structure-selection`, `multi-distance-orbit-sampling`). Stage 1, Item 2 (frustum kernel) and Item 3 (layout interface) can start in parallel; labeling waits. Missing entrants are listed `unavailable: <entry>`, never substituted.

## 7. Verification Commands
```
cmake --build build --config Release --target nosp_partitioner_gradient nosp_counted_frustum_query_tests nosp_partitioner_bucket_tests nosp_partitioner_gradient_labeler_tests nosp_gradient_tournament_tests nosp_structure_switch_controller_tests
ctest --test-dir build -C Release -R "counted_frustum|partitioner_bucket|partitioner_gradient|gradient_tournament|structure_switch" --output-on-failure
build\bin\Release\nosp_partitioner_gradient.exe --variant whole-view   --workload both --out .ignore\benchmark_results\partitioner_gradient\A --radius-scales 0.4,0.6,1,2,4,8 --directions 1024 --rays 64
build\bin\Release\nosp_partitioner_gradient.exe --variant mesh-chunks  --workload both --out .ignore\benchmark_results\partitioner_gradient\B --chunks 2,3,4
build\bin\Release\nosp_partitioner_gradient.exe --variant frustum-cells --workload both --out .ignore\benchmark_results\partitioner_gradient\C --tiles 2,4 --slices 2,3,4
build\bin\Release\nosp_partitioner_gradient.exe --tournament .ignore\benchmark_results\partitioner_gradient\A .ignore\benchmark_results\partitioner_gradient\B .ignore\benchmark_results\partitioner_gradient\C
tools\training\.venv\Scripts\python tools\training\plot_partitioner_gradient.py .ignore\benchmark_results\partitioner_gradient\A
tools\training\.venv\Scripts\python tools\training\train_model4.py --config tools\training\configs\model4_structure_selector.yaml --dataset <surviving .nospgrad>
tools\training\.venv\Scripts\python -m pytest tools/training/tests/test_gradient_schema.py tools/training/tests/test_model4_structure_selector.py -q
build\bin\Release\nosp_runtime_replay.exe --predictor gradient --model assets\neural\nosp_model4_structure_<variant>_<workload>.onnx --path all
```
