# Implementation Plan: k-means Bucket Gate (decide per bucket, at scene start, whether Model D runs at all)

**Feature Name:** `kmeans-bucket-gate`
**Plan Status:** 🟠 Code written and audited by reading (2026-11-02); never compiled or run, by owner instruction. Next: `kmeans-bucket-gate-build`.
**Backlog entry:** `.ignore/todo/todo.md` → section **P. k-means bucket gate** (entry `kmeans-bucket-gate`); mirrored in `.ignore/todo/todo_spatial_splitting.md` → *k-means bucket gate (2026-11-02, mirror of `todo.md` §P)*
**Playground:** `playground/35_kmeans_bucket_gate/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one).
**Isolation (user, 2026-11-02):** this is a **separate, separately registered idea**. Idea 34 (`directional-scene-buckets`) **stays intact**: no file under `playground/34_directional_scene_buckets/` changes, and neither do its flow, gate, datasets or verdict. Idea 34's library and output files are **called and read, never edited**. The only file touched outside the new folder is one guarded `add_subdirectory` block in the root `CMakeLists.txt` (Stage 1, Item 1).

**Target Files (all new, all under `playground/35_kmeans_bucket_gate/`):**
- `cpp/CMakeLists.txt`: subproject. `kbg_core` static library linking `dsb_core`, tools `kbg_fit` and `kbg_bench`, CTest label `kbg`.
- `cpp/include/nosp/kbg/GateFeatures.hpp`, `cpp/src/GateFeatures.cpp`: 35-dim descriptor → 24-dim gate features, z-scoring.
- `cpp/include/nosp/kbg/KMeans.hpp`, `cpp/src/KMeans.cpp`: deterministic k-means++ / Lloyd.
- `cpp/include/nosp/kbg/ClusterLabels.hpp`, `cpp/src/ClusterLabels.cpp`: per-cluster measured statistics and tier assignment.
- `cpp/include/nosp/kbg/GateCalibration.hpp`, `cpp/src/GateCalibration.cpp`: leave-one-base-out grid search.
- `cpp/include/nosp/kbg/KbgFile.hpp`, `cpp/src/KbgFile.cpp`: `.nospkbg` v1 (fitted gate, CRC, provenance).
- `cpp/include/nosp/kbg/BucketGate.hpp`, `cpp/src/BucketGate.cpp`: the allocation-free runtime decision.
- `cpp/include/nosp/kbg/GatedSceneStart.hpp`, `cpp/src/GatedSceneStart.cpp`: scene start with the gate in front of the model.
- `cpp/include/nosp/kbg/KbgBucketRuntime.hpp`, `cpp/src/KbgBucketRuntime.cpp`: wrapper over `DsbBucketRuntime` that serves the static tree for skipped faces.
- `cpp/src/tools/kbg_fit.cpp`, `cpp/src/tools/kbg_bench.cpp`
- `cpp/tests/test_gate_features.cpp`, `test_kmeans.cpp`, `test_cluster_labels.cpp`, `test_gate_calibration.cpp`, `test_kbg_file.cpp`, `test_bucket_gate.cpp`, `test_gated_scene_start.cpp`, `test_kbg_bucket_runtime.cpp`
- `configs/gate.json` (calibration grid and fixed constants)
- `scripts/run_flow.py` (Pipeline declaration), `run_all.bat`, `README.md`
- **Outside the idea folder (one block):** root `CMakeLists.txt`, directly after the idea 34 block at line 5018: `option(NOSP_BUILD_PLAYGROUND_KBG ... ON)` plus `add_subdirectory(playground/35_kmeans_bucket_gate/cpp)`, guarded by `TARGET dsb_core`.

**Architectural References:** `architectural_solution.md` §3.1 (composite objective), §3.3 (dual model, here Model D is the model being gated), §3.4 (shared `Frustum::Intersects`, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima); `plan_directional_scene_buckets.md` §1.3 (definitions of `F(p)`, `P_L`, `P_E`, `T_static`), Stage 1 Items 4, 6, 8, 9, Stage 2 Items 9-11. No frozen contract is contradicted: the descriptor, candidate space, `.nospdsb` and ONNX contracts are consumed unchanged.

---

## 1. Problem Statement & Scope

### 1.1 Problem (user, 2026-11-02)
Idea 34 always runs Model D for all 6 buckets at scene start, then builds 6 trees. This variant asks: **before consulting the model, can k-means on the bucket's own descriptor decide whether the model should run for that bucket at all?**

**What the gate can actually save.** Model D runs in one batched call per scene and never per frame, so skipping inference alone probably saves little. The likely larger costs are the tree builds and the resident memory of 7 trees. This expectation is **unmeasured** because idea 34 has never run. The gate is therefore designed to skip the build where it can, and `kbg_bench` reports every timing so the expectation gets checked.

### 1.2 Decisions (user, 2026-11-02)
| # | Question | Decision |
|---|---|---|
| Q1 | What k-means clusters | **Bucket descriptors.** Offline, over the (scene, face) rows of idea 34's training dataset. At scene start each of the 6 buckets is assigned to its nearest centroid |
| Q2 | What a non-model bucket uses | **Tiered.** T0: reuse the static tree (no inference, no build). T1: build from the centroid's stored parameters (no inference). T2: run Model D |
| Q3 | Pass gate | **Cheaper, same quality.** Skip Model D on ≥ 30 % of held-out buckets, pooled ray cost ≤ 1 % worse than always running Model D, no held-out scene's ray or cull cost > 1 % worse than static SAH |
| Q4 | Registration | **Separate idea 35.** Idea 34 stays intact |

### 1.3 Definitions
All of `F(p)`, `P_L`, `P_E`, `T_static`, `C_ray`, `C_cull` and the entrants E0 / E2 are idea 34's, unchanged.
- **Bucket:** one (scene, face) pair, i.e. one row of `.nospdsb`. A scene has 6.
- **Base of a row:** the two digits after the first letter of the scene id (`S03` → 3, `V03_07` → 3). `dsb::BaseNumberOf` is **not** usable here: it concatenates all digits, so `V03_07` gives 307.
- **Gain of a row:** `g_i = 1 − winnerRay_i / staticRay_i`, measured on `P_L`.
- **Regret of a candidate on a row:** `r_i(c) = ray_i(c) / winnerRay_i − 1`.
- **Skip:** a bucket assigned T0 or T1. **Skip rate** = skipped buckets / total buckets.

### 1.4 Goals
1. A deterministic k-means gate fitted from measured training rows only, stored as `.nospkbg`.
2. A scene start that runs the gate on 6 descriptors, calls Model D only for T2 buckets (0 or 1 batched call), and builds trees only for T1 and T2.
3. A fair comparison on the held-out scenes against E0 and E2 on identical `P_E` rays and frusta, with oracle parity.
4. Two controls that show whether k-means earns its place: a single global decision (k = 1) and shuffled tiers.

### 1.5 Non-Goals
- No change to anything in idea 34, `_shared/`, other ideas or the engine.
- No new collection and no retraining. Idea 35 reuses idea 34's datasets and exported ONNX models.
- No per-frame decision and no inference after scene start.
- No k-means variant comparison. Lloyd with k-means++ fits this data: about 714 rows, numeric, Euclidean. Mini-batch solves a scale problem this data does not have. k-medoids (idea 26's choice) targets a non-Euclidean cost matrix, which this feature space is not.
- No forced-root parameters in T1 (§Stage 2, Item 3 explains why).
- No scripted-path bench. The paths live inside `dsb_bench`, and switching is unchanged because the wrapper delegates to `DsbBucketRuntime`. Tested in `kbg_bucket_runtime`, not benchmarked.
- No timing gate. Scene-start time is reported only.

---

## 2. Architectural Principles & Golden Rules
1. **Isolation.** New code lives under `playground/35_kmeans_bucket_gate/`, namespace `nosp::kbg`. It links `dsb_core` and calls it. If `dsb_core` lacks something, it is composed here, never patched there.
2. **Compose, don't patch.** `RunSceneStart` requires a batch of exactly 6 (`ValidateOutputShapes`), so `GatedSceneStart` composes the same steps instead. `DsbBucketRuntime` owns 6 trees by value, so the wrapper passes empty trees for T0 faces and redirects them to `StaticTree()`.
3. **Decode parity with E2.** A T2 bucket must get exactly what E2 gives it. The gated start reuses `dsb::detail::DecodeFaceParams`, `StaticParams` and `BuildWithGuardFallback` from `dsb_core`, re-declared as `test_dsb_scene_start.cpp` already does. Those helpers are non-inline and C++-mangled, so a signature change fails at link time.
4. **No held-out leakage.** `kbg_fit` opens `train.nospdsb` only and refuses a dataset containing `S08`, `S09` or `S10`. Only `kbg_bench` touches held-out scenes, and it never re-fits.
5. **Group-aware calibration.** Variants of one base scene are near-duplicates. Calibration holds out whole base scenes, never single rows.
6. **Fairness.** Every entrant uses the same triangles, the same `P_E` rays and frusta and the same `BuildConfig`.
7. **Oracle parity.** Every tree `kbg_bench` scores matches brute force on sampled rays and `BruteForceIndex::Query` on sampled frusta. A miss exits 5.
8. **Zero allocation at decision time.** `BucketGate::Decide` and `KbgBucketRuntime::Update` allocate nothing (`NOSP_EXPECT_NO_ALLOC`). Scene start may allocate.
9. **RAII.** The ONNX session stays in `OnnxRuntimeBridge`. Trees are owned by value by `DsbBucketRuntime`. No raw Raylib resource is created.
10. **Determinism.** Same inputs → same `.nospkbg` bytes at any thread count. Seeds use raw `mt19937_64` words, never `std::` distributions.
11. **Rule 9 (no fake data).** Every cluster statistic comes from measured `.nospdsb` costs. Every model number comes from the deployed ONNX inside `kbg_bench`. Missing inputs end `Incomplete`, never in a stand-in.

---

## 3. Already-Implemented / Baseline State (audited 2026-11-02, read-only)
| Piece | Where | Used how |
|---|---|---|
| `DsbRow`, `DsbDataset`, `LoadDsbDataset` | `playground/34_directional_scene_buckets/cpp/include/nosp/dsb/DsbDatasetFile.hpp` | training rows, costs, winner |
| `SearchFace` Stage A / B | `.../nosp/dsb/DsbCollect.hpp:93-146` | Stage A's 15 Sah candidates are on every row. Stage B's 57 depend on the row's Stage A best |
| `ComputeSceneDescriptor`, slice constants | `.../nosp/dsb/SceneDescriptor.hpp`; layout at `.../src/SceneDescriptor.cpp:18-20` | global 0..6, active face 7..23, reserved 24..28, one-hot 29..34 |
| `DirectionalTreeBuilder::Build` | `.../nosp/dsb/DirectionalTreeBuilder.hpp` | T1 and T2 trees |
| `RunSceneStart`, `SceneStartReport`, `detail::*` | `.../nosp/dsb/DsbSceneStart.hpp`, `.../src/DsbSceneStart.cpp:36-134,145-214` | E2 entrant is called directly; the gated path composes the same helpers |
| `DsbBucketRuntime` | `.../nosp/dsb/DsbBucketRuntime.hpp`, `.../src/DsbBucketRuntime.cpp:43-92` | wrapped. The constructor does not validate trees, and `MemoryBytes` counts an empty tree as 0 bytes |
| `ScoreFace`, `BuildFaceWorkloads`, `AssembleScene` | `.../nosp/dsb/DsbScorer.hpp`, `FaceWorkload.hpp`, `DsbScene.hpp` | scoring and workloads |
| Scene aggregate rule | `.../src/tools/dsb_bench.cpp:461-478` | per-pose weighted mean, reproduced so E0 / E2 match idea 34 exactly |
| Tiny Model D fixture | `.../cpp/tests/fixtures/dsb_model_tiny.onnx` | read by idea 35's tests, not copied |
| `SaveDsbDataset` | same header | writes synthetic fixtures in tests |
| `NoAllocTestHarness` | `tests/NoAllocTestHarness.{hpp,cpp}` | linked, not copied |
| `nosp::math::Crc32` | `include/nosp/math/Crc32.hpp` | `.nospkbg` footer |
| `_shared/pipeline.py`, `gate_spec.py`, `flow_common`, `predict_onnx` | `playground/_shared/` | flow engine, gate, provenance (called, not edited) |
| `KMeansCells` | `src/spatial/NeuralIndexDemoScene.hpp:221` | **not reused:** 3-D `Vector3` only, inside a demo header, no restarts |

**State of idea 34 (2026-11-02): BUILT, NOT RUN.** `build/bin/dsb_collect.exe` and `dsb_bench.exe` exist, but `playground/_output/34_directional_scene_buckets/` does not. Idea 35 can be built and unit-tested now. **Its flow cannot produce a result until idea 34's full run exists** (`directional-scene-buckets-run`).

**Nearest neighbours, not the same:** idea 29 `knn-confidence-gate` (per-pose kNN validity signal on one mesh, per-frame line), idea 32 `onion-knn-prototype-solver` (condensed pose prototypes, no fixed k), idea 26 (k-medoids over a path cost matrix).

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures

**Stage 1, Item 1: Build wiring (the only edit outside the idea folder).**
```cmake
option(NOSP_BUILD_PLAYGROUND_KBG "Build playground idea 35 (k-means bucket gate)" ON)
if(NOSP_BUILD_PLAYGROUND_KBG AND TARGET dsb_core AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/35_kmeans_bucket_gate/cpp/CMakeLists.txt")
    add_subdirectory(playground/35_kmeans_bucket_gate/cpp)
endif()
```
`cpp/CMakeLists.txt`: `add_library(kbg_core STATIC ...)` with explicit sources (no `GLOB`), `target_link_libraries(kbg_core PUBLIC dsb_core)`. Tools go to `${CMAKE_BINARY_DIR}/bin`, setting all three `RUNTIME_OUTPUT_DIRECTORY` variants as idea 34 does. `GatedSceneStart.cpp`, `kbg_bench` and `test_gated_scene_start.cpp` are built only when the `onnxruntime` target exists. Tests are registered with label `kbg`. MSVC `/W4 /WX` comes through `nosp_warnings`.

**Stage 1, Item 2: `GateFeatures.hpp`.**
```cpp
namespace nosp::kbg {
inline constexpr std::uint32_t kGateFeatureDims = 24;   // global 0..6 + active face 7..23
using GateFeatures = std::array<double, kGateFeatureDims>;
[[nodiscard]] GateFeatures ExtractFeatures(std::span<const float, dsb::kDescriptorV1Dims> descriptor) noexcept;
struct FeatureScaler {
    GateFeatures mean{};
    GateFeatures invStd{};   // 0 for a zero-variance dimension, which removes it from the distance
    void Apply(GateFeatures& f) const noexcept;
};
[[nodiscard]] FeatureScaler FitScaler(std::span<const GateFeatures> rows) noexcept;
}
```
The 5 reserved dims are always 0. The 6 one-hot dims are excluded on purpose: they would make clusters follow face identity, when the question is whether a bucket's geometry and depth profile looks low-gain from any direction (plan default D1).

**Stage 1, Item 3: `KMeans.hpp`.**
```cpp
struct KMeansConfig { std::uint32_t k = 8; std::uint32_t restarts = 8; std::uint32_t maxIterations = 100; std::uint64_t seed = 35; };
struct KMeansResult {
    std::vector<GateFeatures> centroids;
    std::vector<std::uint32_t> assignment;   // one per row
    double inertia = 0;
    std::uint32_t iterations = 0;
    std::uint32_t bestRestart = 0;
};
[[nodiscard]] bool FitKMeans(std::span<const GateFeatures> rows, const KMeansConfig& cfg, KMeansResult& out, std::string& err);
[[nodiscard]] std::uint32_t NearestCentroid(std::span<const GateFeatures> centroids, const GateFeatures& x, double& dist) noexcept;
```

**Stage 1, Item 4: `ClusterLabels.hpp`.**
```cpp
enum class Tier : std::uint8_t { ReuseStatic = 0, CentroidParams = 1, RunModel = 2 };
struct GateThresholds {
    double staticGainMax;        // T0: p90 gain of the cluster's rows must not exceed this
    double paramRegretMax;       // T1: p90 regret of the stored candidate must not exceed this
    double radiusQuantile;       // member-distance quantile that defines "inside the cluster"
    std::uint32_t minRows = 12;  // smaller clusters are T2
    std::uint32_t minBases = 2;  // a cluster built from one base scene is memorisation -> T2
};
struct ClusterRecord {
    std::uint32_t rows = 0, bases = 0;
    double radius = 0;
    Tier tier = Tier::RunModel;
    std::uint32_t candidateId = 1;   // T1's stored Stage A candidate; id 1 is the static baseline
    double gainMean = 0, gainP90 = 0, regretP90 = 0, cullRatioMean = 0;
};
[[nodiscard]] bool LabelClusters(std::span<const dsb::DsbRow* const> rows, std::span<const std::uint32_t> assignment,
                                 std::span<const double> memberDist, std::uint32_t k, const GateThresholds& th,
                                 std::vector<ClusterRecord>& out, std::string& err);
```

**Stage 1, Item 5: `GateCalibration.hpp`.**
```cpp
struct CalibrationGrid { std::vector<std::uint32_t> k; std::vector<double> staticGainMax, paramRegretMax, radiusQuantile; };
struct CalibrationConstraint { double pooledRegretMax = 0.0075; double worstFoldRegretMax = 0.01; };
struct CalibrationRow { std::uint32_t k; GateThresholds th; double skipRate, pooledRegret, worstFoldRegret; std::uint32_t t0, t1, t2; bool feasible; };
struct CalibrationResult { std::vector<CalibrationRow> rows; bool anyFeasible = false; CalibrationRow chosen{}; };
[[nodiscard]] bool Calibrate(std::span<const dsb::DsbRow> trainRows, const CalibrationGrid&, const CalibrationConstraint&,
                             const KMeansConfig&, CalibrationResult& out, std::string& err);
```

**Stage 1, Item 6: `KbgFile.hpp` (`.nospkbg` v1, little-endian).**
`char[8] "NOSPKBG\0" · u32 version 1 · u32 featureDims (24) · u32 k · u8[32] trainDatasetSha256 · u8[32] trainConfigHash · f64 mean[24] · f64 invStd[24] · k × { f64 centroid[24] · u32 rows · u32 bases · f64 radius · u8 tier · u32 candidateId · f64 gainMean · f64 gainP90 · f64 regretP90 · f64 cullRatioMean } · u32 crc32`. Load verifies magic, version, dims, CRC, and that every `candidateId` is a Sah id from Stage A. `SaveKbg` and `LoadKbg` return `bool` plus `err`, like `SaveDsbDataset`.

**Stage 1, Item 7: `BucketGate.hpp`.**
```cpp
struct GateDecision { Tier tier = Tier::RunModel; std::uint32_t cluster = 0; double distance = 0; bool outsideRadius = false; dsb::DirectionalBuildParams params{}; };
class BucketGate {
public:
    explicit BucketGate(KbgModel model);
    void Decide(std::span<const float, dsb::kDescriptorV1Dims> descriptor, GateDecision& out) const noexcept;   // zero alloc
};
```

**Stage 1, Item 8: `GatedSceneStart.hpp` and `KbgBucketRuntime.hpp`.**
```cpp
struct GatedStartReport {
    std::array<GateDecision, dsb::kFaceCount> decisions{};
    std::array<dsb::DirectionalBuildParams, dsb::kFaceCount> params{};
    std::uint32_t t0 = 0, t1 = 0, t2 = 0, onnxCalls = 0, treesBuilt = 0;
    std::uint32_t guardFallbacks = 0, nonFiniteFallbacks = 0;
    double staticBuildMs = 0, descriptorMs = 0, gateMs = 0, inferenceMs = 0, workloadMs = 0, buildMs = 0;
};
class KbgBucketRuntime {
public:
    KbgBucketRuntime(std::array<spatial::FlatBVH, dsb::kFaceCount>&& trees, std::array<bool, dsb::kFaceCount> usesStatic,
                     spatial::FlatBVH&& staticTree, Vector3 centre, dsb::DsbRuntimeConfig cfg = {});
    [[nodiscard]] const spatial::FlatBVH& Update(const Camera3D& cam) noexcept;           // zero alloc
    [[nodiscard]] const spatial::FlatBVH& ServedTree(std::uint8_t face) const noexcept;   // static for T0 faces
    [[nodiscard]] std::size_t MemoryBytes() const noexcept;                               // static + non-T0 trees only
};
[[nodiscard]] bool RunGatedSceneStart(const dsb::DsbScene& scene, const BucketGate& gate, neural::OnnxRuntimeBridge& model,
                                      const dsb::PoseSetConfig& faceRays, std::optional<KbgBucketRuntime>& out,
                                      GatedStartReport& report, std::string& err);
```

### Stage 2: Core Algorithm & Implementation

**Stage 2, Item 1: Row selection and features.** Load `train.nospdsb`. Drop rows whose id ends in `@E` (they hold `P_E` rows for Gate 0, with only 2 searched entries). Refuse any row with id `S08`, `S09` or `S10`. Extract 24 features. Scalers are fitted on the rows being clustered, so each calibration fold fits its own.

**Stage 2, Item 2: k-means.** Lloyd with k-means++ seeding, in `double`.
- Seeding: first centre from `rng() % n`, then each next centre by D² sampling using raw 64-bit words mapped as `(w >> 11) * 2^-53`.
- Iteration: assign every row (ties → lowest centroid id), recompute means, stop when no assignment changes or at `maxIterations`.
- Empty cluster: re-seed it with the row farthest from its centroid (ties → lowest row index).
- Restarts: `restarts` runs, seeds `seed + r`. Lowest inertia wins, ties → lowest `r`.
- `k > n` is refused. `k = 1` is valid and is the control arm.

**Stage 2, Item 3: Labelling a cluster (`LabelClusters`).** For the rows of cluster j:
1. `radius` = the `radiusQuantile` quantile of member distances (`method = lower`).
2. `gainMean`, `gainP90` of `g_i`.
3. **T1's candidate:** among the **15 Stage A Sah candidates only**, pick the lowest mean `ray_i(c) / staticRay_i` (ties → lowest id). A candidate refused on any member is ineligible. Forced-root candidates are excluded because Stage B runs only at each row's own best (alpha, leaf), so a forced candidate has measured costs on only some rows. Scoring it on those rows alone would be selection on missing data. The price is that T1 cannot express a forced root. Buckets that need one should show high regret and fall to T2.
4. `regretP90` of that candidate, `cullRatioMean` = mean `cull_i(c) / staticCull_i`.
5. Tier, in this order:
   - `rows < minRows` or `bases < minBases` → T2.
   - `gainP90 ≤ staticGainMax` → **T0**. `candidateId` = 1.
   - `regretP90 ≤ paramRegretMax` and `cullRatioMean ≤ 1.01` → **T1**.
   - Otherwise → T2.

**Stage 2, Item 4: Calibration (`Calibrate`).** Leave-one-base-out over the 7 bases. For each grid setting and each fold:
1. Fit scaler, k-means and labels on the other 6 bases.
2. Apply the gate to the held base's rows, with the Item 5 rule.
3. Regret per skipped row: T0 uses `staticRay_i / winnerRay_i − 1`, T1 uses `ray_i(c) / winnerRay_i − 1`.

T2 rows contribute **no regret**, because a Model D cost is not measured for every row in the dataset and the deployed model has seen these rows. Regret is measured against the row's **winner**, which is at or below what Model D achieves on `P_L`, so the bound is conservative against the gate's 1 % limit.

Feasible = pooled regret (ratio of sums over skipped rows, all folds) ≤ 0.75 % and worst-fold regret ≤ 1 %. The tighter 0.75 % leaves margin for the move from `P_L` to `P_E`. The chosen setting has the highest skip rate among feasible ones; ties → smaller k, then lower `staticGainMax`, then lower `paramRegretMax`, then lower `radiusQuantile`.

Default grid (`configs/gate.json`, plan default D2): `k ∈ {4, 8, 12, 16, 24, 32}`, `staticGainMax ∈ {0.005, 0.01, 0.02}`, `paramRegretMax ∈ {0.005, 0.01, 0.02}`, `radiusQuantile ∈ {0.90, 0.95, 1.00}`. That is 162 settings × 7 folds × 8 restarts on at most 612 rows.

If nothing is feasible, `kbg_fit` still writes a `.nospkbg` with every cluster T2. The gate then skips nothing and the idea FAILs on skip rate. That is a measured result, not an error.

The final gate refits on all train rows with the chosen setting. The k = 1 control uses the same procedure with the grid restricted to `k = 1`.

**Stage 2, Item 5: Decision (`BucketGate::Decide`).** Extract and scale features, then find the nearest centroid by brute force over k ≤ 32. If `distance > radius` → T2 with `outsideRadius = true`, so an unseen geometry such as the dragon (S08) defaults to asking the model. Otherwise use the cluster's tier. T0 sets the static params; T1 sets `FromCandidateIndex(candidateId)`.

**Stage 2, Item 6: Gated scene start (`RunGatedSceneStart`).**
1. Build `T_static` (`BuildDefaultSAH`, as `RunSceneStart` does).
2. Compute 6 descriptors. This cost is paid whatever the gate decides, and it is reported as the gate's overhead.
3. `Decide` for each face.
4. If t2 > 0: **one** ONNX call `[t2, 35]` over the T2 rows in face order. If t2 = 0: no call. Validate shapes against `{t2, width}` locally, because `detail::ValidateOutputShapes` requires 6. Decode with `detail::DecodeFaceParams`; a refused decode uses `detail::StaticParams`, as E2 does.
5. If t1 + t2 > 0: `BuildFaceWorkloads`, then build the T1 and T2 trees through `detail::BuildWithGuardFallback`. T0 faces get a default-constructed empty tree.
6. Construct `KbgBucketRuntime`. All timings use `steady_clock`.

**Stage 2, Item 7: Runtime (`KbgBucketRuntime`).** It holds a `DsbBucketRuntime` by value. `Update` calls the inner `Update`, then returns `inner.StaticTree()` if `usesStatic[inner.ActiveFace()]`, else the returned tree. Hysteresis, margin flip and telemetry are therefore exactly idea 34's, with no re-implementation. `MemoryBytes` delegates, since an empty tree counts 0 bytes.

**Stage 2, Item 8: Fit tool (`kbg_fit`).** `kbg_fit --train train.nospdsb --config configs/gate.json --out gate.nospkbg --out-control gate_k1.nospkbg --report calibration.csv [--threads T]`. Writes the full grid table and per-cluster records (CSV + JSON). Refuses held-out ids. Parallel over grid settings, written in fixed grid order. Exit 0 also covers the nothing-feasible case; `any_feasible` in the JSON records it.

**Stage 2, Item 9: Bench (`kbg_bench`), `P_E` workloads, all scenes.**
| Id | Entrant | Built from | Role |
|---|---|---|---|
| E0 | static SAH | `BuildDefaultSAH` | baseline |
| E2_s0..2 | always run Model D | `dsb::RunSceneStart`, each exported ONNX | baseline |
| G_s0..2 | **k-means gate** | `RunGatedSceneStart`, `gate.nospkbg` | gated |
| C1_s0..2 | single global decision | `RunGatedSceneStart`, `gate_k1.nospkbg` | control, reported |
| C2_s0..2 | shuffled tiers | G's tier counts for that scene, assigned to faces by a fixed seed | control, reported |

The scene aggregate is the per-pose weighted mean, as in `dsb_bench.cpp:461-478`. Per (scene, entrant): `C_ray`, `C_cull`, per-face rows, tiers, ONNX calls, trees built, memory, timings, parity. ONNX calls after scene start are counted and must be 0. Outputs: `bench.csv`, `bench.json`, `bench.md`. The tool never reads a held-out dataset to fit anything.

### Stage 3: Verification, Parity & Benchmarking

**Stage 3, Item 1: C++ unit tests (`cpp/tests/`, CTest label `kbg`).**
- `kbg_gate_features`:
  - feature indices pinned against a hand-built descriptor (reserved and one-hot never appear)
  - `dsb::ComputeSceneDescriptor` reserved slots really are 0 on a small scene
  - a zero-variance dimension contributes 0 distance
- `kbg_kmeans`:
  - 3 well-separated blobs are recovered exactly
  - same seed gives identical bytes
  - inertia never rises across iterations
  - an empty cluster is repaired
  - `k = 1` gives the mean
  - `k > n` is refused
  - ties go to the lowest centroid id
  - **against a known result:** on a small fixture, inertia equals the exhaustive best partition
- `kbg_cluster_labels` (synthetic rows through `SaveDsbDataset`):
  - low-gain cluster → T0
  - tight-regret cluster → T1 with the hand-computed candidate
  - high-regret cluster → T2
  - `minRows` and `minBases` force T2
  - forced-root candidates are never chosen
  - a Stage A candidate refused on one member is ineligible
  - cull-ratio limit forces T2
- `kbg_gate_calibration`:
  - base parser: `S03` → 3, `V03_07` → 3
  - no fold fits on its own held base (checked through an instrumented row list)
  - nothing feasible → `anyFeasible = false` and an all-T2 gate
  - chosen row is the highest feasible skip rate
  - a tie takes the smaller k
  - identical output at 1 and 4 threads
- `kbg_file`:
  - round trip
  - CRC, version, dims and non-Sah candidate are refused
  - byte-identical re-save
- `kbg_bucket_gate`:
  - outside radius → T2
  - each tier returned for a constructed gate
  - `NOSP_EXPECT_NO_ALLOC` over 10,000 `Decide` calls
- `kbg_gated_scene_start` (uses the idea 34 tiny ONNX fixture; exit 77 if absent, matching idea 34):
  - **all-T2 gate gives the same params and tree bytes as `dsb::RunSceneStart`** (E2 parity)
  - **a sub-batch `[B, 35]` decodes to the same params as those rows of the full `[6, 35]` batch**
  - all-T0 gate gives 0 ONNX calls, 0 trees built, and no workload built
  - mixed gate gives the right counts
  - guard-refusal path is counted
- `kbg_bucket_runtime`:
  - T0 faces are served by the static tree, others by their own tree
  - hysteresis sequence equals a bare `DsbBucketRuntime`
  - `MemoryBytes` equals hand sum
  - `NOSP_EXPECT_NO_ALLOC` over 10,000 `Update` calls
  - **oracle parity:** closest hit vs brute force and culled set vs `BruteForceIndex` for a mixed tier set

**Stage 3, Item 2: Playground flow (`scripts/run_flow.py`, rules 2-10).** Stages:

`build_check` → `inputs_check` → `fit` → `bench` → `summary` (the one deciding stage, `ctx.decide_gate(GATE_SPEC.evaluate(rows, expected=...))`).

- `inputs_check` reads idea 34's output directory for the same mode (read-only): `02_collect_train_variants/train.nospdsb`, `03_collect_benchmark/{benchmark,heldout}.nospdsb`, `06_export/model_d_seed*.onnx`, `07_bench/bench/bench.csv`.
  - Any missing file → `Incomplete` naming `directional-scene-buckets-run`.
  - Idea 34 ended at Gate 0 (no ONNX exists) → `Incomplete` "no model to gate". There is no gate decision to make, so this is not a FAIL.
- **Stale-input guard:** the sha256 of those inputs goes into `Params`, so a re-run of idea 34 invalidates the resume state.
- **Cross-check in `summary`:** E0 and E2 per scene must equal idea 34's `bench.csv` (relative difference ≤ 1e-9). A mismatch is `StepFailed`, because the comparison would no longer be against the real idea 34.
- Quick mode reads idea 34's `quick/` outputs and runs a reduced grid (`k ∈ {2, 4}`, one threshold of each). Smoke test, never a verdict.
- `run_all.bat` calls `check_integrity.bat --static --write-verdict` first and propagates 0 / 1 / 3 / 4, built on idea 34's `goto` launcher pattern.
- `--full` copies evidence to `.ignore/benchmark_results/kmeans_bucket_gate/`.

**Stage 3, Item 3: The gate (declared before results, rule 4).**
- Free text: *"PASS when, on the held-out scenes S08, S09 and S10, the k-means gate (G, the mean over the three Model D seeds) avoids running Model D on at least 30 % of the 18 held-out buckets, its mean composite ray cost pooled over the three scenes is no more than 1 % worse than always running Model D (E2, same seeds), and on every held-out scene G's mean composite ray cost and mean culling cost are each no more than 1 % worse than static SAH (E0)."*
- `GateSpec`: `quantifier="every"`, `unit="held-out scene"`, `quantifier_phrase="on every held-out scene"`, `min_units=3`, `model_scored=True`, `baseline_nested=True` (an all-T2 gate is exactly E2), baseline named as E2 and E0.
- Criteria, repeated on every row like idea 34's pooled figure: `pooled_skip_rate >= 0.30`, `pooled_ray_worse_vs_e2 <= 0.01`, `ray_worse_vs_e0 <= 0.01`, `cull_worse_vs_e0 <= 0.01`.
- With 18 buckets, 30 % means at least **6** skipped buckets.
- Pooling is the ratio of sums, as in idea 34.

**Reported, not gated:**
- tier counts per scene and face, `outsideRadius` count (especially S08)
- ONNX calls and trees built vs 1 and 6
- memory vs 7 trees
- scene-start breakdown vs E2 (does the gate save real time?)
- G vs E2 and G vs E0 on train scenes S01-S07
- per-tier cost: on T0 and T1 buckets, what E2 would have achieved
- the k sweep from calibration

**Mandatory REVIEW notes on the verdict:**
- **Trivial pass:** if E2's pooled held-out ray reduction vs E0 is < 1 %, *"PASS is trivial: Model D has almost no gain to lose, so skipping it costs nothing."* The gate can pass this way, and the note stops that being read as k-means adding value.
- **k-means adds nothing:** if C1 meets the same gate within 0.25 % pooled ray cost of G, *"a single global decision does as well; clustering adds nothing."*
- **Placement adds nothing:** if C2 meets the gate, *"shuffled tiers do as well."*
- **Small sample:** always, *"18 buckets from 3 scenes; one bucket moves the skip rate by 5.6 percentage points."*

**Stage 3, Item 4: Audit and build checks.**
- `/W4 /WX` clean under MSVC in the canonical `build/`.
- `check_integrity.bat --static` OK for idea 35.
- `check_integrity.bat` output unchanged for every other idea, diffed before and after. This is the isolation proof.
- `git status` shows changes only under `playground/35_kmeans_bucket_gate/`, the one root `CMakeLists.txt` block, and `.ignore/`.
- Every other idea's binaries unchanged after rebuild (rule 10 treats them as verdict inputs).

---

## 5. Definite Acceptance Criteria
1. **Build:** `kbg_core`, 2 tools and 8 CTest suites build warning-free (MSVC `/W4 /WX`). All `kbg` tests pass. `NOSP_EXPECT_NO_ALLOC` holds for `Decide` and `KbgBucketRuntime::Update`.
2. **Decision latency:** `BucketGate::Decide` p99 < 0.1 ms at k = 32, measured in `kbg_bench` (reported in its timing output).
3. **E2 parity:** an all-T2 gate reproduces `dsb::RunSceneStart` params and tree bytes exactly; E0 and E2 in `kbg_bench` match idea 34's `bench.csv` within 1e-9 relative.
4. **Correctness:** 100 % oracle parity (closest hit on sampled rays; culled set vs `BruteForceIndex`) for every tree `kbg_bench` scores, on all 10 scenes.
5. **Isolation:** no file changed under `playground/34_directional_scene_buckets/`, `src/`, `include/nosp/`, `tools/training/`, `tests/`, `playground/_shared/` or any other idea folder. The root `CMakeLists.txt` diff is the guarded block only. Every other idea's integrity line is unchanged.
6. **No leakage:** `kbg_fit` refuses a dataset with `S08` / `S09` / `S10`; calibration folds never fit on their held base (tested).
7. **Runtime:** at most 1 ONNX call per scene start and 0 after it (counted). Per-frame `Update` is O(1) and allocation-free.
8. **Decision:** the flow reaches a measured PASS or FAIL at the declared gate with `check_integrity` OK, or an honest INCOMPLETE naming the missing idea 34 run.
9. **Evidence location:** every cited number lives under `.ignore/benchmark_results/kmeans_bucket_gate/` (summary, bench CSV, calibration CSV, cluster table, copied from `playground/_output/35_kmeans_bucket_gate/full/`), never under `build/`.

## 6. Open Decisions (plan defaults used until the owner decides)
- **D1** Features exclude the one-hot, so clusters can generalise across faces. Excluding them could lose a real face effect; the per-face report would show it.
- **D2** Calibration grid and the 0.75 % / 1 % feasibility limits.
- **D3** `minRows = 12`, `minBases = 2`, T1 cull limit 1.01.
- **D4** T1 is limited to Stage A candidates (no forced roots), so idea 34's dataset can be reused without new collection.
- **D5** Idea 34 ending at Gate 0 makes idea 35 INCOMPLETE rather than FAIL.
- **D6** Whether to add idea 35's row to the `playground/README.md` index. This is a doc-only edit outside the idea folder, and idea 34 has no row either, so the plan leaves it for the owner.

## 7. Known Risks
- **Depends on an unrun idea.** If idea 34 shows little gain, this gate can only return a trivial PASS or an INCOMPLETE. The first REVIEW note exists for this case.
- **Small held-out sample.** 18 buckets, and all 6 faces of one scene share the same 7 global features, so they are not independent samples.
- **Cross-scene generalisation.** Training has 7 base scenes. S08 is unseen geometry and may land outside every radius, which safely means T2 but lowers the skip rate. The 30 % gate may fail for this reason even if the gate is sound; the per-scene report would show it.
- **Clusters may mirror scene identity**, because global features are identical across a scene's faces. `minBases` and leave-one-base-out calibration both counter this.
- **The saving may be small.** The descriptors and `T_static` are paid in every case, and T1 still builds. If the timings show little real saving, that is a finding even under a PASS.
