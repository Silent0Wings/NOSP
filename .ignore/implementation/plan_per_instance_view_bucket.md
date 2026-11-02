# Implementation Plan: Per-Instance View Bucket (one shared bucket of 12 view-optimized partitionings; each instance picks one by its own angle)

**Feature Name:** `per-instance-view-bucket`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result. Registered ahead of implementation at the owner's request: the folder holds only `README.md` and idea 13's stub `run_all.bat` (exit 3), and `doc/ideas/catalog.json` has its entry. Implementation replaces the README's status text and adds `scripts/run_flow.py`, which the launcher picks up by itself.
**Backlog entry:** `.ignore/todo/todo.md` → section **R. Per-instance view bucket** (entry `per-instance-view-bucket`); mirrored in `.ignore/todo/todo_spatial_splitting.md` → *Per-instance view bucket (2026-11-02, mirror of `todo.md` §R)*
**Playground:** `playground/37_per_instance_view_bucket/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one).
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Idea 34's library is linked and called, never edited. The only edit outside the new folder is one guarded `add_subdirectory` block in the root `CMakeLists.txt` (Stage 1, Item 1).

**Target Files (all new, all under `playground/37_per_instance_view_bucket/`):**
- `cpp/CMakeLists.txt`: subproject. `pivb_core` static library linking `dsb_core`, tools `pivb_build` and `pivb_bench`, CTest label `pivb`.
- `cpp/include/nosp/pivb/ViewAxes.hpp`: the 12 dodecahedron face normals.
- `cpp/include/nosp/pivb/SharedBucket.hpp`, `cpp/src/BucketBuilder.cpp`: the immutable per-mesh bucket and its build.
- `cpp/include/nosp/pivb/InstanceRef.hpp`, `cpp/src/InstanceRef.cpp`: the lightweight instance and the local view direction.
- `cpp/include/nosp/pivb/VariantSelector.hpp`, `cpp/src/VariantSelector.cpp`: the selection policies and group-by-variant.
- `cpp/include/nosp/pivb/ViewWorkload.hpp`, `cpp/src/ViewWorkload.cpp`: rays and frusta for one local viewpoint.
- `cpp/include/nosp/pivb/ViewTable.hpp`, `cpp/src/ViewTable.cpp`: the measured variant × direction cost table and the keep cones.
- `cpp/include/nosp/pivb/TwoLevelTrace.hpp`, `cpp/src/TwoLevelTrace.cpp`: counted two-level ray traversal and culling.
- `cpp/include/nosp/pivb/PivbScene.hpp`, `cpp/src/PivbScene.cpp`: scene specs, instance generation and scripted paths.
- `cpp/src/tools/pivb_build.cpp`, `cpp/src/tools/pivb_bench.cpp`
- `cpp/tests/test_view_axes.cpp`, `test_instance_ref.cpp`, `test_variant_selector.cpp`, `test_bucket_builder.cpp`, `test_view_table.cpp`, `test_two_level_trace.cpp`, `test_two_level_cull.cpp`
- `configs/scenes.json`, `configs/policy.json`
- `scripts/run_flow.py` (Pipeline declaration), `run_all.bat`, `README.md`
- **Outside the idea folder (one block):** root `CMakeLists.txt`, directly after the idea 35 block: `option(NOSP_BUILD_PLAYGROUND_PIVB ... ON)` plus `add_subdirectory(playground/37_per_instance_view_bucket/cpp)`, guarded by `TARGET dsb_core`.

**Architectural References:** `architectural_solution.md` §3.1 (composite objective), §3.4 (shared `Frustum::Intersects`, `BruteForceIndex` oracle), §3.5 (instanced submission, which is designed for but not measured here); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (view-aligned root planes retired on traversal cost, which is why this plan does not add oriented roots); `plan_directional_scene_buckets.md` Stage 1 Items 3-5 and 7 (workloads, builder, scorer). No frozen contract is contradicted: the 870-id candidate space and the counted kernels are consumed unchanged.

---

## 1. Problem Statement & Scope

### 1.1 Problem (user, 2026-11-02)
One camera renders a scene holding many instances of the same mesh. Instances differ in position and rotation, so each one is seen from a different angle **in its own local frame**. One mesh owns one immutable bucket, which stores the mesh and all its partitionings, built once in local space. Instances hold only a reference to the bucket and a transform, and never copy partition data. Each frame, each instance picks the partitioning that suits its own view angle.

**Why this is not an existing idea.** Ideas 10, 26 and 34 all choose one structure at a time for the whole view. Idea 34's scenes contain instances, but `AssembleScene` flattens them into one world-space triangle list. Here, several variants are in use within the same frame. The closest existing line is the per-instance pose encoding in `plan_occlusion_aware_near_far_split_architecture.md` §5, which predicts a near/far plane and has no bucket.

**Risk stated up front.** Ideas 02-05 measured less than 1 % root-plane headroom over SAH on the bunny, and idea 12 and idea 25 found that decomposition costs outweighed per-cell choice. This idea searches more than the root plane (path-weight alpha and leaf size as well) and has no decomposition to pay for, but the 5 % gate may still fail. A FAIL is a valid result.

### 1.2 Decisions (user, 2026-11-02)
| # | Question | Decision |
|---|---|---|
| Q1 | What selects the variant | **Camera-to-instance direction, per instance per frame.** Per-ray selection is scored as a comparison entrant (E4). The owner asked for a recommendation on adding "the onion solution so that we don't swap unless we definitely have to". **Agent recommendation, owner may overrule:** do not call idea 32's code, but do score its rule as entrant E2 (§1.3) |
| Q2 | Workloads | **W_ray and W_cull, counted and headless.** `drawInstanced` stays in the design, but draw time and early-Z gains are neither measured nor claimed |
| Q3 | Variants | **12 fixed views: the face normals of a regular dodecahedron.** Each normal is an optimal viewpoint with its own measured, optimized split. This replaces the octahedral N×N grid of the owner's first sketch |
| Q4 | Pass gate | **At least 5 % pooled ray reduction against one shared SAH tree; no held-out scene more than 1 % worse on ray or cull.** Extended before any run (owner delegated this choice, 2026-11-02): also **at least 1 % pooled ray reduction against the best single variant (C1)**, so a generally better tree cannot PASS on its own |

### 1.3 Why idea 32 is not called, and what is taken from it
Idea 32 answers "which plane bin, or must I run ONNX?" from a labelled-anchor dataset. This idea has no inference to skip, its data is per mesh and 12 trees rather than per pose and 153 planes, and idea 32 has never produced a result. A swap here is also close to free: all 12 trees stay resident, so a swap is one `uint8_t` write. The real cost of a poor selection is a frame served by a worse tree, which the counters already charge.

What does carry over is the **rule**: stay on the current choice while it is good enough, measured by retention at ρ ≥ 0.97 on ≥ 97 % of views. Entrant E2 implements that as a per-variant keep cone calibrated from measured costs (Stage 2, Item 4). The report shows flips and ray cost for E1 and E2 side by side. If E2 wins, adopting it is a follow-up with a newly declared gate.

### 1.4 Definitions
- **Variant:** one of the 12 `FlatBVH` trees in a bucket, over the same shared local triangles. Variant `k` is built for viewpoint normal `n_k`.
- **Local view direction `v`:** unit vector from the mesh's local centre towards the camera, in the instance's local frame (Stage 2, Item 2).
- **Cell of `k`:** the directions closer to `n_k` than to any other normal. Adjacent normals are 63.435° apart and the farthest direction from any normal is 37.377° away (geometry, pinned by `test_view_axes`).
- **`C_ray`, `C_cull`:** mean over path frames of `CompositeTraversalCost` (Ct 1.0, Ci 1.2) and `CompositeCullCost` (Cn 1.0, Co 1.0), with **all** two-level tests counted.
- **ρ of variant `k` at direction `d`:** `min_j C[j][d] / C[k][d]`, from the view table.

### 1.5 Goals
1. A deterministic per-mesh bucket of 12 measured variants, with partition data existing exactly once per mesh.
2. A zero-allocation per-frame selection and group-by over all instances.
3. A fair two-level comparison on held-out scenes and identical rays and frusta, with oracle parity.
4. Controls that show what caused any gain: a better tree in general (C1) versus view-dependent choice (C2 and the view table).

### 1.6 Non-Goals
- No GPU, Raylib draw or early-Z measurement. Group counts are reported because they bound draw calls, and that is the only draw-related claim.
- No network and no inference. Angle → variant is a dot-product lookup.
- No cross-mesh transfer: a bucket is searched on its own mesh, and scenes reuse that mesh with unseen layouts and camera paths.
- No several-mesh scenes. `bucketRef` exists in the data model, but every scene in v1 uses one mesh.
- No oriented roots. The builder's forced axis-aligned roots are used as they are (`design_intent.md` §1.3).
- No per-ray runtime design: E4 exists only to measure whether finer selection would pay.
- No timing gate. Selection time and flips are reported only.

---

## 2. Architectural Principles & Golden Rules
1. **Isolation.** New code lives under `playground/37_per_instance_view_bucket/`, namespace `nosp::pivb`. If `dsb_core` or the engine lacks something, it is composed here, never patched there.
2. **One copy of partition data.** `SharedBucket` is immutable after build and held by `const` reference. `InstanceRef` contains no tree data, pinned by a `static_assert` on its size and by a memory report.
3. **Zero allocation in frame paths.** `SelectVariants`, `GroupByVariant`, `TraceTwoLevel` and `CullTwoLevel` allocate nothing (`NOSP_EXPECT_NO_ALLOC`). Buffers are reserved once at scene start.
4. **Same kernels.** Local traversal is `TraverseCountedTree<true>` and all culling is `QueryCountedTree<true>`. The only new counting site is the top-level ray walk (Stage 2, Item 5), which copies the kernel's slab test, near-child rule and tmax shrink and is pinned by a parity test.
5. **Fairness.** Every entrant uses the same local triangles, top-level tree, rays, frusta and counters. Entrants differ only in which local tree a ray or frustum enters.
6. **Oracle parity.** A variant choice changes cost, never correctness. Every entrant matches brute force on sampled rays (closest hit across all instances and triangles) and `BruteForceIndex::Query` on sampled frusta. A miss exits 5.
7. **No held-out leakage.** `pivb_build` never opens `configs/scenes.json`, so variants, the keep cones and C1 are fixed from mesh-only viewpoints before any scene exists. `pivb_bench` never re-searches.
8. **Determinism.** Same inputs → same `bucket.json` bytes and same counters. Random draws use raw `mt19937_64` words, never `std::` distributions. Counted runs are single-threaded.
9. **Rule 9 (no fake data).** Every cost comes from the counted kernels on real meshes. A missing mesh or binary ends `Incomplete`, never in a stand-in. No swap cost is invented (§1.3).
10. **RAII.** No Raylib GPU resource and no ONNX session is created.

---

## 3. Already-Implemented / Baseline State (audited 2026-11-02, read-only)
| Piece | Where | Used how |
|---|---|---|
| `IcosphereFullSphere(0)` | `include/nosp/math/Icosphere.hpp:89` | Exactly the 12 icosahedron vertices, which are the dodecahedron's face normals (the two solids are dual). No new geometry code. **Not** `IcosphereHemisphere(0)`, which returns 9 |
| `DirectionalTreeBuilder::Build` | `playground/34_directional_scene_buckets/cpp/include/nosp/dsb/DirectionalTreeBuilder.hpp:23` | builds each candidate from view rays |
| `SearchFace`, `SearchSpace` | `.../nosp/dsb/DsbCollect.hpp:45,93` | the same 15 + 57 = 72 candidate search, driven by a callback; `SearchFace` selects on ray cost only |
| `ScoreFace`, `DsbScratch` | `.../nosp/dsb/DsbScorer.hpp` | scores a candidate on one view's workload. `FaceWorkload::face` is unused by the scorer, so a view workload can use the same struct with `face = 0` |
| `MakeCullFrustum`, `PoseSetConfig` | `.../nosp/dsb/FaceWorkload.hpp` | culling view, so a framing frustum does not just measure tree size |
| `GenerateRayGrid`, `OrbitRig::AutoRadius`, `OrbitRig::Generate` | `include/nosp/camera/` (use as in `playground/34_directional_scene_buckets/cpp/src/FaceWorkload.cpp:72-92`) | rays and directions |
| `GenerateScene` | `include/nosp/benchmark/SceneGenerator.hpp:74` | deterministic instances: uniform scale 0.5-1.5, random rotation, translation (`src/benchmark/SceneGenerator.cpp:150-160`). The random rotation is what spreads local angles |
| `BuildDefaultSAH` | `include/nosp/spatial/SplitConstrainedBuilder.hpp:124` | E0 |
| `ExportFlatBvh`, `BuildCountedSahTree` | `include/nosp/spatial/StructureExporters.hpp:95,99` | counted variants; top-level tree over instance boxes |
| `TraverseCountedTree` | `include/nosp/spatial/CountedTree.hpp` | local rays with `tMax`, which `TraverseRay` lacks and two-level closest hit needs |
| `QueryCountedTree`, `CompositeCullCost` | `include/nosp/spatial/CountedFrustumQuery.hpp` | both culling levels |
| `LoadObjMesh` | `include/nosp/render/MeshAsset.hpp` (use as in `.../src/DsbScene.cpp:109`) | mesh loading |
| `NoAllocTestHarness` | `tests/NoAllocTestHarness.{hpp,cpp}` | linked, not copied |
| `_shared/pipeline.py`, `gate_spec.py`, `flow_common` | `playground/_shared/` | flow engine and gate (called, not edited) |

**State of idea 34:** built, never run. This idea needs its **library only**, not its outputs, so it does not wait for `directional-scene-buckets-run`. Idea 34's working tree currently has uncommitted edits by another session, so the first build confirms `dsb_core` still compiles and its signatures match this table.

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures

**Stage 1, Item 1: Build wiring (the only edit outside the idea folder).**
```cmake
option(NOSP_BUILD_PLAYGROUND_PIVB "Build playground idea 37 (per-instance view bucket)" ON)
if(NOSP_BUILD_PLAYGROUND_PIVB AND TARGET dsb_core AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/37_per_instance_view_bucket/cpp/CMakeLists.txt")
    add_subdirectory(playground/37_per_instance_view_bucket/cpp)
endif()
```
`cpp/CMakeLists.txt`: explicit sources (no `GLOB`), `target_link_libraries(pivb_core PUBLIC dsb_core)`. Tools go to `${CMAKE_BINARY_DIR}/bin`, setting all three `RUNTIME_OUTPUT_DIRECTORY` variants as idea 34 does. Tests are registered with label `pivb`. MSVC `/W4 /WX` comes through `nosp_warnings`.

**Stage 1, Item 2: `ViewAxes.hpp`.**
```cpp
namespace nosp::pivb {
inline constexpr std::uint32_t kVariantCount = 12;
inline constexpr std::uint8_t  kUnassigned = 255;
struct ViewAxes { std::array<Vector3, kVariantCount> normals; };
[[nodiscard]] ViewAxes MakeDodecahedronAxes();   // IcosphereFullSphere(0), canonical order
}
```

**Stage 1, Item 3: `SharedBucket.hpp`.**
```cpp
struct SharedBucket {                            // one per mesh, immutable after build
    std::vector<spatial::Triangle> localTris;
    std::vector<BoundingBox> localTriBoxes;      // culling objects, mesh order
    BoundingBox localBounds{};
    Vector3 localCentre{};
    ViewAxes axes{};
    std::array<dsb::DirectionalBuildParams, kVariantCount> params{};
    std::array<spatial::CountedTree, kVariantCount> variants{};
    spatial::CountedTree staticTree;             // E0: BuildDefaultSAH, exported
    std::array<float, kVariantCount> cosKeep{};  // E2 keep cones, from the view table
    std::uint8_t bestSingleVariant = 0;          // C1
    [[nodiscard]] std::size_t PartitionBytes() const noexcept;   // variants only
};
[[nodiscard]] bool BuildBucket(std::span<const spatial::Triangle> tris, const BucketBuildConfig&,
                               SharedBucket& out, BucketBuildReport& report, std::string& err);
[[nodiscard]] bool RebuildBucketFromParams(std::span<const spatial::Triangle> tris, const BucketParamsFile&,
                                           SharedBucket& out, std::string& err);
```
`BucketBuildConfig`: `gridM = 32`, `radiusScale = {1, 2, 4}`, view-table directions 256, seed. A build writes one `bucket.json` (winner params, costs of all searched candidates, `cosKeep`, best single variant, mesh SHA-256). The bench rebuilds trees from the params and checks that each variant's score equals the stored value, which avoids a new binary format.

**Stage 1, Item 4: `InstanceRef.hpp`.**
```cpp
struct InstanceRef {                  // many, lightweight, no partition data
    const SharedBucket* bucket = nullptr;
    Matrix transform{}, invTransform{};
    Matrix3Rotation rotation{};       // R, from the transform's upper 3x3 / scale
    Vector3 translation{};
    float scale = 1.0f;               // uniform
    BoundingBox worldBounds{};
    std::uint8_t activeVariant = kUnassigned;
};
[[nodiscard]] bool MakeInstanceRef(const benchmark::SceneInstance&, const SharedBucket&, InstanceRef&, std::string& err); // refuses non-uniform scale (> 1e-4)
[[nodiscard]] bool LocalViewDirection(const InstanceRef&, Vector3 cameraPos, Vector3& v) noexcept; // false: camera at the centre
```
`Matrix3Rotation` is a small local POD (Raylib has no 3×3 type). `InstanceRef` has a `static_assert` on `sizeof` so tree storage cannot creep in.

**Stage 1, Item 5: `VariantSelector.hpp`.**
```cpp
enum class SelectPolicy : std::uint8_t { Hysteresis, KeepCone, Nearest, BestSingle, RandomFixed };
struct SelectorConfig { float hysteresisDot = 0.03f; };
[[nodiscard]] std::uint8_t NearestVariant(const ViewAxes&, Vector3 v) noexcept;      // ties: lowest id
void SelectVariants(SelectPolicy, Vector3 cameraPos, const SelectorConfig&, std::span<InstanceRef> inst, SelectTelemetry&) noexcept;
struct VariantGroups {                                                                // reserved once
    std::vector<std::uint32_t> order;                                                 // instance ids, stable
    std::array<std::uint32_t, kVariantCount + 1> offsets{};
    std::uint32_t nonEmpty = 0;
};
void GroupByVariant(std::span<const InstanceRef>, VariantGroups&) noexcept;           // counting sort
```

**Stage 1, Item 6: `TwoLevelTrace.hpp`.**
```cpp
struct TwoLevelStats { std::uint64_t topNodeTests = 0, instanceBoxTests = 0, localBoxTests = 0, triTests = 0; };
struct TwoLevelHit  { float t = -1.0f; std::uint32_t instance = 0, prim = 0; };
struct TopLevel { spatial::CountedTree tree; std::vector<BoundingBox> instanceBoxes; };
enum class RayVariantRule : std::uint8_t { InstanceActive, PerRay, StaticTree };
[[nodiscard]] TwoLevelHit TraceTwoLevel(const TopLevel&, std::span<const InstanceRef>, const Ray& worldRay,
                                        RayVariantRule, TwoLevelScratch&, TwoLevelStats&) noexcept;
void CullTwoLevel(const TopLevel&, std::span<const InstanceRef>, const math::Frustum& world, bool useStatic,
                  TwoLevelScratch&, spatial::CullStats& top, spatial::CullStats& local) noexcept;
[[nodiscard]] math::Frustum LocalFrustum(const math::Frustum& world, const InstanceRef&) noexcept;
```

**Stage 1, Item 7: `PivbScene.hpp`.** `PivbSceneSpec { id, mesh path + sha256, distribution, instanceCount, layoutSeed, extentInMeshRadii }`, `LoadPivbScenes`, and `MakePathFrames(sceneBounds, PathKind, frames, std::vector<Camera3D>&)`.

### Stage 2: Core Algorithm & Implementation

**Stage 2, Item 1: Variant build.** For each `k` in 0..11:
1. Build a view workload in local space: cameras at `localCentre + n_k · AutoRadius(localBounds) · s` for `s` in `{1, 2, 4}`, looking at the centre, up = +Y. No normal is near ±Y (largest |y| is 0.851), so the up vector never degenerates. Rays come from `GenerateRayGrid` at `gridM = 32`; each pose gets one `MakeCullFrustum` frustum. The far shells stand in for distant instances, whose rays are nearly parallel.
2. Run `dsb::SearchFace` with default `SearchSpace`. The callback calls `DirectionalTreeBuilder::Build` on the view rays and `ScoreFace` on the workload. A refused build reports `refused = 1`, as in idea 34.
3. Keep the winner's params and export its tree with `ExportFlatBvh`.

This uses exactly the owner's definition: each normal is one optimal viewpoint with one split optimized for it. E0 is `BuildDefaultSAH` exported the same way.

**Stage 2, Item 2: Local view direction.**
```text
p = invTransform * cameraPos        // full inverse, applied to a POINT
v = normalize(p - localCentre)
```
This corrects the first sketch's `normalize(invTransform * (camera.pos - position))`. Applying a matrix with translation to a difference counts the translation twice, and `position` is the instance origin rather than the mesh centre. The bunny's AABB centre is (−0.0168, 0.1102, −0.0015) against an AABB size of about 0.15, so that offset would bias every near view. If `|p - localCentre| < 1e-6`, `LocalViewDirection` returns false and the instance keeps its variant (variant 0 if unassigned).

**Stage 2, Item 3: Selection policies.** Let `k* = NearestVariant(v)`. An unassigned instance always takes `k*`.
- **Hysteresis (E1):** switch to `k*` only if `dot(v, n_k*) - dot(v, n_active) > hysteresisDot`. The default 0.03 means about 1.6° past the boundary between adjacent cells (`0.03 / (2 sin 31.72°)`, geometry).
- **KeepCone (E2):** stay while `dot(v, n_active) >= cosKeep[active]`; otherwise take `k*`.
- **Nearest (E3):** always `k*`.
- **BestSingle (C1):** always `bestSingleVariant`.
- **RandomFixed (C2):** one variant per instance, drawn at scene start from raw `mt19937_64` words and fixed. This destroys the angle link and keeps the instance mix.

`GroupByVariant` is a stable counting sort. `nonEmpty` is the draw-group count the owner's batching argument bounds at 12 per mesh.

**Stage 2, Item 4: View table and keep cones (`pivb_build`, mesh only).** Directions `D`: `OrbitRig::Generate` with 256 relaxed directions at the three shells, distinct from the 12 normals. Score all 12 variants on all of `D` to get `C[k][d]`, then `ρ[k][d]` (§1.4).
- **`θ_k`:** sort directions by angle to `n_k`. `θ_k` is the largest angle such that, among all directions up to that angle, at least 97 % have `ρ[k][d] ≥ 0.97`. No such prefix → `θ_k = 0`, so `cosKeep[k] = 1`. These thresholds follow idea 32's targets but are computed here.
- **`bestSingleVariant`:** lowest mean `C[k][d]` over `D`; ties take the lowest id.
- **Diagnostics, reported only:** ceiling gain (`mean over d of 1 - min_k C[k][d] / C_static[d]`); nearest-variant regret; gain at `n_k` versus at the 37.377° cell edge; and **antipodal redundancy** (`C[k][d]` versus `C[antipode(k)][d]`). The normals form 6 opposite pairs, and rays from opposite sides cross similar geometry, so 6 stored trees might serve 12 cells.

**Stage 2, Item 5: Two-level ray traversal.** World rays have unit direction. Per ray:
1. Walk `TopLevel::tree` with a local loop using `spatial::detail::SlabTestInv`, `detail::NearIsFirstChild` and tmax shrink, exactly as `TraverseCountedTree` does. Each node visit adds to `topNodeTests`.
2. At a leaf, test each instance's world box (`instanceBoxTests`). On a hit, convert the ray: `o' = invTransform * o`, `d' = normalize(Rᵀ d)`. Local distance equals world distance over `scale`, so `tLocalMax = bestWorldT / scale`. `TraverseCountedTree` already accepts `tMax`.
3. Choose the tree by rule: `InstanceActive` → `variants[activeVariant]`; `PerRay` → `variants[NearestVariant(-d')]`; `StaticTree` → `staticTree`. Convert a hit back with `t = tLocal * scale`.

`C_ray` for a frame is `CompositeTraversalCost(top + instance + local box tests, tri tests)` summed over rays. Normalized `d'` is deliberate: an unnormalized direction would keep `t` equal to world `t`, but it would scale the determinant inside `TriIntersect`, and `design_intent.md` §3.1 warns about fixed epsilons at small scales.

**`BuildCountedSahTree` check.** Its doc says it builds over `in.objectBoxes`. Confirm when implementing that an empty `triangles` span is accepted. If not, build the top-level tree locally with `BinnedSAHSplitter::Evaluate` over the boxes and write nodes in the `CountedNode` preorder form.

**Stage 2, Item 6: Two-level culling.** `QueryCountedTree` on the top-level tree gives visible instances (`top` stats). For each one, query its tree with `LocalFrustum` over `localTriBoxes` (`local` stats). For a plane `n·x + d = 0` and `x = sR x_l + t`:
```text
n_l = Rᵀ n          (still unit)
d_l = (n·t + d) / s
```
`C_cull` per frame is `CompositeCullCost(top) + CompositeCullCost(local)`. Variants have equal triangle sets, so the visible set is the same for every entrant. The cull path uses the active variant for E1, E2, E3, C1 and C2, and `staticTree` for E0. E4 has no per-instance choice, so it is not scored on culling.

**Stage 2, Item 7: `pivb_build` CLI.**
```text
pivb_build --mesh <path> --sha256 <hex> --grid-m 32 --shells 1,2,4 --directions 256 --seed 37 --out <dir>
```
Outputs `bucket.json`, `view_table.csv`, `build_report.json`. Exit 0 OK, 2 bad arguments, 5 parity failure (every variant is checked against brute force on sampled view rays and frusta).

**Stage 2, Item 8: `pivb_bench` CLI.**
```text
pivb_bench --scenes configs/scenes.json --buckets <dir> --policy configs/policy.json --mode full|quick --out <dir>
```
Entrants, all on identical frames:

| Id | Entrant | Role |
|---|---|---|
| E0 | one static SAH tree for all instances | **gate baseline** |
| E1 | camera direction + hysteresis | **gated entrant** (the owner's `selectVariants`) |
| E2 | camera direction + keep cone | reported: does "swap only when needed" pay? |
| E3 | camera direction, nearest, no hysteresis | reported: what hysteresis costs |
| E4 | per-ray nearest | reported: what finer selection would add (ray only) |
| C1 | best single variant for all instances | **gated control:** is any gain simply a better tree? |
| C2 | random fixed variant per instance | control: does the angle mapping matter? |

Paths (each `frames` long, selection state reset per path): slow orbit (30° total), fast orbit (360°), pole crossing, and teleport (a jump every 10 frames). Camera radius = `AutoRadius(scene bounds)`. Rays per frame = `gridM²`.

Per (scene, entrant): `C_ray`, `C_cull`, cost split by level, flips per instance per frame, `nonEmpty` groups per frame, selection time, parity counts. Per scene: variant histogram and bucket bytes next to `N × one tree` bytes (both from measured sizes). Any parity miss exits 5.

**Stage 2, Item 9: Scene set (`configs/scenes.json`, schema `pivb-scenes-v1`, fixed before any run).** Six held-out scenes, 256 instances each, `extentInMeshRadii = 8`, seeds unique per scene:

| Id | Mesh | Layout |
|---|---|---|
| H01 / H02 | `bunny` | `UNIFORM_BOX` / `GAUSSIAN_CLUSTER` |
| H03 / H04 | `high_depth_complexity` | `UNIFORM_BOX` / `GAUSSIAN_CLUSTER` |
| H05 / H06 | `curved_torus` | `UNIFORM_BOX` / `GAUSSIAN_CLUSTER` |

Mesh paths and SHA-256 values are copied from `playground/34_directional_scene_buckets/configs/scenes.json`. `configs/policy.json`: `hysteresisDot 0.03`, `frames 60`, `gridM 64`, `paritySampleEvery 8`, random seed. Quick mode: H01 only, 16 instances, 1 path, 8 frames, `gridM 16`, and a reduced search.

### Stage 3: Verification, Parity & Benchmarking

**Stage 3, Item 1: Unit tests (label `pivb`).**
| Test | Pins |
|---|---|
| `test_view_axes` | 12 unit normals equal to `IcosphereFullSphere(0)`. Of the 66 pairs: 30 at 63.435°, 30 at 116.565°, 6 antipodal. No sampled direction is more than 37.377° from a normal |
| `test_instance_ref` | `v` is invariant to translating and uniformly scaling instance and camera together, and to rotating both together. **Regression for the sketch's bug:** an off-centre mesh gives the direction from the mesh centre. Non-uniform scale is refused. Camera at centre returns false. `sizeof` pinned |
| `test_variant_selector` | Nearest and tie rule. A path oscillating around a cell boundary flips under E3 and does not flip under E1 within the margin. Keep-cone stay and exit. Stable `GroupByVariant` with `nonEmpty ≤ 12`. `SelectVariants` and `GroupByVariant` under `NOSP_EXPECT_NO_ALLOC` |
| `test_bucket_builder` | Same input → identical `bucket.json` bytes. `RebuildBucketFromParams` reproduces each stored score. Every variant has parity with brute force. All variants index the same triangle count. A refused candidate never wins |
| `test_view_table` | Hand-made cost matrices give known `θ_k`, ρ and best single variant, including the empty-prefix case |
| `test_two_level_trace` | **One identity instance gives bit-identical local counts, `t` and `prim` to `TraverseCountedTree`** on the same tree. Mixed variants, static and per-ray rules all equal world-space brute force on a random scene, with differing counts allowed. A closer instance prunes a farther one through `tLocalMax`. `TraceTwoLevel` under `NOSP_EXPECT_NO_ALLOC` |
| `test_two_level_cull` | `LocalFrustum` gives the same signed distance (scaled by 1/s) as the world plane on random points. The per-instance visible set equals `BruteForceIndex::Query` on local boxes with the local frustum. `CullTwoLevel` under `NOSP_EXPECT_NO_ALLOC` |

**Stage 3, Item 2: Flow (`scripts/run_flow.py`, Pipeline declaration).**
| # | Stage | What it does |
|---|---|---|
| 01 | `bucket` | `pivb_build` per mesh. Missing binary or mesh → `Incomplete` |
| 02 | `bench` | `pivb_bench` over the scenes. Parity miss → `StepFailed` |
| 03 | `gate` | The one deciding stage: `ctx.decide_gate(GATE_SPEC.evaluate(rows, expected=6))`. Writes `03_gate/reports/summary.md`. Full runs also copy the summary and CSVs to `.ignore/benchmark_results/per_instance_view_bucket/`; quick runs never publish |

```python
GATE = ("PASS when, on the held-out scenes H01 to H06, per-instance camera-selected variants with hysteresis (E1) "
        "reduce the mean composite ray cost versus one static SAH tree shared by all instances (E0) by at least 5 % "
        "pooled over the six scenes and versus the best single variant shared by all instances (C1) by at least 1 % "
        "pooled over the six scenes, and on every held-out scene E1's mean composite ray cost and mean culling cost "
        "are each no more than 1 % worse than E0.")
GATE_SPEC = GateSpec(
    quantifier="every", unit="held-out scene",
    criteria=(Criterion("pooled_ray_reduction", ">=", 0.05),
              Criterion("pooled_ray_reduction_vs_c1", ">=", 0.01),
              Criterion("ray_worse_frac", "<=", 0.01),
              Criterion("cull_worse_frac", "<=", 0.01)),
    quantifier_phrase="on every held-out scene", min_units=6,
    baseline="E0 static SAH (BuildDefaultSAH, one tree shared by all instances)",
    baseline_nested=True,   # a variant's search can return {Sah, alpha 0, leaf 4}, which IS the static tree
    model_scored=False,
    notes="pooled_ray_reduction = 1 - sum(E1 C_ray) / sum(E0 C_ray), repeated on every row; "
          "pooled_ray_reduction_vs_c1 = 1 - sum(E1 C_ray) / sum(C1 C_ray), repeated on every row; "
          "ray_worse_frac / cull_worse_frac = E1 / E0 - 1 per scene.")
```
**"Switching cost charged" means:** the gate runs along scripted paths with the real hysteresis state, so every frame served by a non-ideal variant pays its measured extra tests. A flip itself performs no box or triangle test and adds nothing to the count; its time is reported.

**Stage 3, Item 3: How to read the verdict (written before any result).** The report must state, next to the verdict:
- **E1 beats E0 by 5 % but not C1 by 1 %:** FAIL. The gain comes from a generally better tree, not per-instance view choice, so that one tree is the useful finding and storing 12 is not justified.
- **E1 close to C2:** the angle mapping adds nothing. `REVIEW` note when within 1 %; it never changes the verdict.
- **Near-zero ceiling in the view table:** the mesh has no view dependence to exploit, whatever the selection rule.
- **PASS:** per-instance view choice is supported on these counted workloads, at the reported memory cost. The report gives bucket bytes beside one tree's bytes, because the gate does not cap memory.

C1 cannot leak held-out data: `bestSingleVariant` is fixed by `pivb_build` from mesh-only directions, before any scene exists. The 1 % bar is the smallest margin this repo treats as meaningful. It is declared here and does not move after a result (rule 4).

**Stage 3, Item 4: README.** Idea, status, gate (rule 4, before any run), entrants, how to run. `run_all.bat` calls the integrity check first and returns the flow's exit code, following idea 35's launcher.

---

## 5. Definite Acceptance Criteria
1. **Build:** `pivb_build`, `pivb_bench` and all tests compile with 0 warnings under MSVC `/W4 /WX`. `ctest -L pivb` passes.
2. **No side effects:** apart from the single root `CMakeLists.txt` block, no file outside `playground/37_per_instance_view_bucket/` changes. Every other idea's `check_integrity.bat --static` line is unchanged.
3. **Zero allocation:** selection, grouping, tracing and culling pass `NOSP_EXPECT_NO_ALLOC`.
4. **Oracle parity:** 100 % against brute force and `BruteForceIndex` on sampled data, for every entrant on every scene. Anything less exits 5 and is an error, not a result.
5. **One copy of partition data:** bucket bytes are the same at any instance count, and `InstanceRef` holds no tree data.
6. **Determinism:** identical `bucket.json` bytes and identical counters across repeated runs.
7. **Flow:** `run_all.bat --quick` runs end to end and writes `"mode": "quick"` (wiring only, rule 5). The first full run reaches a measured PASS or FAIL at the declared gate with integrity OK, or an honest `INCOMPLETE` naming what is missing.
8. **Reported either way:** all seven entrants' costs, level split, flips, groups, selection time, memory, the view-table ceiling and antipodal redundancy.
9. **Evidence location:** full-run reports and CSVs are copied to `.ignore/benchmark_results/per_instance_view_bucket/`, never cited from `build/` or only from `playground/_output/`.

## 6. Decisions Taken (owner delegated these to the agent, 2026-11-02: "do what is logical")
| # | Decision | Taken |
|---|---|---|
| D1 | Onion question (Q1) | E1 is gated; E2 is the measured "swap only when needed" comparison; idea 32's code is not called |
| D2 | Does the gate also require beating the best single tree? | **Yes:** E1 ≥ 1 % pooled ray reduction versus C1. C2 stays reported only |
| D3 | Scene set | Three meshes × two layouts, 256 instances, extent 8 mesh radii |
| D4 | Hysteresis margin | Dot difference 0.03 (about 1.6°), no frame counter, matching the sketch's `pastHysteresis` |
| D5 | Idea index | Done: `doc/ideas/catalog.json` entry added and `tools/docs/build_ideas_docs.py` run. `playground/README.md` no longer has a per-idea table, so it needs no row. Re-run the generator when the flow exists, so the card picks up the declared gate, then drop the catalog's `gate_note` if it only repeats that gate |
