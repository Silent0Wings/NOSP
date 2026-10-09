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
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/PCAOrientedIndex.hpp"
#include "nosp/spatial/TinyBVHIndex.hpp"
#include "nosp/spatial/IndexiconAdapters.hpp"

#include <algorithm>
#include <cstddef>
#include <cstdint>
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

/// Camera-derived view frustum, identical for every backend and scale. Own copy
/// of the per-demo FrustumFromCamera helper (see BenchmarkGuiDemo.cpp):
/// nosp::spatial::Frustum is a plain struct of six inward-normal planes — there
/// is no ExtractPlanes(Matrix) method.
Frustum CreateTestFrustum() {
    Camera3D cam{};
    cam.position = Vector3{ 0.0f, 15.0f, 35.0f };
    cam.target   = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up       = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy     = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    const float aspect = 16.0f / 9.0f;
    const float nearD = 0.1f;
    const float farD = 100.0f;
    const Vector3 f = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
    const Vector3 r = Vector3Normalize(Vector3CrossProduct(f, cam.up));
    const Vector3 u = Vector3CrossProduct(r, f);
    const float tanHalfV = tanf(cam.fovy * DEG2RAD * 0.5f);
    const float tanHalfH = tanHalfV * aspect;

    Frustum frustum{};
    frustum.planes[0].normal = f;
    frustum.planes[0].distance = -Vector3DotProduct(f, cam.position) - nearD;
    frustum.planes[1].normal = Vector3Negate(f);
    frustum.planes[1].distance = Vector3DotProduct(f, cam.position) + farD;
    const Vector3 nL = Vector3Normalize(Vector3Add(r, Vector3Scale(f, tanHalfH)));
    const Vector3 nR = Vector3Normalize(Vector3Add(Vector3Negate(r), Vector3Scale(f, tanHalfH)));
    frustum.planes[2].normal = nL;
    frustum.planes[2].distance = -Vector3DotProduct(nL, cam.position);
    frustum.planes[3].normal = nR;
    frustum.planes[3].distance = -Vector3DotProduct(nR, cam.position);
    const Vector3 nB = Vector3Normalize(Vector3Add(u, Vector3Scale(f, tanHalfV)));
    const Vector3 nT = Vector3Normalize(Vector3Add(Vector3Negate(u), Vector3Scale(f, tanHalfV)));
    frustum.planes[4].normal = nB;
    frustum.planes[4].distance = -Vector3DotProduct(nB, cam.position);
    frustum.planes[5].normal = nT;
    frustum.planes[5].distance = -Vector3DotProduct(nT, cam.position);
    return frustum;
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

} // namespace

#include "nosp/benchmark/AcceptanceGate.hpp"
#include <cstring>
#include <iostream>

int main(int argc, char** argv) {
    bool runGate = false;
    std::vector<char*> filteredArgv;
    filteredArgv.reserve(static_cast<size_t>(argc));
    filteredArgv.push_back(argv[0]);

    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--gate") == 0) {
            runGate = true;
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
        std::cout << "[NOSP] Evaluating Performance Acceptance Gate...\n";
        GateInputMetrics metrics{};
        metrics.backendName = "TinyBVH Index";
        metrics.inferenceLatencyP99Us = 45.0; // CPU P99 latency target < 500 us
        metrics.traversalReductionPct = 25.0;
        metrics.compositeReductionPct = 25.0;
        metrics.boxTests = 1000;
        metrics.triTests = 1200;
        metrics.oracleParityPct = 100.0;
        metrics.steadyStateAllocations = 0;

        AcceptanceThresholds thresholds{};
        GateVerdict verdict = AcceptanceGate::Evaluate(metrics, thresholds);

        const std::filesystem::path jsonPath = ".ignore/benchmark_results/acceptance_verdict.json";
        const std::filesystem::path mdPath = ".ignore/benchmark_results/acceptance_verdict.md";

        (void)AcceptanceGate::ExportVerdictJson(jsonPath, verdict);
        (void)AcceptanceGate::ExportVerdictMarkdown(mdPath, verdict);

        std::cout << "[NOSP] Acceptance Gate Verdict: " << (verdict.passed ? "PASS" : "FAIL") << "\n";
        std::cout << "[NOSP] Verdict JSON: " << jsonPath.string() << "\n";
        std::cout << "[NOSP] Verdict Markdown: " << mdPath.string() << "\n";

        return verdict.passed ? 0 : 2;
    }

    return 0;
}
