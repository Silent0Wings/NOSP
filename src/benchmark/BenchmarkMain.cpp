// ===========================================================================
// NOSP headless spatial-index benchmark suite (Google Benchmark).
//
// Pure CPU: no InitWindow(), no GPU/RenderTexture work, no windowing. Every
// case completes in a console process, so the suite is headless- and
// CI-safe.
//
// Coverage: for each spatial-index backend and each object count the three
// operations of the SpatialIndex contract are measured separately:
//
//   Build  — constructs the acceleration structure over a deterministic scene
//            (Scenario: UNIFORM_BOX, seed 1337, 50-unit extent);
//   Update — re-applies a fixed, pre-computed sweep of dynamic box updates;
//   Query  — one frustum query per iteration into a pre-reserved output vector
//            (the zero-allocation Query contract).
//
// Backends: BruteForce, UniformGrid, Octree, BVH, PCA, TinyBVH and the three
// Indexicon adapters (KDTree, Quadtree, RTree MBR). NOSPNeuralIndex is
// deliberately absent: it needs ONNX model files at runtime and is therefore
// not headless-safe.
//
// CMake note: this file is excluded from the core source glob in CMakeLists.txt
// (list(FILTER NOSP_CORE_SOURCES EXCLUDE REGEX ".*BenchmarkMain\\.cpp$")) and
// owns main() through BENCHMARK_MAIN(); the configure-time entry-point guard
// rejects any core-glob file that defines main() or includes
// <benchmark/benchmark.h>. Keep this file (and its main()) inside
// src/benchmark/.
// ===========================================================================

#include <benchmark/benchmark.h>

#include "nosp/benchmark/MetricsCollector.hpp"
#include "nosp/benchmark/Scenario.hpp"
// BruteForceIndex, UniformGridIndex, OctreeIndex and BVHIndex are all declared
// in SpatialIndex.hpp — the per-backend headers this file used to include
// (nosp/spatial/BruteForceIndex.hpp etc.) never existed and broke the
// NOSP_BUILD_BENCHMARKS=ON compile.
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/KnnConfidenceGate.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/PCAOrientedIndex.hpp"
#include "nosp/spatial/TinyBVHIndex.hpp"
#include "nosp/spatial/IndexiconAdapters.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <random>
#include <cstring>
#include <limits>
#include <numeric>
#include <chrono>
#include <memory>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::benchmark;
using namespace nosp::spatial;

namespace {

// ---------------------------------------------------------------------------
// Deterministic scene and frustum
// ---------------------------------------------------------------------------

/// Scene half-extent handed to Scenario. One value for every backend and scale
/// keeps the box density comparable across rows of the result table.
constexpr float kSceneExtent = 50.0f;

/// Objects touched by a single Update() sweep. Capped so that the
/// rebuild-on-update backends (PCA, TinyBVH, the Indexicon adapters) keep a
/// bounded per-iteration cost at the largest scale.
constexpr std::size_t kMaxUpdatesPerSweep = 32;

/// Deterministic scene: ScenarioConfig(UNIFORM_BOX, seed 1337) yields the exact
/// same box set on every run and for every backend, which is what makes the
/// per-backend numbers comparable at all.
std::vector<BoundingBox> GenerateBoxes(std::size_t count, float extent) {
    ScenarioConfig cfg{
        .instanceCount = count,
        .distribution = DistributionType::UNIFORM_BOX,
        .seed = 1337ULL,
        .sceneExtent = extent
    };
    Scenario scenario(cfg);
    BoundingBox meshBounds{ Vector3{ -0.5f, -0.5f, -0.5f }, Vector3{ 0.5f, 0.5f, 0.5f } };
    auto instances = scenario.GenerateInstances(meshBounds);

    std::vector<BoundingBox> boxes;
    boxes.reserve(instances.size());
    for (const auto& inst : instances) {
        boxes.push_back(inst.worldBounds);
    }
    return boxes;
}

/// Camera-derived view frustum, identical for every backend and scale, built by
/// the shared nosp::render::MakeFrustumFromCamera (FrustumExtractor.hpp).
Frustum CreateTestFrustum() {
    Camera3D cam{};
    cam.position = Vector3{ 0.0f, 15.0f, 35.0f };
    cam.target   = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up       = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy     = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    return render::MakeFrustumFromCamera(cam, 16.0f / 9.0f, 0.1f, 100.0f);
}

// ---------------------------------------------------------------------------
// Backend descriptors
// ---------------------------------------------------------------------------

/// One tag per backend. The tag fixes the concrete index type at compile time —
/// so the counters can read typed telemetry (TinyBVHIndex::LastQueryStats(),
/// PCAOrientedIndex::Stats()) without a dynamic_cast — and carries the backend
/// name used in the state label. This replaces the string-based CreateBackend()
/// factory the previous free-function benchmarks used: with BENCHMARK_F the
/// backend must be selected at compile time anyway, and a name lookup could
/// silently fall back to BruteForceIndex on a typo.
struct BruteForceTag        { using IndexType = BruteForceIndex;           static constexpr const char* kName = "BruteForce"; };
struct UniformGridTag       { using IndexType = UniformGridIndex;          static constexpr const char* kName = "UniformGrid"; };
struct OctreeTag            { using IndexType = OctreeIndex;               static constexpr const char* kName = "Octree"; };
struct BvhTag               { using IndexType = BVHIndex;                  static constexpr const char* kName = "BVH"; };
struct PcaTag               { using IndexType = PCAOrientedIndex;          static constexpr const char* kName = "PCA"; };
struct TinyBvhTag           { using IndexType = TinyBVHIndex;              static constexpr const char* kName = "TinyBVH"; };
struct IndexiconKdTreeTag   { using IndexType = IndexiconKDTreeIndex;      static constexpr const char* kName = "IndexiconKDTree"; };
struct IndexiconQuadtreeTag { using IndexType = IndexiconQuadtreeIndex;    static constexpr const char* kName = "IndexiconQuadtree"; };
struct IndexiconRTreeTag    { using IndexType = IndexiconRTreeMBRIndex;    static constexpr const char* kName = "IndexiconRTreeMBR"; };

// ---------------------------------------------------------------------------
// Optional telemetry (detected with C++20 concepts)
// ---------------------------------------------------------------------------

/// TinyBVHIndex::LastQueryStats() — per-query traversal counters.
template <class T>
concept HasQueryStats = requires(const T& index) { index.LastQueryStats(); };

/// PCAOrientedIndex::Stats() — per-build structure counters.
template <class T>
concept HasBuildStats = requires(const T& index) { index.Stats().nodeCount; };

/// Traversal telemetry of one backend, normalised to a single schema. Backends
/// that expose no telemetry API stay at 0 so that every row of the console,
/// CSV and JSON output carries the same columns.
struct TraversalCounters {
    double nodesVisited = 0.0;
    double leavesVisited = 0.0;
    double objectsTested = 0.0;
    double nodeCount = 0.0;
};

/// Fills the counters the backend can actually report.
///
/// - TinyBVHStats (nodesVisited/leavesVisited/objectsTested) describes the LAST
///   Query() call, so it must be read after the timed loop.
/// - PCAOrientedIndex::BuildStats().nodeCount is structural and valid as soon as
///   the index has been built.
template <class T>
[[nodiscard]] TraversalCounters ReadTraversalCounters(const T& index) {
    TraversalCounters counters;
    if constexpr (HasQueryStats<T>) {
        const TinyBVHStats stats = index.LastQueryStats();
        counters.nodesVisited = static_cast<double>(stats.nodesVisited);
        counters.leavesVisited = static_cast<double>(stats.leavesVisited);
        counters.objectsTested = static_cast<double>(stats.objectsTested);
    } else if constexpr (HasBuildStats<T>) {
        counters.nodeCount = static_cast<double>(index.Stats().nodeCount);
    }
    return counters;
}

/// Publishes the traversal counters under stable names, zeros included.
void PublishTraversalCounters(const TraversalCounters& counters, ::benchmark::State& state) {
    state.counters["NodesVisited"] = counters.nodesVisited;
    state.counters["LeavesVisited"] = counters.leavesVisited;
    state.counters["ObjectsTested"] = counters.objectsTested;
    state.counters["NodeCount"] = counters.nodeCount;
}

[[nodiscard]] double BytesToMegabytes(std::size_t bytes) {
    return static_cast<double>(bytes) / (1024.0 * 1024.0);
}

// ---------------------------------------------------------------------------
// Fixture
// ---------------------------------------------------------------------------

/// One pre-computed Update() call: object id plus the box to write.
struct UpdateOp {
    std::size_t id = 0;
    BoundingBox bounds{};
};

/// Shared fixture for every spatial-index backend.
///
/// Parameterisation is split deliberately:
///   - the backend is the TEMPLATE argument (compile-time, one fixture subclass
///     per backend — see the BruteForceFixture ... IndexiconRTreeFixture
///     below), which is what lets a case read backend-specific telemetry;
///   - the object count is state.range(0) (runtime, driven by
///     ->RangeMultiplier(10)->Range(1000, 10000)).
///
/// SetUp() runs once per (fixture, object count) pair and therefore outside
/// every timed region: scene generation, index construction, frustum setup and
/// the output-vector reservation never pollute the measurements.
template <class Tag>
class SpatialIndexFixture : public ::benchmark::Fixture {
protected:
    using Backend = typename Tag::IndexType;

    void SetUp(::benchmark::State& state) override {
        const std::size_t requested = static_cast<std::size_t>(state.range(0));
        boxes_ = GenerateBoxes(requested, kSceneExtent);
        count_ = boxes_.size();

        index_ = std::make_unique<Backend>();
        index_->Build(boxes_);
        frustum_ = CreateTestFrustum();

        // Zero-allocation Query contract: reserve to the object count once, here,
        // so no push_back inside the timed loop can ever grow the vector.
        visibleIds_.reserve(count_);

        BuildUpdateWorkload();

        state.SetLabel(std::string(Tag::kName) + " | scene=" +
                       std::to_string(static_cast<int>(kSceneExtent)) + "u");

        if (count_ != requested) {
            // Scenario is deterministic and yields exactly instanceCount boxes;
            // report instead of silently benchmarking a different workload under
            // a benchmark name that still advertises `requested`.
            state.SkipWithError("Scenario::GenerateInstances returned an unexpected object count");
        }
    }

    void TearDown(::benchmark::State&) override {
        index_.reset();
        boxes_.clear();
        updateOps_.clear();
        restoreOps_.clear();
        visibleIds_.clear();
        count_ = 0;
    }

    /// Pre-computes the deterministic Update() workload ONCE, outside every
    /// timed region:
    ///
    ///   updateOps_  — evenly spread ids moved by a deterministic offset;
    ///   restoreOps_ — the same ids written back to their original boxes.
    ///
    /// A timed iteration applies updateOps_ then restoreOps_, so the loop only
    /// ever calls index->Update(...) with pre-computed values, every iteration
    /// performs real mutations (no backend can early-out on an unchanged box)
    /// and every iteration starts and ends on the identical scene, which is what
    /// makes the Update timing repeatable.
    void BuildUpdateWorkload() {
        const std::size_t batch = std::min(count_, kMaxUpdatesPerSweep);
        updateOps_.reserve(batch);
        restoreOps_.reserve(batch);
        for (std::size_t i = 0; i < batch; ++i) {
            const std::size_t id = (i * count_) / batch; // evenly spread, always < count_
            BoundingBox moved = boxes_[id];
            const float shift = 0.1f * static_cast<float>(i + 1); // <= 3.2 units on a 50-unit scene
            moved.min.x += shift;
            moved.max.x += shift;
            moved.min.z -= shift;
            moved.max.z -= shift;

            updateOps_.push_back(UpdateOp{ id, moved });
            restoreOps_.push_back(UpdateOp{ id, boxes_[id] });
        }
    }

    /// Build(): a fresh instance per iteration, so the measurement starts from
    /// an unbuilt object exactly like the free-function benchmark it replaces.
    void RunBuildCase(::benchmark::State& state) {
        // Sampled outside the timed region: MemoryUsage() is a pure size query,
        // so one sample on identical input describes every iteration, and the
        // structure counters (PCA NodeCount) are readable right after Build().
        std::size_t memoryBytes = 0;
        TraversalCounters counters;
        {
            Backend probe;
            probe.Build(boxes_);
            memoryBytes = probe.MemoryUsage();
            // TinyBVH query counters stay 0 here by design: no Query() has run.
            counters = ReadTraversalCounters(probe);
        }

        for (auto _ : state) {
            Backend index;
            index.Build(boxes_);
            ::benchmark::DoNotOptimize(index);
        }

        state.SetItemsProcessed(state.iterations() * static_cast<std::int64_t>(count_));
        state.counters["MemoryMB"] = BytesToMegabytes(memoryBytes);
        state.counters["BytesPerObject"] = count_ > 0
            ? static_cast<double>(memoryBytes) / static_cast<double>(count_)
            : 0.0;
        PublishTraversalCounters(counters, state);
    }

    /// Update(): the pre-computed sweep pair, re-applied verbatim every
    /// iteration. Only index->Update() runs inside the timed loop.
    void RunUpdateCase(::benchmark::State& state) {
        const std::size_t opsPerIteration = updateOps_.size() + restoreOps_.size();

        for (auto _ : state) {
            for (const UpdateOp& op : updateOps_) {
                index_->Update(op.id, op.bounds);
            }
            for (const UpdateOp& op : restoreOps_) {
                index_->Update(op.id, op.bounds);
            }
            ::benchmark::DoNotOptimize(index_.get());
        }

        state.SetItemsProcessed(state.iterations() * static_cast<std::int64_t>(opsPerIteration));
        state.counters["UpdateBatch"] = static_cast<double>(opsPerIteration);
        state.counters["MemoryMB"] = BytesToMegabytes(index_->MemoryUsage());
    }

    /// Query(): one frustum query per iteration into the pre-reserved vector.
    /// visibleIds_ is cleared (capacity is kept, so no allocation) and the
    /// resulting storage pointer is passed through DoNotOptimize so the query
    /// cannot be optimized away.
    void RunQueryCase(::benchmark::State& state) {
        std::size_t totalVisible = 0;
        for (auto _ : state) {
            visibleIds_.clear();
            index_->Query(frustum_, visibleIds_);
            ::benchmark::DoNotOptimize(visibleIds_.data());
            totalVisible += visibleIds_.size();
        }

        const double iterations = static_cast<double>(state.iterations());
        state.SetItemsProcessed(state.iterations() * static_cast<std::int64_t>(count_));
        state.counters["VisibleCount"] = iterations > 0.0
            ? static_cast<double>(totalVisible) / iterations
            : 0.0;
        state.counters["MemoryMB"] = BytesToMegabytes(index_->MemoryUsage());
        // Read AFTER the loop: TinyBVH's counters describe the last Query() and
        // reading them inside the loop would perturb what is being measured.
        PublishTraversalCounters(ReadTraversalCounters(*index_), state);
    }

    std::unique_ptr<Backend> index_;
    std::vector<BoundingBox> boxes_;
    std::vector<UpdateOp> updateOps_;
    std::vector<UpdateOp> restoreOps_;
    std::vector<std::size_t> visibleIds_;
    Frustum frustum_{};
    std::size_t count_ = 0;
};

// One fixture subclass per backend. These must NOT be `final`: BENCHMARK_DEFINE_F
// derives the per-case benchmark class from them.

// --- Baselines and axis-aligned hierarchical backends ----------------------
class BruteForceFixture  : public SpatialIndexFixture<BruteForceTag> {};
class UniformGridFixture : public SpatialIndexFixture<UniformGridTag> {};
class OctreeFixture      : public SpatialIndexFixture<OctreeTag> {};
class BvhFixture         : public SpatialIndexFixture<BvhTag> {};

// --- Non-axis-aligned, tinybvh and Indexicon adapters ---------------------
class PcaFixture               : public SpatialIndexFixture<PcaTag> {};
class TinyBvhFixture           : public SpatialIndexFixture<TinyBvhTag> {};
class IndexiconKdTreeFixture   : public SpatialIndexFixture<IndexiconKdTreeTag> {};
class IndexiconQuadtreeFixture : public SpatialIndexFixture<IndexiconQuadtreeTag> {};
class IndexiconRTreeFixture    : public SpatialIndexFixture<IndexiconRTreeTag> {};

// ---------------------------------------------------------------------------
// Registration
// ---------------------------------------------------------------------------

/// Defines and registers the three contract operations for one backend fixture.
/// A macro keeps the per-backend registrations byte-identical: Build, Update and
/// Query must always carry the same scale range, otherwise comparing backends
/// across rows of the output becomes meaningless.
#define NOSP_BENCHMARK_SPATIAL_CASES(FixtureName)                                          \
    BENCHMARK_DEFINE_F(FixtureName, Build)(::benchmark::State& state) {                    \
        RunBuildCase(state);                                                               \
    }                                                                                      \
    BENCHMARK_REGISTER_F(FixtureName, Build)->RangeMultiplier(10)->Range(1000, 10000);      \
    BENCHMARK_DEFINE_F(FixtureName, Update)(::benchmark::State& state) {                   \
        RunUpdateCase(state);                                                              \
    }                                                                                      \
    BENCHMARK_REGISTER_F(FixtureName, Update)->RangeMultiplier(10)->Range(1000, 10000);     \
    BENCHMARK_DEFINE_F(FixtureName, Query)(::benchmark::State& state) {                    \
        RunQueryCase(state);                                                               \
    }                                                                                      \
    BENCHMARK_REGISTER_F(FixtureName, Query)->RangeMultiplier(10)->Range(1000, 10000)

NOSP_BENCHMARK_SPATIAL_CASES(BruteForceFixture);
NOSP_BENCHMARK_SPATIAL_CASES(UniformGridFixture);
NOSP_BENCHMARK_SPATIAL_CASES(OctreeFixture);
NOSP_BENCHMARK_SPATIAL_CASES(BvhFixture);
NOSP_BENCHMARK_SPATIAL_CASES(PcaFixture);
NOSP_BENCHMARK_SPATIAL_CASES(TinyBvhFixture);
NOSP_BENCHMARK_SPATIAL_CASES(IndexiconKdTreeFixture);
NOSP_BENCHMARK_SPATIAL_CASES(IndexiconQuadtreeFixture);
NOSP_BENCHMARK_SPATIAL_CASES(IndexiconRTreeFixture);

#undef NOSP_BENCHMARK_SPATIAL_CASES

// Latency of the 153-candidate forced-split sweep (3 axes x 51 offsets, one
// reused arena), the figure split_constrained_builder's ctest used to assert
// as a wall-clock budget (test-suite-load-flakiness, `gate-split`). Owned here,
// headless and on demand, on the canonical bunny; the ctest keeps only the
// machine-independent checks. A missing asset is reported, never a pass.
void BM_ForcedSplitSweep153_Bunny(::benchmark::State& state) {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    if (!mesh.ok) {
        state.SkipWithError("SKIPPED (asset missing: external/3d/bunny.obj.txt)");
        return;
    }
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    BoundingBox box{ tris.front().v0, tris.front().v0 };
    for (const Triangle& t : tris) {
        for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
            box.min = { std::min(box.min.x, v.x), std::min(box.min.y, v.y), std::min(box.min.z, v.z) };
            box.max = { std::max(box.max.x, v.x), std::max(box.max.y, v.y), std::max(box.max.z, v.z) };
        }
    }
    const BuildConfig cfg{};
    std::size_t nodes = 0;
    for (auto _ : state) {
        BuildArena arena;  // one arena reused across the 153 builds, as in the ctest
        nodes = 0;
        for (int k = 0; k <= 50; ++k) {
            const float t = static_cast<float>(k) / 50.0f;
            for (int axis = 0; axis < 3; ++axis) {
                const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(
                    tris, SplitPlane::AxisAligned(axis, box, t), cfg, arena);
                nodes += bvh.nodes.size();
            }
        }
        ::benchmark::DoNotOptimize(nodes);
    }
    state.counters["triangles"] = static_cast<double>(tris.size());
    state.counters["nodes_per_sweep"] = static_cast<double>(nodes);
}
BENCHMARK(BM_ForcedSplitSweep153_Bunny)->Unit(::benchmark::kMillisecond);

// depth-sweep-cache-perf-recheck: the 19-candidate view-depth sweep on the
// bunny, scored through the evaluator's own fixed-plane scorer (classify +
// validate + BuildWithSplit + trace 64x64 rays per candidate).
//   arg 0: cache-eligible, the same span every candidate (prim-record hits);
//   arg 1: cache-ineligible, alternating the span with a reversed-order copy
//          of the SAME triangles: identical work, but every lookup misses
//          (the key is the byte content; memcmp exits at the first triangle).
// Run with --benchmark_repetitions=N to get median / min / max / cv.
void BM_DepthSweep19_Bunny(::benchmark::State& state) {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    if (!mesh.ok) {
        state.SkipWithError("SKIPPED (asset missing: external/3d/bunny.obj.txt)");
        return;
    }
    const std::vector<Triangle>& trisA = mesh.mesh.triangles;
    const std::vector<Triangle> trisB(trisA.rbegin(), trisA.rend());
    const bool alternate = state.range(0) == 1;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(trisA);
    const EvaluatorConfig cfg{};
    camera::OrbitParams op;
    op.count = 48;
    const Camera3D cam = camera::OrbitRig::Generate(bounds, op).front().camera;
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
    std::vector<RayHit> hits(rays.size());
    std::vector<std::uint32_t> indices(trisA.size());
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(trisA.size()));
    const ViewDepthInterval interval = ComputeViewDepthInterval(cam, bounds);
    const ViewDepthBand band = ComputeViewDepthBand(interval, trisA, cfg.minTriangleRatio);
    std::vector<float> sweep(19);
    const std::uint32_t nSweep = band.degenerate ? 0u : BuildViewDepthSweep(sweep, 19, band);
    if (nSweep == 0) {
        state.SkipWithError("degenerate view-depth band for the benchmark pose");
        return;
    }
    double composite = 0.0;
    for (auto _ : state) {
        for (std::uint32_t k = 0; k < nSweep; ++k) {
            const std::vector<Triangle>& tris = (alternate && (k & 1u)) ? trisB : trisA;
            const auto s = OptimalSliceEvaluator::ScoreFixedPlane(
                tris, BuildViewDepthSplit(interval, ClampViewDepthT(sweep[k])), rays, hits, indices, arena, cfg);
            composite += s.composite;
        }
        ::benchmark::DoNotOptimize(composite);
    }
    state.counters["candidates"] = static_cast<double>(nSweep);
    state.counters["triangles"] = static_cast<double>(trisA.size());
}
BENCHMARK(BM_DepthSweep19_Bunny)->Arg(0)->Arg(1)->Unit(::benchmark::kMillisecond)
    ->ComputeStatistics("min", [](const std::vector<double>& v) { return *std::min_element(v.begin(), v.end()); })
    ->ComputeStatistics("max", [](const std::vector<double>& v) { return *std::max_element(v.begin(), v.end()); });

// depth-sweep-latency-budget, `real-bunny-remeasure`: offline labelling
// throughput of the 19-candidate view-depth sweep over the 48 dataset poses
// (Fixed orbit, 64x64 rays), with the per-phase split the old synthetic
// breakdown reported. Each phase repeats exactly ScorePlaneOnRays' calls
// (iota + ClassifyTriangles + ValidateSplit / BuildWithSplit / ProfileViewpoint),
// timed separately; ray generation is reported as its own phase.
void BM_DepthSweepThroughput_Bunny48(::benchmark::State& state) {
    using Clock = std::chrono::steady_clock;
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    if (!mesh.ok) {
        state.SkipWithError("SKIPPED (asset missing: external/3d/bunny.obj.txt)");
        return;
    }
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const EvaluatorConfig cfg{};
    camera::OrbitParams op;
    op.count = 48;
    const auto poses = camera::OrbitRig::Generate(bounds, op);
    camera::ViewpointProfilerConfig prof;
    prof.gridResolution = cfg.rayGridResolution;
    prof.aspectRatio = cfg.aspectRatio;
    prof.ct = cfg.ct;
    prof.ci = cfg.ci;
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> indices(tris.size());
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    std::vector<float> sweep(19);

    double tRays = 0, tClassify = 0, tBuild = 0, tTrace = 0;
    std::uint64_t candidates = 0, views = 0, rejected = 0;
    double sink = 0.0;
    auto ms = [](Clock::time_point a, Clock::time_point b) {
        return std::chrono::duration<double, std::milli>(b - a).count();
    };
    for (auto _ : state) {
        for (const auto& pose : poses) {
            auto t0 = Clock::now();
            camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
            hits.assign(rays.size(), RayHit{});
            const ViewDepthInterval interval = ComputeViewDepthInterval(pose.camera, bounds);
            const ViewDepthBand band = ComputeViewDepthBand(interval, tris, cfg.minTriangleRatio);
            const std::uint32_t n = band.degenerate ? 0u : BuildViewDepthSweep(sweep, 19, band);
            tRays += ms(t0, Clock::now());
            ++views;
            for (std::uint32_t k = 0; k < n; ++k) {
                const SplitPlane plane = BuildViewDepthSplit(interval, ClampViewDepthT(sweep[k]));
                auto a = Clock::now();
                std::iota(indices.begin(), indices.end(), 0u);
                std::uint32_t left = 0;
                MeshSplitter::ClassifyTriangles(plane, tris, indices, left);
                const SplitReject rej = MeshSplitter::ValidateSplit(
                    left, static_cast<std::uint32_t>(tris.size()) - left, cfg.minTriangleRatio);
                auto b = Clock::now();
                tClassify += ms(a, b);
                ++candidates;
                if (rej != SplitReject::None) { ++rejected; continue; }
                const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg.buildConfig, arena);
                auto c = Clock::now();
                tBuild += ms(b, c);
                const auto m = camera::ViewpointMetricProfiler::ProfileViewpoint(bvh, tris, rays, hits, prof);
                tTrace += ms(c, Clock::now());
                sink += m.primaryCost;
            }
        }
        ::benchmark::DoNotOptimize(sink);
    }
    const double total = tRays + tClassify + tBuild + tTrace;
    const double scored = static_cast<double>(candidates - rejected);
    state.counters["views_per_s"] = views > 0 ? 1000.0 * double(views) / total : 0.0;
    state.counters["us_per_cand_classify"] = candidates ? 1000.0 * tClassify / double(candidates) : 0.0;
    state.counters["us_per_cand_build"] = scored > 0 ? 1000.0 * tBuild / scored : 0.0;
    state.counters["us_per_cand_trace"] = scored > 0 ? 1000.0 * tTrace / scored : 0.0;
    state.counters["ms_per_view_raygen"] = views ? tRays / double(views) : 0.0;
    state.counters["cands_per_view"] = views ? double(candidates) / double(views) : 0.0;
    state.counters["rejected_frac"] = candidates ? double(rejected) / double(candidates) : 0.0;
}
BENCHMARK(BM_DepthSweepThroughput_Bunny48)->Unit(::benchmark::kMillisecond)->Iterations(1)
    ->ComputeStatistics("min", [](const std::vector<double>& v) { return *std::min_element(v.begin(), v.end()); })
    ->ComputeStatistics("max", [](const std::vector<double>& v) { return *std::max_element(v.begin(), v.end()); });

// The hit-path cost the "exact compare is free" note never measured: one
// std::memcmp of two equal spans, at the bunny span (4,968 triangles, real)
// and at a ~70k-triangle span (SYNTHETIC: a repeated bunny; it bounds the cost,
// it is not a mesh result).
void BM_PrimRecCompare(::benchmark::State& state) {
    const std::size_t n = static_cast<std::size_t>(state.range(0));
    std::vector<Triangle> a(n), b(n);
    for (std::size_t i = 0; i < n; ++i) {
        const float f = static_cast<float>(i);
        a[i] = Triangle{ { f, f + 1.0f, f + 2.0f }, { f + 3.0f, f + 4.0f, f + 5.0f }, { f + 6.0f, f + 7.0f, f + 8.0f } };
    }
    b = a;
    for (auto _ : state) {
        int r = std::memcmp(a.data(), b.data(), n * sizeof(Triangle));
        ::benchmark::DoNotOptimize(r);
    }
    state.SetBytesProcessed(static_cast<std::int64_t>(state.iterations()) * static_cast<std::int64_t>(n * sizeof(Triangle)));
}
BENCHMARK(BM_PrimRecCompare)->Arg(4968)->Arg(70000)->Unit(::benchmark::kMicrosecond)
    ->ComputeStatistics("min", [](const std::vector<double>& v) { return *std::min_element(v.begin(), v.end()); })
    ->ComputeStatistics("max", [](const std::vector<double>& v) { return *std::max_element(v.begin(), v.end()); });

// ---------------------------------------------------------------------------
// bunny-latency-rows (runtime-latency-zero-alloc-bridge): the four measured
// inputs of the refit break-even model, on the canonical bunny.
//   T_infer   BM_BunnyLatency_Infer      Model 2 LUT ONNX, zero-alloc bridge
//   T_build   BM_BunnyLatency_Build      forced-root build into a reused tree
//   T_copyout BM_BunnyLatency_CopyOut    back buffer -> live tree copy
//   T_query   BM_BunnyLatency_Query/i    i = 0 grid, 1 octree, 2 BVH over the
//             bunny's triangle AABBs, 16 orbit frusta per iteration
// DynamicPartitionController::BreakEvenQueries(T_infer, T_build, gain) turns
// these into N_break-even once a per-query gain is known. Record the power
// state with every run (check-power-before-timing).
// ---------------------------------------------------------------------------
BoundingBox BunnyBounds(const std::vector<Triangle>& tris) {
    BoundingBox box{ tris.front().v0, tris.front().v0 };
    for (const Triangle& t : tris) {
        for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
            box.min = { std::min(box.min.x, v.x), std::min(box.min.y, v.y), std::min(box.min.z, v.z) };
            box.max = { std::max(box.max.x, v.x), std::max(box.max.y, v.y), std::max(box.max.z, v.z) };
        }
    }
    return box;
}

void BM_BunnyLatency_Infer(::benchmark::State& state) {
#ifdef NOSP_ENABLE_ONNXRUNTIME
    const std::string model = "assets/neural/nosp_model2_lut.onnx";
    std::unique_ptr<neural::OnnxRuntimeBridge> bridge;
    try {
        bridge = std::make_unique<neural::OnnxRuntimeBridge>(model);
    } catch (const std::exception&) {
        state.SkipWithError("SKIPPED (model missing: run from the repository root)");
        return;
    }
    const std::string input = bridge->GetInputNames().at(0);
    std::vector<std::int64_t> shape = bridge->GetInputShape(input);
    std::size_t inputSize = 1;
    for (std::int64_t& d : shape) {
        if (d < 0) d = 1;
        inputSize *= static_cast<std::size_t>(d);
    }
    std::vector<float> features(inputSize, 0.1f);
    const std::vector<std::string>& outputs = bridge->GetOutputNames();
    std::vector<std::vector<float>> storage(outputs.size());
    std::vector<float*> buffers(outputs.size());
    std::vector<std::size_t> sizes(outputs.size());
    for (std::size_t i = 0; i < outputs.size(); ++i) {
        std::size_t n = 1;
        for (const std::int64_t d : bridge->GetOutputShape(outputs[i])) n *= static_cast<std::size_t>(d < 0 ? 1 : d);
        storage[i].assign(n, 0.0f);
        buffers[i] = storage[i].data();
        sizes[i] = n;
    }
    for (auto _ : state) {
        bool ok = bridge->RunInferenceZeroAllocation(input, features.data(), shape, buffers, sizes);
        ::benchmark::DoNotOptimize(ok);
    }
#else
    state.SkipWithError("SKIPPED (built without ONNX Runtime)");
#endif
}
BENCHMARK(BM_BunnyLatency_Infer)->Unit(::benchmark::kMicrosecond);

void BM_BunnyLatency_Build(::benchmark::State& state) {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    if (!mesh.ok) {
        state.SkipWithError("SKIPPED (asset missing: external/3d/bunny.obj.txt)");
        return;
    }
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    const BoundingBox box = BunnyBounds(tris);
    const BuildConfig cfg{};
    BuildArena arena;
    FlatBVH tree;
    SplitConstrainedBuilder::BuildWithSplit(tris, SplitPlane::AxisAligned(1, box, 0.5f), cfg, arena, tree); // warm
    for (auto _ : state) {
        SplitConstrainedBuilder::BuildWithSplit(tris, SplitPlane::AxisAligned(1, box, 0.5f), cfg, arena, tree);
        ::benchmark::DoNotOptimize(tree.nodes.data());
    }
    state.counters["triangles"] = static_cast<double>(tris.size());
    state.counters["nodes"] = static_cast<double>(tree.nodes.size());
}
BENCHMARK(BM_BunnyLatency_Build)->Unit(::benchmark::kMillisecond);

void BM_BunnyLatency_CopyOut(::benchmark::State& state) {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    if (!mesh.ok) {
        state.SkipWithError("SKIPPED (asset missing: external/3d/bunny.obj.txt)");
        return;
    }
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    BuildArena arena;
    FlatBVH back;
    SplitConstrainedBuilder::BuildWithSplit(tris, SplitPlane::AxisAligned(1, BunnyBounds(tris), 0.5f),
                                            BuildConfig{}, arena, back);
    FlatBVH live = back; // capacity in place, as in a warm controller
    for (auto _ : state) {
        live.nodes.assign(back.nodes.begin(), back.nodes.end());
        live.primIndices.assign(back.primIndices.begin(), back.primIndices.end());
        ::benchmark::DoNotOptimize(live.nodes.data());
    }
}
BENCHMARK(BM_BunnyLatency_CopyOut)->Unit(::benchmark::kMicrosecond);

void BM_BunnyLatency_Query(::benchmark::State& state) {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    if (!mesh.ok) {
        state.SkipWithError("SKIPPED (asset missing: external/3d/bunny.obj.txt)");
        return;
    }
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    std::vector<BoundingBox> boxes;
    boxes.reserve(tris.size());
    for (const Triangle& t : tris) boxes.push_back(BunnyBounds(std::vector<Triangle>{ t }));
    const BoundingBox bounds = BunnyBounds(tris);

    camera::OrbitParams op;
    op.count = 16;
    std::vector<spatial::Frustum> frusta;
    for (const camera::OrbitPose& pose : camera::OrbitRig::Generate(bounds, op)) {
        // The orbit's own FOV frames the whole bunny (a first smoke run saw
        // 16 x 4968 visible = everything), which measures no culling at all;
        // a 10-degree view culls part of the mesh from every pose.
        Camera3D narrow = pose.camera;
        narrow.fovy = 10.0f;
        frusta.push_back(render::MakeFrustumFromCamera(narrow, 16.0f / 9.0f, 0.01f, 100.0f));
    }

    std::unique_ptr<SpatialIndex> index;
    switch (state.range(0)) {
        case 0: index = std::make_unique<UniformGridIndex>(); break;
        case 1: index = std::make_unique<OctreeIndex>(); break;
        default: index = std::make_unique<BVHIndex>(); break;
    }
    index->Build(boxes);
    std::vector<std::size_t> out;
    out.reserve(boxes.size());
    std::size_t visible = 0;
    for (auto _ : state) {
        visible = 0;
        for (const spatial::Frustum& f : frusta) {
            index->Query(f, out);
            visible += out.size();
        }
        ::benchmark::DoNotOptimize(visible);
    }
    state.SetLabel(index->Name());
    state.counters["frusta"] = static_cast<double>(frusta.size());
    state.counters["visible_per_pass"] = static_cast<double>(visible);
}
BENCHMARK(BM_BunnyLatency_Query)->Arg(0)->Arg(1)->Arg(2)->Unit(::benchmark::kMicrosecond);

// The stale-tree baseline of the break-even model (bunny-latency-rows, owner decision
// 2026-11-05: the stale tree is the one from the last refit pose). One iteration traces
// a ray grid at each of 16 orbit views, on one forced-root tree per view:
//   /0 fresh: the tree built for that view (a refit just ran)
//   /1 stale: the tree built for the last refit pose, kRefitAgeDeg of azimuth earlier,
//             the controller's default direction threshold (the oldest tree it still serves)
// The two rows trace the same rays, so BreakEvenFromTreeRows reads stale - fresh as the
// per-query saving. The split for a pose is the cheapest of 9 axis planes on that pose's
// rays: a coarse stand-in for a predictor, picked in setup, outside the timed loop.
void BM_BunnyLatency_TreeQuery(::benchmark::State& state) {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    if (!mesh.ok) {
        state.SkipWithError("SKIPPED (asset missing: external/3d/bunny.obj.txt)");
        return;
    }
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    const BoundingBox bounds = BunnyBounds(tris);
    constexpr std::uint32_t kViews = 16;
    constexpr std::uint32_t kGrid = 32;
    constexpr float kRefitAgeDeg = 15.0f;
    constexpr float kPi = 3.14159265358979f;
    const bool staleTree = state.range(0) != 0;

    const Vector3 c{ (bounds.min.x + bounds.max.x) * 0.5f, (bounds.min.y + bounds.max.y) * 0.5f,
                     (bounds.min.z + bounds.max.z) * 0.5f };
    const float radius = camera::OrbitRig::AutoRadius(bounds, 45.0f, 1.15f);
    const auto cameraAt = [&](float azimuthDeg) {
        const float a = azimuthDeg * kPi / 180.0f;
        const float e = 20.0f * kPi / 180.0f;
        Camera3D cam{};
        cam.position = { c.x + radius * std::cos(e) * std::cos(a), c.y + radius * std::sin(e),
                         c.z + radius * std::cos(e) * std::sin(a) };
        cam.target = c;
        cam.up = { 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = CAMERA_PERSPECTIVE;
        return cam;
    };

    BuildArena arena;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> indices(tris.size());
    const auto bestPlaneFor = [&](const Camera3D& cam) {
        std::vector<Ray> rays;
        camera::ViewpointMetricProfiler::GenerateRayGrid(cam, kGrid, 1.0f, rays, 0);
        hits.assign(rays.size(), RayHit{});
        SplitPlane best = SplitPlane::AxisAligned(1, bounds, 0.5f);
        double bestCost = std::numeric_limits<double>::infinity();
        for (int axis = 0; axis < 3; ++axis) {
            for (const float t : { 0.25f, 0.5f, 0.75f }) {
                const SplitPlane plane = SplitPlane::AxisAligned(axis, bounds, t);
                const OptimalSliceEvaluator::FixedPlaneScore score =
                    OptimalSliceEvaluator::ScoreFixedPlane(tris, plane, rays, hits, indices, arena);
                if (score.valid && score.composite < bestCost) {
                    bestCost = score.composite;
                    best = plane;
                }
            }
        }
        return best;
    };

    std::vector<std::vector<Ray>> rays(kViews);
    std::vector<FlatBVH> trees(kViews);
    for (std::uint32_t v = 0; v < kViews; ++v) {
        const float azimuth = 360.0f * static_cast<float>(v) / static_cast<float>(kViews);
        camera::ViewpointMetricProfiler::GenerateRayGrid(cameraAt(azimuth), kGrid, 1.0f, rays[v], 0);
        const SplitPlane plane = bestPlaneFor(cameraAt(staleTree ? azimuth - kRefitAgeDeg : azimuth));
        SplitConstrainedBuilder::BuildWithSplit(tris, plane, BuildConfig{}, arena, trees[v]);
    }

    float sink = 0.0f;
    for (auto _ : state) {
        for (std::uint32_t v = 0; v < kViews; ++v) {
            for (const Ray& ray : rays[v]) sink += TraverseRay<false>(trees[v], tris, ray, nullptr).t;
        }
        ::benchmark::DoNotOptimize(sink);
    }
    state.SetLabel(staleTree ? "stale tree (last refit pose)" : "fresh tree");
    state.counters["views"] = static_cast<double>(kViews);
    state.counters["rays_per_view"] = static_cast<double>(kGrid * kGrid);
}
BENCHMARK(BM_BunnyLatency_TreeQuery)->Arg(0)->Arg(1)->Unit(::benchmark::kMicrosecond);

// knn-confidence-gate (idea 29, plan Stage 3 Item 3): one KnnConfidenceGate::Decide
// at 4,096 keys, k = range(0). It reports the mean per call (and the max of 5
// repetition means), NOT a p99: the plan's p99 < 5 us acceptance needs per-call
// timing on top of this. SYNTHETIC keys and cost vectors: this times the data
// structure, it is not a gate result.
void BM_KnnConfidenceGateDecide(::benchmark::State& state) {
    using namespace nosp::neural;
    constexpr std::size_t kKeys = 4096;
    std::mt19937 rng(29);
    std::normal_distribution<float> gauss(0.0f, 1.0f);
    std::uniform_real_distribution<float> uni(0.0f, 1.0f);
    std::vector<PoseKey> keys(kKeys);
    std::vector<std::array<float, kKnnGateCandidates>> costs(kKeys);
    std::vector<float> sah(kKeys);
    for (std::size_t i = 0; i < kKeys; ++i) {
        const Vector3 p{ gauss(rng), gauss(rng), gauss(rng) };
        keys[i] = MakePoseKey(Vector3{ p.x * (1.0f + uni(rng)), p.y, p.z }, Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f);
        for (float& c : costs[i]) c = 80.0f + 20.0f * uni(rng);
        sah[i] = 100.0f;
    }
    const PoseKnnIndex index(keys);
    KnnGateThresholds t;
    t.k = static_cast<std::uint32_t>(state.range(0));
    t.agreeMin = 0.9f;
    t.marginMin = 0.2f;
    t.distMax = 1.5f;
    const KnnConfidenceGate gate(index, costs, sah, t);
    std::array<KnnHit, kKnnGateMaxK> scratch{};
    std::size_t q = 0, accepted = 0;
    for (auto _ : state) {
        KnnGateDecision d = gate.Decide(keys[q], std::nullopt, scratch);
        accepted += d.accept ? 1u : 0u;
        ::benchmark::DoNotOptimize(d);
        q = (q + 97) % kKeys;
    }
    state.counters["accepted"] = static_cast<double>(accepted);
}
BENCHMARK(BM_KnnConfidenceGateDecide)->Arg(3)->Arg(5)->Arg(8)->Unit(::benchmark::kMicrosecond)
    ->Repetitions(5)
    ->ComputeStatistics("max", [](const std::vector<double>& v) { return *std::max_element(v.begin(), v.end()); });

} // namespace

#include "nosp/benchmark/AcceptanceGate.hpp"
#include "nosp/benchmark/GateInputs.hpp"
#include <filesystem>
#include <fstream>
#include <cstring>
#include <numeric>
#include <chrono>
#include <iostream>

int main(int argc, char** argv) {
    bool runGate = false;
    std::string gateInputs;
    std::string gateOutDir = ".ignore/benchmark_results";
    std::vector<char*> filteredArgv;
    filteredArgv.reserve(static_cast<size_t>(argc));
    filteredArgv.push_back(argv[0]);

    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--gate") == 0) {
            runGate = true;
        } else if (std::strcmp(argv[i], "--inputs") == 0 && i + 1 < argc) {
            gateInputs = argv[++i];
        } else if (std::strcmp(argv[i], "--gate-out") == 0 && i + 1 < argc) {
            gateOutDir = argv[++i];
        } else {
            filteredArgv.push_back(argv[i]);
        }
    }

    int filteredArgc = static_cast<int>(filteredArgv.size());
    ::benchmark::Initialize(&filteredArgc, filteredArgv.data());
    if (::benchmark::ReportUnrecognizedArguments(filteredArgc, filteredArgv.data())) return 1;
    ::benchmark::RunSpecifiedBenchmarks();
    ::benchmark::Shutdown();

    if (runGate) {
        // performance-acceptance-gate `measured-inputs`: only measured metrics, each
        // traceable to a hashed source file (gate_inputs.json, written by
        // tools/benchmark/collect_gate_inputs.py). Exit 0 PASS, 2 FAIL,
        // 3 INCOMPLETE (a required metric missing), 4 bad inputs.
        if (gateInputs.empty()) {
            std::cerr << "[NOSP] Acceptance gate: --inputs gate_inputs.json is required (measured inputs only; "
                         "see tools/benchmark/collect_gate_inputs.py)\n";
            return 3;
        }
        GateInputMetrics metrics{};
        std::vector<GateInputSource> sources;
        std::string err;
        const GateInputsStatus st = LoadGateInputs(gateInputs, metrics, sources, err);
        if (st != GateInputsStatus::Ok) {
            std::cerr << "[NOSP] Acceptance gate " << (st == GateInputsStatus::Incomplete ? "INCOMPLETE" : "refused")
                      << ": " << err << "\n";
            return st == GateInputsStatus::Incomplete ? 3 : 4;
        }
        AcceptanceThresholds thresholds{};
        const GateVerdict verdict = AcceptanceGate::Evaluate(metrics, thresholds);

        std::error_code ec;
        std::filesystem::create_directories(gateOutDir, ec);
        const std::filesystem::path jsonPath = std::filesystem::path(gateOutDir) / "acceptance_verdict.json";
        const std::filesystem::path mdPath = std::filesystem::path(gateOutDir) / "acceptance_verdict.md";
        (void)AcceptanceGate::ExportVerdictJson(jsonPath, verdict);
        (void)AcceptanceGate::ExportVerdictMarkdown(mdPath, verdict);
        std::ofstream(mdPath, std::ios::binary | std::ios::app) << GateInputsMarkdown(gateInputs, sources);

        std::cout << "[NOSP] Acceptance Gate Verdict: " << (verdict.passed ? "PASS" : "FAIL") << "\n";
        std::cout << "[NOSP] Verdict JSON: " << jsonPath.string() << "\n";
        std::cout << "[NOSP] Verdict Markdown: " << mdPath.string() << "\n";
        return verdict.passed ? 0 : 2;
    }

    return 0;
}
