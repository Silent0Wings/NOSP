# Implementation Plan: Directional Scene Buckets (NOSP runs once at scene start, 6 world-direction trees, no per-frame inference)

**Feature Name:** `directional-scene-buckets`
**Plan Status:** 🟠 Built, not run (implemented and unit-tested 2026-10-30, batch 50, commit `ff771c1`; no collection, training or flow run exists). See `playground/34_directional_scene_buckets/README.md` for build-time deviations from this text and `todo.md` §O `dsb-cull-workload-whole-scene-frusta` for the culling-view change (owner decision 2026-11-02, supersedes the "their frusta" wording in §1.3: `C_cull` uses a narrower panned view of each pose). The `dsb_scene_start` tool in the target list was dropped: `dsb_bench` exercises `RunSceneStart`.
**Backlog entry:** `.ignore/todo/todo.md` → section **O. Directional scene buckets** (entry `directional-scene-buckets`); mirrored in `.ignore/todo/todo_spatial_splitting.md` → *Directional scene buckets (2026-10-30, mirror of `todo.md` §O)*
**Playground:** `playground/34_directional_scene_buckets/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Isolation (user, 2026-10-30):** this is a **separate idea**. Every other idea, module, flow and verdict stays **unchanged**. All new code (C++ and Python) lives inside the idea folder. Existing engine code is **called, never edited**. The only file touched outside the idea folder is one guarded `add_subdirectory` line in the root `CMakeLists.txt` (Stage 1, Item 1).
**Relation to the existing runtime line:** the per-frame runtime inference line (`runtime-inference-replay-runner`, `DynamicPartitionController`, `NOSPNeuralIndex`, the cache / gate / kNN ideas 28–32) **keeps developing in parallel** (user, 2026-10-30). This plan does not freeze, edit or gate it.

**Target Files (all new, all under `playground/34_directional_scene_buckets/`):**
- `cpp/CMakeLists.txt`: subproject. `dsb_core` static library linking `nosp_core`, plus tools `dsb_collect`, `dsb_bench`, `dsb_scene_start` and CTest suites `dsb_*`, all output to `build/bin`.
- `cpp/include/dsb/DsbScene.hpp`, `cpp/src/DsbScene.cpp`: scene spec, assembly, triangle budget, scene hash.
- `cpp/include/dsb/FaceWorkload.hpp`, `cpp/src/FaceWorkload.cpp`: 6-face direction regions, per-face orbit poses, ray grids and frusta.
- `cpp/include/dsb/DirectionalBuildParams.hpp`, `cpp/src/DirectionalBuildParams.cpp`: the parameter vector the model predicts, class encode/decode.
- `cpp/include/dsb/DirectionalTreeBuilder.hpp`, `cpp/src/DirectionalTreeBuilder.cpp`: forced root plus path-weighted children, stitched into one `FlatBVH`.
- `cpp/include/dsb/SceneDescriptor.hpp`, `cpp/src/SceneDescriptor.cpp`: fixed-length descriptor v1 (global + per-face).
- `cpp/include/dsb/DsbScorer.hpp`, `cpp/src/DsbScorer.cpp`: ray composite plus counted culling over one face workload.
- `cpp/include/dsb/DsbDatasetFile.hpp`, `cpp/src/DsbDatasetFile.cpp`: `.nospdsb` dataset (CRC, provenance).
- `cpp/include/dsb/DsbSceneStart.hpp`, `cpp/src/DsbSceneStart.cpp`: one-shot ONNX inference plus the 6 builds at scene load.
- `cpp/include/dsb/DsbBucketRuntime.hpp`, `cpp/src/DsbBucketRuntime.cpp`: face lookup, K = 3 hysteresis, index-swap flip, zero allocation.
- `cpp/tools/DsbCollectMain.cpp`, `cpp/tools/DsbBenchMain.cpp`, `cpp/tools/DsbSceneStartMain.cpp`
- `cpp/tests/test_dsb_scene.cpp`, `test_face_workload.cpp`, `test_directional_build_params.cpp`, `test_directional_tree_builder.cpp`, `test_scene_descriptor.cpp`, `test_dsb_scorer.cpp`, `test_dsb_dataset_file.cpp`, `test_dsb_bucket_runtime.cpp`, `test_dsb_scene_start.cpp`
- `configs/scenes.json` (the 10 benchmark scenes), `configs/variants.json` (procedural training variants), `configs/flow.json`
- `scripts/run_flow.py` (Pipeline declaration), `scripts/model/dsb_model.py`, `scripts/model/train_dsb.py`, `scripts/model/export_dsb_onnx.py`, `scripts/model/read_nospdsb.py`, `scripts/model/tests/test_dsb_model.py`
- `run_all.bat`, `README.md`
- **Outside the idea folder (one line):** root `CMakeLists.txt` gets `option(NOSP_BUILD_PLAYGROUND_DSB ... ON)` plus `add_subdirectory(playground/34_directional_scene_buckets/cpp)`.

**Architectural References:** `architectural_solution.md` §3.1 (orbit sampling, ray-grid cost, composite objective), §3.2 (plane split, centroid classification), §3.3 (pose → split interface; here: scene + direction → build parameters), §3.4 (shared `Frustum::Intersects`, `BruteForceIndex` oracle), §3.5 (shared frustum extraction); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (view-aligned root planes measured NOT better: a risk this plan's Gate 0 tests directly), §2 (Fibonacci + relaxation sampling).

---

## 1. Problem Statement & Scope

### 1.1 Problem (user, 2026-10-30)
Resolving neural inference **at runtime, per frame**, fails often (cadence, cache misses, stale predictions, gate tuning; see the runtime replay, radius-map and kNN findings). The redirection:

- **Normal render:** one static spatial partition (binned-SAH BVH) for the whole scene, used for every camera.
- **New system:** collect → train across scenes. When a scene **starts**, NOSP runs **once**. It builds **6 spatial-partition buckets**, each optimized for one **global world view direction** (the 6 cube faces). At runtime the camera's direction region picks the bucket by an index swap. There is **no inference after scene start**.
- **Evaluation:** 10 fixed scenes, compared on identical views.

### 1.2 Decisions (user, 2026-10-30)
| # | Question | Decision |
|---|---|---|
| Q1 | What the model outputs at scene start | **Per-direction build parameters**: `Model(scene descriptor, face k) → DirectionalBuildParams`, run for the 6 faces, then the 6 trees are built |
| Q2 | Number and layout of directions | **6 cube faces** (±X, ±Y, ±Z) |
| Q3 | The 10 scenes | **Mixed meshes + instance layouts**: 7 train, 3 held-out (§1.4) |
| Q4 | Existing per-frame runtime path | **Keep developing in parallel**: untouched by this plan |
| Q5 | Workload each face's tree is optimized for | **Cone of perspective cameras**: every orbit pose whose direction falls in that face's region, at 3 radii, using their M × M ray grids |
| Q6 | Primary metric | **Counted cost + culling**: composite `Ct·boxTests + Ci·triTests` on identical ray grids **and** counted frustum culling (`nodeTests + objectTests`). Wall-clock is reported, never gated |
| Q7 | Runtime switching | **The `BucketPartitionCache` rule**: cube-face lookup, K = 3 frame hysteresis, flip = index swap. Under isolation, the rule is **re-implemented** in `DsbBucketRuntime` because the class cannot be edited to accept prebuilt trees (§3, principle 2) |
| Q8 | Pass gate | **≥ 5 % mean improvement over static SAH on the held-out scenes, and no held-out scene worse than static by > 1 %** |
| Q9 | Training data volume | **Procedural variants**: the 10 named scenes are the benchmark only. Training uses ~120 procedural variants of the 7 train scenes (new layout seeds, random rotation, scale), each fully re-collected. The 3 held-out scenes are never seen |
| Q10 | Where the new code lives | **Playground-only**: C++ and Python inside `playground/34_directional_scene_buckets/`, with a CMake subproject. One `add_subdirectory` line outside |

### 1.3 Definitions
- **Look centre** `c`: the scene AABB centre. **Orbit radius** `r₀`: the `OrbitRig` auto-fit for the scene bounds (the R1 rule, `camera_viewpoint_sampling.md` §7).
- **Face of a camera** `F(p)`: for `u = normalize(p − c)`, the axis with the largest `|u_i|` (ties → lower axis index) and its sign. This gives 6 faces in the order `+X, −X, +Y, −Y, +Z, −Z` (ids 0..5). Rays of a face-k camera travel roughly along `−axis_k`. This is the same convention as `BucketPartitionCache::Lookup` (direction from the look centre to the camera).
- **Face workload** `W_k(scene, set)`: the poses of a pose set with `F(p) = k`, their M × M ray grids (`ViewpointMetricProfiler::GenerateRayGrid`) and their frusta (shared extraction).
  - **Label set** `P_L`: 256 relaxed Fibonacci directions × 3 radii {0.8, 1.0, 1.25}·r₀ = 768 poses, M = 32, seed 1001.
  - **Evaluation set** `P_E`: 1,024 directions × 3 radii = 3,072 poses, M = 64, **seed 2002** (disjoint from `P_L`).
- **Static baseline** `T_static`: `SplitConstrainedBuilder::BuildDefaultSAH` (leaf 4, 16 bins, default costs), one tree per scene, used for every face. This is "the normal spatial partitioning render".
- **Bucket set** `{T_0..T_5}`: one tree per face. A pose is served by `T_{F(p)}` (static pose sets) or by the runtime's active tree (scripted paths, with hysteresis).
- **Cost of a tree on a workload:** `C_ray(T, W) = mean over poses of CompositeTraversalCost(TraceRaySet(T, tris, rays_pose))`, and `C_cull(T, W) = mean over poses of (nodeTests + objectTests)` from `QueryCountedTree` with the pose frustum.

### 1.4 The 10 benchmark scenes (`configs/scenes.json`; triangle counts measured from the asset files on 2026-10-30)
Triangle budget per scene: **≤ 262,144** (the assembler refuses more). `SceneDistribution` comes from `nosp::benchmark::SceneGenerator`. A single-mesh scene is one instance with the identity transform.

| Id | Split | Mesh(es) × instances | Layout | Triangles | What it tests |
|---|---|---|---|---:|---|
| S01 | train | bunny × 1 | single | 4,968 | canonical asset |
| S02 | train | bunny × 40 | GAUSSIAN_CLUSTER | 198,720 | clustered instances |
| S03 | train | curved_torus × 256 | UNIFORM_BOX | 196,608 | flat scatter |
| S04 | train | ellipsoid_cluster × 256 | DIAGONAL_BAND | 184,320 | oblique structure |
| S05 | train | high_depth_complexity × 512 | TOWER_STACK | 98,304 | vertical depth stacking |
| S06 | train | elongated_diagonal × 512 | UNIFORM_BOX | 133,120 | thin oriented parts |
| S07 | train | bunny × 20 + curved_torus × 128 | GAUSSIAN_CLUSTER | 197,664 | mixed meshes |
| S08 | **held-out** | dragon_res2 × 1 | single | 202,520 | **unseen geometry** (no dragon in training) |
| S09 | **held-out** | ellipsoid_cluster × 128 + high_depth_complexity × 256 | DIAGONAL_BAND (new seed) | 141,312 | unseen composition |
| S10 | **held-out** | bunny × 32 | TOWER_STACK (new seed) | 158,976 | unseen mesh-layout pairing |

`dragon_res1` (871,414 triangles) exceeds the budget and is not used. Held-out seeds are disjoint from every training-variant seed range (§Stage 2, Item 6).

### 1.5 Goals
1. A deterministic, measured dataset: for every (training variant, face), the **full cost vector** of the candidate parameter set, the winner, and the static baseline (`.nospdsb`).
2. **Model D** (directional build-parameter predictor): trained on the variants, exported to ONNX, run **once per scene start** (one batched call for the 6 faces).
3. A runtime that builds the 6 trees at scene start and then switches them with **zero inference and zero allocation per frame**.
4. A fair comparison on the 10 scenes of static SAH, direct-optimized buckets, model-built buckets and a fixed-parameter directional heuristic, on identical rays and frusta, with oracle parity.

### 1.6 Non-Goals
- No change to any existing module, idea, flow, verdict, `_shared/` file or backlog entry other than the new section. (Editing `_shared/` would change `shared_sha256` and make every other idea's verdict stale.)
- No per-frame inference, no runtime retraining, no blending between trees.
- No claim that the coordinate search finds the global optimum of the parameter space (§Stage 2, Item 5). The "direct-optimized" entrant is the best **found** candidate.
- No dynamic scenes: the trees are built for the static geometry at scene start.
- No timing gate. Scene-start time and per-frame query time are reported, under the hardware preflight when measured.

---

## 2. Architectural Principles & Golden Rules
1. **Isolation.** All new code lives under `playground/34_directional_scene_buckets/`, namespace `nosp::dsb`. Engine headers are included and called (`TraversalKernel`, `SplitConstrainedBuilder`, `PathWeightedBuilder`, `MeshSplitter`, `OrbitRig`, `ViewpointMetricProfiler`, `CountedFrustumQuery`, `SceneGenerator`, `MeshAsset`, `OnnxRuntimeBridge`, `NoAllocTestHarness`). None of them is modified. If an engine function is missing, the plan composes it inside the idea folder and never patches the engine.
2. **Compose, don't patch.** A forced root plus path-weighted children is built by splitting the triangles (MeshSplitter rule) and calling `PathWeightedBuilder::Build` per child, then stitching (Stage 2, Item 3). Bucket switching re-implements the `BucketPartitionCache` hysteresis rule in `DsbBucketRuntime` instead of adding a prebuilt-tree factory to the existing class.
3. **One counter per workload.** Ray costs come from `TraceRaySet` + `CompositeTraversalCost`. Culling costs come from `QueryCountedTree`. The scorer never counts anything itself.
4. **Fairness.** Every entrant is scored on the same triangles, the same `P_E` rays and frusta, and the same `BuildConfig` costs. The static tree and the bucket trees share leaf costs and bin counts, except where the parameter vector deliberately varies leaf size.
5. **Oracle parity.** For every tree: the closest hit per ray equals the `BruteForce` closest hit (sampled rays), and the culled visible set equals `BruteForceIndex::Query`. A structure choice changes cost, never correctness.
6. **Zero allocation per frame.** `DsbBucketRuntime::Update` and the per-frame query allocate nothing (checked with `NOSP_EXPECT_NO_ALLOC`). Scene start may allocate.
7. **RAII.** The ONNX session lives in `OnnxRuntimeBridge` (existing RAII). Trees are owned by value in `DsbBucketRuntime`. No raw Raylib resource is created by this idea's core library.
8. **Determinism.** Same spec → same scene bytes, same rays, same trees, same dataset bytes, at any thread count. Parallel collection writes in a fixed (variant, face, candidate) order.
9. **Rule 9 (no fake data).** Every label is a measured argmin over traced costs. Every model number comes from running the exported ONNX model inside `dsb_bench`. A missing binary, venv or ONNX file is exit 2 or `Incomplete`, never a result.

---

## 3. Already-Implemented / Baseline State (audited 2026-10-30, read-only)
| Piece | Where | Used how |
|---|---|---|
| `FlatBVH`, `BvhNode`, `TraceRaySet`, `CompositeTraversalCost`, `HasUsableRoot` | `include/nosp/spatial/TraversalKernel.hpp:14-200` | tree type, ray counting, composite cost |
| `BuildDefaultSAH`, `BuildWithSplit`, `BuildArena`, `BuildConfig` | `include/nosp/spatial/SplitConstrainedBuilder.hpp` | static baseline; arena reuse |
| `PathWeightedBuilder::Build` (p_ray-weighted SAH, `alpha`, `kMin`, `leafSizeCold`; alpha = 0 ≡ `BuildDefaultSAH` bit for bit) | `include/nosp/spatial/PathWeightedBuilder.hpp` | builder for each face's tree / children |
| `MeshSplitter` + `ValidateSplit` (5 % guard, `kDefaultMinTriangleRatio`) | `include/nosp/spatial/MeshSplitter.hpp` | forced-root classification and guard |
| `QueryCountedTree`, `CullStats`, `CullScratch` (the one culling kernel) | `include/nosp/spatial/CountedFrustumQuery.hpp:30-110` | culling counter |
| `CountedTree` + exporters (`StructureExporters`) | `include/nosp/spatial/CountedTree.hpp`, `StructureExporters.hpp` | FlatBVH → counted form for culling (**exact exporter entry point to be confirmed in Stage 1, Item 6**) |
| `OrbitRig::Generate` (Fibonacci + relaxation), `OrbitPose` | `include/nosp/camera/OrbitRig.hpp:82-113` | `P_L`, `P_E` |
| `ViewpointMetricProfiler::GenerateRayGrid` | `include/nosp/camera/ViewpointMetricProfiler.hpp:61` | M × M ray grids |
| `GenerateScene`, `SceneDistribution`, `SceneSpec` | `include/nosp/benchmark/SceneGenerator.hpp` | instance layouts |
| OBJ(.txt) loader, `kBunnyAssetRelativePath` | `include/nosp/render/MeshAsset.hpp` | mesh loading (headless) |
| `BucketPartitionCache` (cube-map lookup, K = 3 hysteresis, one-cell margin flip) | `include/nosp/spatial/BucketPartitionCache.hpp` | **rule reference only** (not called: it builds trees from planes internally and cannot accept prebuilt trees) |
| `OnnxRuntimeBridge` | `include/nosp/neural/OnnxRuntimeBridge.hpp` | one-shot batched inference |
| `NoAllocTestHarness` | `tests/NoAllocTestHarness.{hpp,cpp}` | allocation guard (linked, not copied) |
| `_shared/pipeline.py`, `stages.py`, `gate_spec.py`, `flow_common.write_verdict`, `integrity.py` | `playground/_shared/` | flow engine, gate, verdict, integrity (called, not edited) |

**Existing tests touched:** none. **Existing idea folders touched:** none.
**Nearest neighbours, not the same:** `cached-partition-buckets` (n root planes picked by set cover per sphere region on one mesh; no model; no scene generalization), §M `path-specialized-partition` (one tree for one guaranteed path), §N `path-segment-swap-scheduler` (K = 5 path trees, a network times swaps), §J `partitioner-gradient` (structure type per view; ideas 10–12 NOTHING TO LEARN).

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures

**Stage 1, Item 1: Build wiring (the only edit outside the idea folder).**
- Root `CMakeLists.txt`, after `nosp_core` is defined: `option(NOSP_BUILD_PLAYGROUND_DSB "Build playground idea 34 (directional scene buckets)" ON)` and `if(NOSP_BUILD_PLAYGROUND_DSB) add_subdirectory(playground/34_directional_scene_buckets/cpp) endif()`.
- `cpp/CMakeLists.txt`: `add_library(dsb_core STATIC ...)`, `target_link_libraries(dsb_core PUBLIC nosp_core nosp_warnings)`, include dir `cpp/include`. Tools `dsb_collect`, `dsb_bench`, `dsb_scene_start` go to `${CMAKE_BINARY_DIR}/bin`. Tests `dsb_scene`, `dsb_face_workload`, ... are registered with `add_test` and label `dsb`. `dsb_scene_start` is built only when the `onnxruntime` target exists. Otherwise it is skipped with a configure message, matching how the root file gates ONNX.
- MSVC `/W4 /WX` through `nosp_warnings`. No `GLOB` (repository CMake glob hygiene rule).

**Stage 1, Item 2: `DsbScene.hpp`.**
```cpp
namespace nosp::dsb {
struct DsbMeshPart {
    std::string catalogName;          // "bunny", "curved_torus", ...
    std::filesystem::path path;       // repo-relative OBJ(.txt)
    std::string sha256;               // verified at load; mismatch -> refuse
    std::uint64_t instanceCount = 1;
    benchmark::SceneDistribution layout = benchmark::SceneDistribution::UNIFORM_BOX;
    std::uint64_t layoutSeed = 0;
    float extent = 1.0f;              // in units of the scene's largest mesh radius
};
struct DsbSceneSpec {
    std::string id;                   // "S01".."S10" or "V<base>_<k>"
    std::vector<DsbMeshPart> parts;
    Quaternion rotation{0, 0, 0, 1};  // applied to the whole assembled scene
    Vector3 scale{1, 1, 1};
};
inline constexpr std::uint32_t kDsbTriangleBudget = 262144;
struct DsbScene {
    std::vector<spatial::Triangle> tris;        // world space
    std::vector<BoundingBox> instanceBounds;    // one per instance (reported, culling is triangle level)
    std::vector<std::uint32_t> triInstance;     // tris[i] belongs to instance triInstance[i]
    BoundingBox bounds{};
    std::array<std::uint8_t, 32> sceneHash{};   // SHA-256 over spec + triangle bytes
};
[[nodiscard]] bool AssembleScene(const DsbSceneSpec& spec, const std::filesystem::path& repoRoot,
                                 DsbScene& out, std::string& err);
[[nodiscard]] bool LoadSceneSpecs(const std::filesystem::path& json, std::vector<DsbSceneSpec>& out, std::string& err);
}
```
Refusals: missing file, sha mismatch, triangle count > budget, a degenerate scene (zero-volume bounds).

**Stage 1, Item 3: `FaceWorkload.hpp`.**
```cpp
inline constexpr std::uint32_t kFaceCount = 6;   // +X,-X,+Y,-Y,+Z,-Z
[[nodiscard]] std::uint8_t FaceOf(Vector3 cameraPos, Vector3 centre) noexcept;   // ties -> lower axis
[[nodiscard]] Vector3 FaceAxis(std::uint8_t face) noexcept;                       // unit +/- axis
struct PoseSetConfig { std::uint32_t directions = 256; std::array<float,3> radiusScale{0.8f,1.0f,1.25f};
                       std::uint32_t relaxSteps = 75; std::uint32_t seed = 1; std::uint32_t gridM = 32; };
struct FaceWorkload {
    std::uint8_t face = 0;
    std::vector<camera::OrbitPose> poses;
    std::vector<spatial::Ray> rays;      // poses.size() * M * M, contiguous per pose
    std::vector<math::Frustum> frusta;   // one per pose, shared extraction
    std::uint32_t raysPerPose = 0;
    [[nodiscard]] std::span<const spatial::Ray> PoseRays(std::size_t i) const noexcept;
};
[[nodiscard]] bool BuildFaceWorkloads(const DsbScene& scene, const PoseSetConfig& cfg,
                                      std::array<FaceWorkload, kFaceCount>& out, std::string& err);
```
Every face must receive ≥ 1 pose (with 256 relaxed directions each face gets roughly 40 directions × 3 radii). An empty face is refused.

**Stage 1, Item 4: `DirectionalBuildParams.hpp` (the model's output contract, frozen v1).**
```cpp
enum class RootMode : std::uint8_t { Sah = 0, ForceX = 1, ForceY = 2, ForceZ = 3 };
inline constexpr std::array<float, 5>        kAlphaSteps{0.0f, 0.25f, 0.5f, 0.75f, 1.0f};
inline constexpr std::array<std::uint16_t,3> kLeafSteps{2, 4, 8};
inline constexpr std::uint32_t kRootTSteps = 19;            // t = 0.1 + 0.8 * s / 18
struct DirectionalBuildParams {
    RootMode rootMode = RootMode::Sah;
    float rootT = 0.5f;            // [0.1, 0.9], read only when rootMode != Sah
    std::uint8_t alphaIdx = 0;     // into kAlphaSteps
    std::uint8_t leafIdx = 1;      // into kLeafSteps (leaf 4 = baseline)
};
[[nodiscard]] spatial::SplitPlane RootPlane(const DirectionalBuildParams&, const BoundingBox& sceneBounds) noexcept;
[[nodiscard]] std::uint32_t CandidateIndex(const DirectionalBuildParams&) noexcept;   // stable id in the cost vector
[[nodiscard]] DirectionalBuildParams FromCandidateIndex(std::uint32_t) noexcept;
inline constexpr std::uint32_t kCandidateSpace = (1 + 3 * kRootTSteps) * 5 * 3;      // 870 ids; ~72 are searched
```
`DirectionalBuildParams{Sah, -, 0, 1}` is exactly the static baseline tree. That property is what makes "the model can always fall back to static" testable.

**Stage 1, Item 5: `DirectionalTreeBuilder.hpp`.**
```cpp
struct DirectionalBuildStats { bool forcedRootRefused = false; std::uint32_t leftTris = 0, rightTris = 0;
                               spatial::PathBuildStats left{}, right{}; };
class DirectionalTreeBuilder {
public:
    [[nodiscard]] static bool Build(std::span<const spatial::Triangle> tris, std::span<const spatial::Ray> faceRays,
                                    const DirectionalBuildParams& p, const spatial::BuildConfig& base,
                                    spatial::BuildArena& arena, spatial::FlatBVH& out, std::string& err,
                                    DirectionalBuildStats* stats = nullptr);
};
```

**Stage 1, Item 6: `SceneDescriptor.hpp` (model input contract, frozen v1, `kDescriptorV1Dims = 35`).**
| Slice | Dims | Content (all computed at scene start, no labels) |
|---|---:|---|
| global | 7 | log10 triangles, log10 instances, AABB extents / max extent (3), PCA eigenvalue ratios λ2/λ1, λ3/λ1 |
| per face | 22 | centroid histogram along the face axis (8 bins, normalized); 16 × 16 parallel-ray probe along `−axis_k` through the static tree: hit fraction, mean / std of normalized first-hit depth (3); depth-complexity histogram of triangles crossed per probe ray (4 bins); projected AABB area ratio of the face (1); share of triangles whose normal faces the camera (1); 5 reserved = 0 (frozen layout) |
| face one-hot | 6 | face id |

Also in this item: confirm the `FlatBVH → CountedTree` exporter entry point used by the scorer (`StructureExporters.hpp`). If none exists for an arbitrary `FlatBVH`, write a local adapter `ToCountedTree(const FlatBVH&)` in `DsbScorer.cpp` that copies node boxes and prim ranges. It must be validated with `ValidateCountedTree`.

**Stage 1, Item 7: `DsbScorer.hpp`.**
```cpp
struct FaceScore { double rayComposite = 0; std::uint64_t boxTests = 0, triTests = 0;
                   double cullTests = 0; std::uint64_t nodeTests = 0, objectTests = 0; std::uint32_t poses = 0; };
struct DsbScratch { /* reusable hit buffer, CullScratch, counted-tree slot */ };
[[nodiscard]] FaceScore ScoreFace(const spatial::FlatBVH& tree, std::span<const spatial::Triangle> tris,
                                  const FaceWorkload& w, DsbScratch& scratch);
```

**Stage 1, Item 8: `DsbDatasetFile.hpp` (`.nospdsb` v1, little-endian).**
`char[8] "NOSPDSB\0" · u32 version 1 · u32 descriptorDims (35) · u32 candidateSpace (870) · u32 rowCount · u8[32] configHash · u8[32] binarySha256 ·` then rows of `{ char[16] sceneId · u8 face · u8[32] sceneHash · f32 descriptor[35] · u32 searchedCount · searchedCount × { u32 candidateId · f64 rayComposite · f64 cullTests · u8 refused } · u32 winnerCandidate · f64 staticRay · f64 staticCull · u32 tieMask-count + ids (within 0.1 %) }` · `u32 crc32` (`nosp::math::Crc32`). Load verifies magic, version, dims, CRC.

**Stage 1, Item 9: `DsbBucketRuntime.hpp` and `DsbSceneStart.hpp`.**
```cpp
struct DsbRuntimeConfig { std::uint32_t hysteresisFrames = 3; float marginFlip = 1.0f / 32.0f; };
struct DsbRuntimeTelemetry { std::uint64_t frames = 0, flips = 0, heldFrames = 0, marginFlips = 0; };
class DsbBucketRuntime {
public:
    DsbBucketRuntime(std::array<spatial::FlatBVH, kFaceCount>&& trees, spatial::FlatBVH&& staticTree,
                     Vector3 centre, DsbRuntimeConfig cfg = {});
    [[nodiscard]] const spatial::FlatBVH& Update(const Camera3D& cam) noexcept;   // zero alloc
    [[nodiscard]] std::uint8_t ActiveFace() const noexcept;
    [[nodiscard]] const spatial::FlatBVH& Tree(std::uint8_t face) const noexcept;
    [[nodiscard]] const spatial::FlatBVH& StaticTree() const noexcept;
    [[nodiscard]] std::size_t MemoryBytes() const noexcept;                       // 7 trees
    void ResetRuntimeState() noexcept;
    [[nodiscard]] const DsbRuntimeTelemetry& Telemetry() const noexcept;
};
struct SceneStartReport { std::array<DirectionalBuildParams, kFaceCount> params{}; std::uint32_t fallbacks = 0;
                          double descriptorMs = 0, inferenceMs = 0, buildMs = 0; };
[[nodiscard]] bool RunSceneStart(const DsbScene& scene, neural::OnnxRuntimeBridge& model, const PoseSetConfig& faceRays,
                                 std::optional<DsbBucketRuntime>& out, SceneStartReport& report, std::string& err);
```
Margin rule (the `BucketPartitionCache` one-cell rule, re-expressed): flip at once when the camera's dominant component exceeds the runner-up by more than `marginFlip` × (dominant). That is about one 64-cell of a face. Otherwise wait K = 3 consecutive frames.

### Stage 2: Core Algorithm & Implementation

**Stage 2, Item 1: Scene assembly.** For each part, load the mesh (MeshAsset OBJ path; sha check) and get its local AABB. Call `GenerateScene({layout, instanceCount, layoutSeed, extent·R_mesh, localBounds})`. Transform every triangle by each instance matrix. Concatenate the parts in spec order. Apply the scene rotation and scale about the union centre. Compute bounds and the scene hash. Reserve once, then fill. Deterministic: `SceneGenerator` is byte-reproducible by contract.

**Stage 2, Item 2: Face workloads.** Call `OrbitRig::Generate(bounds, {directions, relaxSteps, seed})` for each radius scale. Bucket each pose by `FaceOf`. Generate its M × M ray grid and frustum through the shared extractor with the same FOV and aspect as the labeler (frozen collection constants in `ViewpointMetricProfiler`).

**Stage 2, Item 3: Directional tree build.**
- `rootMode == Sah`: `PathWeightedBuilder::Build(tris, faceRays, {base with leaf = kLeafSteps[leafIdx], alpha = kAlphaSteps[alphaIdx], kMin 1, leafSizeCold = max(leaf, 16)})`. With alpha 0 this is bit-identical to `BuildDefaultSAH`, an inherited property that is tested.
- `rootMode == ForceAxis`: compute the plane `n = e_axis`, `d = b_min + t·(b_max − b_min)`. Classify triangles by centroid (`h ≥ 0` → left), the §3.2 rule. Apply the 5 % guard (`ValidateSplit`). If the guard refuses, return false with `forcedRootRefused` (the scorer stores that candidate as refused, cost +inf; a refused candidate never wins). Otherwise build each child with `PathWeightedBuilder::Build` over its own triangle subset (copied into an arena-owned buffer) and the full `faceRays`. Stitch the result: root node = union box, left child subtree, then right child subtree, following the `BvhNode` preorder / `leftOrFirst` convention of `TraversalKernel.hpp:22-40`. Child `primIndices` are remapped to scene triangle indices. Root `axis` = the forced axis.
- **Known approximation (documented in the header):** each child's `p_ray` uses `t_hit_ref` from a SAH reference over that child's triangles only. Occlusion by the sibling child is therefore ignored when weighting. Fixing that would need an engine change, which isolation forbids. The resulting cost is measured either way.

**Stage 2, Item 4: Scoring.** `ScoreFace` traces each pose's rays with `TraceRaySet` (counted) and sums `CompositeTraversalCost`. It exports the tree to counted form once per tree, then runs `QueryCountedTree` per pose frustum (objects = triangle AABBs) and sums `nodeTests + objectTests`. It returns means over poses. Scratch is reserved on first use; later calls allocate nothing.

**Stage 2, Item 5: Collection (`dsb_collect`): two-stage coordinate search per (scene, face) over `P_L`.**
- Stage A, 15 candidates: `rootMode = Sah` × 5 alphas × 3 leaf sizes.
- Stage B, 57 candidates: at Stage A's best (alpha, leaf), every `ForceAxis` × 19 `t`.
- Winner = lowest `rayComposite` over the searched candidates (refused excluded; ties → lowest candidate id). The tie set is every candidate within 0.1 % of the winner. Culling cost is recorded per candidate but does not choose the label: one objective for labels, both reported. This is **plan default D2**.
- Also recorded per (scene, face): `T_static` costs (same tree for all faces, built once per scene).
- Parallel over (scene, face) with a fixed write order. Output `.nospdsb` plus a CSV summary.
- **Cost estimate (unmeasured, for planning only):** about 128 poses per face × 1,024 rays = 131k rays per candidate. With 72 candidates × 6 faces, that is about 432 builds and traces per variant. At about 0.15 s each this is about 65 s per variant, so about 2.2 h single-threaded for 120 variants, or about 20 min with 8 workers. The quick mode measures the real number first.

**Stage 2, Item 6: Procedural training variants (`configs/variants.json`).**
For each train base scene S01–S07: 17 variants (v = 0..16; v = 0 is the benchmark scene itself), 119 scenes in total, for 714 (scene, face) rows. Variant v > 0 draws, from one `mt19937_64` seeded `base_seed · 1,000,003 + v` (raw words mapped by documented formulas, never `std::` distributions; the SceneGenerator rule):
- uniform random rotation (Shoemake)
- layout seed `= 10,000 · base + v`
- instance count × U[0.75, 1.25], clamped to the triangle budget
- extent × U[0.8, 1.2]
- per-axis scale U[0.8, 1.25]

Held-out scenes use seeds ≥ 9,000,000, which no variant can draw. The variant list and the held-out list are checked for disjoint scene hashes in a test.

**Stage 2, Item 7: Gate 0, nothing to learn (before training).** Over the 7 train benchmark scenes' `P_E` workloads (S01–S07, v = 0), compute the direct-optimized buckets (each face's `P_L` winner rebuilt and scored on `P_E`) against `T_static`. If the pooled mean ray composite improvement is < 5 %, the flow ends with **FAIL "NOTHING TO LEARN"** (exit 4, no training). This tests design_intent §1.3's warning up front: directional structure may not beat SAH by enough to matter.

**Stage 2, Item 8: Model D (`scripts/model/dsb_model.py`, PyTorch).**
- Input: `scene_face_descriptor [B, 35]` (standardized with train-set mean / std, stored as ONNX constants).
- Trunk: MLP 3 × 128, GELU, LayerNorm.
- Heads: `root_mode_logits [B, 4]`, `root_t [B, 1]` (sigmoid → [0.1, 0.9]), `alpha_logits [B, 5]`, `leaf_logits [B, 3]`.
- **Loss (near-tie tolerant, design_intent §1.2):** for each class head, `−log Σ_{c ∈ tie set} p(c)` over the tie set's values of that head. `root_t` uses smooth-L1 to the winner's t, applied only when the winner is a forced root. Weights 1 / 1 / 0.5 / 0.5.
- Split: by base scene (leave-one-base-out for model selection), final fit on all 119 variants; 3 seeds.
- `train_dsb.py` writes metrics plus the **decoded predictions for every row**, which are fed into `dsb_bench` (rule 9: no decorative training).
- `export_dsb_onnx.py`: opset 17, parity vs torch ≤ 1e-5 on all rows, stamps descriptor version, dims, `.nospdsb` config hash and git-free content hash into ONNX metadata.

**Stage 2, Item 9: Scene start (`RunSceneStart`, once per scene).** Steps:
1. Assemble the scene.
2. Build `T_static`.
3. Compute the 6 descriptors (the probe uses `T_static`).
4. **One** batched ONNX call `[6, 35]`.
5. Decode params: argmax heads; `root_t` snapped to the nearest of the 19 steps, so the tree is one the collector could have built.
6. Build the 6 trees from `P_L`-config face rays (closed form, no labels).

If a predicted forced root is refused by the 5 % guard, that face falls back to `rootMode = Sah` with the predicted alpha / leaf, and `fallbacks++` is reported. Timings (descriptor, inference, builds) are recorded with `steady_clock`.

**Stage 2, Item 10: Runtime (`DsbBucketRuntime::Update`).** Steps:
1. Compute `u = normalize(pos − centre)`.
2. Candidate face = `FaceOf`.
3. If it equals the active face, reset the pending run.
4. Else if the margin rule holds, flip now (`marginFlips++`).
5. Else count consecutive frames on the candidate; flip at K = 3 and count `heldFrames` while waiting.

Flipping returns a reference into the owned array. No allocation, no inference, O(1).

**Stage 2, Item 11: Benchmark (`dsb_bench`) on the 10 scenes, `P_E` workloads.** Entrants:
| Id | Entrant | Built from |
|---|---|---|
| E0 | **static SAH** (the normal render) | `BuildDefaultSAH` |
| E1 | **direct-optimized buckets** (oracle / teacher) | `dsb_collect` winners on that scene's `P_L` (held-out scenes are collected **for evaluation only**, never read by training) |
| E2 | **model-built buckets** (NOSP at scene start) | `RunSceneStart` with the exported Model D |
| E3 | **fixed directional heuristic** (no model) | every face `{Sah, alpha 0.75, leaf 4}` on its face rays |
| E4 (optional, not gated) | per-frame runtime NOSP (existing line) | only if `nosp_runtime_replay` and its model exist; rows copied from its own report on identical poses; absent → "not run", never estimated |

Per (scene, entrant):
- `C_ray`, `C_cull` (mean over `P_E` poses, served tree = `T_{F(p)}`)
- per-face breakdown
- memory (bytes of all resident trees)
- scene-start ms (E2)
- oracle parity counts

Scripted paths (`CameraPathScript`: slow orbit, fast orbit, pole crossing, teleport) report flips, held frames and the cost paid while held. Outputs go to `playground/_output/34_directional_scene_buckets/<mode>/05_eval/` and the summary is copied to `.ignore/benchmark_results/directional_scene_buckets/`.

### Stage 3: Verification, Parity & Benchmarking

**Stage 3, Item 1: C++ unit tests (`cpp/tests/`, CTest label `dsb`).**
- `dsb_scene`:
  - the same spec twice gives byte-identical triangles and hash
  - sha mismatch is refused
  - over-budget is refused
  - S01 has 4,968 triangles; S02 has 40 × 4,968
  - variant vs held-out scene hashes are disjoint
- `dsb_face_workload`:
  - `FaceOf` on axis-aligned and tie directions (ties → lower axis)
  - every face is non-empty for 256 directions
  - rays per pose = M²
  - deterministic
- `dsb_directional_build_params`:
  - `CandidateIndex ∘ FromCandidateIndex` = identity over all 870 ids
  - `{Sah, 0, 1}` maps to the baseline id
  - `RootPlane` offsets at t = 0.1 / 0.9
- `dsb_directional_tree_builder`:
  - `{Sah, alpha 0, leaf 4}` equals `BuildDefaultSAH` node for node
  - a forced-root tree: root axis and plane respected; every triangle appears exactly once in `primIndices`; `HasUsableRoot`; `ValidateCountedTree` OK
  - 5 % guard refusal is reported
  - **oracle parity:** closest hit per ray equals brute force over 4,096 sampled rays on S01 and S03, for 10 random params
- `dsb_scene_descriptor`:
  - 35 dims
  - one-hot correct
  - reserved slots 0
  - rotating a scene by 90° about Y permutes the ±X / ±Z face slices as expected (exact for the axis-aligned 90° case)
- `dsb_scorer`:
  - `rayComposite` equals a hand sum of per-pose `TraceRaySet` composites
  - culled visible set equals `BruteForceIndex::Query` on every pose of one face
  - the second call allocates nothing
- `dsb_dataset_file`:
  - round trip
  - CRC corruption, wrong version and wrong dims are refused
  - the winner is the argmin of stored costs (refused excluded)
  - tie set within 0.1 %
- `dsb_bucket_runtime`:
  - `NOSP_EXPECT_NO_ALLOC` around 10,000 `Update` calls
  - K = 3 hysteresis sequence
  - margin flip
  - telemetry counts
  - `ResetRuntimeState`
- `dsb_scene_start` (ONNX present only): a tiny exported fixture model (trained in the pytest suite on the fixture dataset) gives params identical to the Python decode; fallback path on a guard-refused prediction.

**Stage 3, Item 2: Python tests (`scripts/model/tests/test_dsb_model.py`).**
- reader parity with the C++ writer (fixture file written by `dsb_dataset_file`)
- tie-set loss equals CE when the tie set is a singleton
- `root_t` masked for Sah winners
- ONNX parity ≤ 1e-5
- metadata stamps present
- export refuses a dims mismatch

**Stage 3, Item 3: Playground flow (`scripts/run_flow.py`, rules 2–10).** Stages:

`01_build_check` (binaries present) → `02_collect_train_variants` → `03_collect_benchmark` (10 scenes; held-out rows written to a separate file that training never opens) → `04_gate0` (nothing to learn) → `05_train` (3 seeds) → `06_export` → `07_bench` → `08_summary` (deciding stage, `ctx.decide_gate(GATE_SPEC.evaluate(rows))`).

- Quick mode: S01 and S03 plus 2 variants each, 64 directions, M = 16, 1 seed. A smoke test, never a verdict.
- `run_all.bat` is canonical (calls `check_integrity.bat --static --write-verdict` first, propagates 0 / 1 / 3 / 4).
- The resume hash covers `scripts/` (Python model code lives under `scripts/model/` for that reason). C++ changes are caught through the binary hashes in provenance.

**Stage 3, Item 4: The gate (declared before results, rule 4).**
- Free text: *"PASS when, on the held-out scenes S08, S09 and S10, model-built directional buckets (E2) reduce the mean composite ray cost versus static SAH (E0) by at least 5 % pooled over the three scenes, and no held-out scene's E2 mean composite ray cost or mean culling cost is more than 1 % worse than E0."*
- `GateSpec`:
  - units = held-out scene × {ray, cull}
  - quantifier: pooled-ray criterion AND every-unit no-worse criterion
  - `quantifier_phrase` quoting the sentence above
- Reported, not gated:
  - E1 vs E0 (headroom)
  - E2 vs E1 (how much of the headroom the model recovers)
  - **E2 vs E3:** if E2 is within 1 % of E3, the verdict carries a REVIEW note "model adds nothing over the fixed heuristic"
  - train-scene numbers
  - scene-start time
  - memory (7 trees vs 1)

**Stage 3, Item 5: Audit and build checks.**
- `/W4 /WX` clean under MSVC in the canonical `build/`.
- `check_integrity.bat --static` OK for idea 34.
- `check_integrity.bat` output unchanged for every other idea (diff the per-idea lines before and after). This is the isolation proof.
- `git status` shows changes only under `playground/34_directional_scene_buckets/`, the one root `CMakeLists.txt` hunk, and `.ignore/`.

---

## 5. Definite Acceptance Criteria
1. **Build:** `dsb_core`, 3 tools and 9 CTest suites build warning-free (MSVC `/W4 /WX`). All `dsb` tests pass. `NOSP_EXPECT_NO_ALLOC` holds for `DsbBucketRuntime::Update` and warm `ScoreFace`.
2. **Correctness:** 100 % oracle parity (closest hit on sampled rays; culled set vs `BruteForceIndex`) for every tree `dsb_bench` scores, on all 10 scenes.
3. **Isolation:** no file changed under `src/`, `include/nosp/`, `tools/training/`, `tests/`, `playground/_shared/` or any other idea folder. The root `CMakeLists.txt` diff is the guarded `add_subdirectory` only. Every other idea's integrity line is unchanged.
4. **Runtime:** zero ONNX calls after scene start (counted by `OnnxRuntimeBridge` telemetry in `dsb_bench`). Per-frame `Update` is O(1) and allocation-free. Scene-start time is reported (descriptor / inference / builds).
5. **Decision:** the flow reaches a measured verdict:
   - **FAIL "NOTHING TO LEARN"** at Gate 0, or
   - PASS / FAIL at the declared gate (≥ 5 % pooled held-out ray-cost reduction of E2 vs E0, and no held-out scene × workload > 1 % worse)
   - with `check_integrity` OK.
6. **Evidence location:** every cited number lives under `.ignore/benchmark_results/directional_scene_buckets/` (summary MD + CSVs copied from `playground/_output/34_directional_scene_buckets/full/`), never under `build/`.

## 6. Open Decisions (plan defaults used until the owner decides)
- **D1** Label set size (256 directions × 3 radii, M = 32) and eval set (1,024 × 3, M = 64).
- **D2** The label objective is ray composite only. Culling is recorded and gated as no-worse, but does not pick the label.
- **D3** Coordinate search (15 + 57 candidates), not the full 870-candidate grid. A full-grid check on S01 only is reported as the search-gap measurement.
- **D4** Descriptor v1 content (§Stage 1, Item 6).
- **D5** Margin-flip constant 1/32.
- **D6** Whether to add idea 34's row to the `playground/README.md` index table. This is a doc-only edit outside the idea folder, so the plan leaves it for the owner.
- **D7** `design_intent.md` / `architectural_solution.md` still describe per-frame inference (§1 item 4, §2 Runtime). Since the user chose to keep that line in parallel, no spec edit is proposed. If this idea passes, the owner decides whether to record "scene-start NOSP" as a second runtime mode.
