#include <benchmark/benchmark.h>

#include "nosp/benchmark/MetricsCollector.hpp"
#include "nosp/benchmark/Scenario.hpp"
#include "nosp/spatial/BruteForceIndex.hpp"
#include "nosp/spatial/UniformGridIndex.hpp"
#include "nosp/spatial/OctreeIndex.hpp"
#include "nosp/spatial/BVHIndex.hpp"
#include "nosp/spatial/PCAOrientedIndex.hpp"

#include <memory>
#include <vector>

using namespace nosp;
using namespace nosp::benchmark;
using namespace nosp::spatial;

namespace {

std::unique_ptr<SpatialIndex> CreateBackend(const std::string& name) {
    if (name == "BruteForce") return std::make_unique<BruteForceIndex>();
    if (name == "UniformGrid") return std::make_unique<UniformGridIndex>();
    if (name == "Octree") return std::make_unique<OctreeIndex>();
    if (name == "BVH") return std::make_unique<BVHIndex>();
    if (name == "PCA") return std::make_unique<PCAOrientedIndex>();
    return std::make_unique<BruteForceIndex>();
}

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

Frustum CreateTestFrustum() {
    Camera3D cam = { 0 };
    cam.position = Vector3{ 0.0f, 15.0f, 35.0f };
    cam.target   = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up       = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy     = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    Matrix view = MatrixLookAt(cam.position, cam.target, cam.up);
    Matrix proj = MatrixPerspective(cam.fovy * DEG2RAD, 16.0f / 9.0f, 0.1f, 100.0f);
    Matrix viewProj = MatrixMultiply(view, proj);

    Frustum frustum;
    frustum.ExtractPlanes(viewProj);
    return frustum;
}

} // namespace

static void BM_SpatialIndex_Build(benchmark::State& state, const std::string& backendName) {
    const auto count = static_cast<std::size_t>(state.range(0));
    auto boxes = GenerateBoxes(count, 50.0f);

    for (auto _ : state) {
        auto index = CreateBackend(backendName);
        index->Build(boxes);
        benchmark::DoNotOptimize(index);
    }

    state.SetItemsProcessed(state.iterations() * count);
}

static void BM_SpatialIndex_Query(benchmark::State& state, const std::string& backendName) {
    const auto count = static_cast<std::size_t>(state.range(0));
    auto boxes = GenerateBoxes(count, 50.0f);

    auto index = CreateBackend(backendName);
    index->Build(boxes);
    Frustum frustum = CreateTestFrustum();

    std::vector<std::size_t> visibleIds;
    visibleIds.reserve(count);

    std::size_t totalVisible = 0;
    for (auto _ : state) {
        visibleIds.clear();
        index->Query(frustum, visibleIds);
        benchmark::DoNotOptimize(visibleIds.data());
        totalVisible += visibleIds.size();
    }

    state.SetItemsProcessed(state.iterations() * count);
    state.counters["VisibleCount"] = static_cast<double>(totalVisible) / static_cast<double>(state.iterations());
    state.counters["MemoryMB"] = static_cast<double>(index->MemoryUsage()) / (1024.0 * 1024.0);
}

BENCHMARK_CAPTURE(BM_SpatialIndex_Build, BruteForce, "BruteForce")->RangeMultiplier(10)->Range(1000, 10000);
BENCHMARK_CAPTURE(BM_SpatialIndex_Build, UniformGrid, "UniformGrid")->RangeMultiplier(10)->Range(1000, 10000);
BENCHMARK_CAPTURE(BM_SpatialIndex_Build, Octree, "Octree")->RangeMultiplier(10)->Range(1000, 10000);
BENCHMARK_CAPTURE(BM_SpatialIndex_Build, BVH, "BVH")->RangeMultiplier(10)->Range(1000, 10000);
BENCHMARK_CAPTURE(BM_SpatialIndex_Build, PCA, "PCA")->RangeMultiplier(10)->Range(1000, 10000);

BENCHMARK_CAPTURE(BM_SpatialIndex_Query, BruteForce, "BruteForce")->RangeMultiplier(10)->Range(1000, 10000);
BENCHMARK_CAPTURE(BM_SpatialIndex_Query, UniformGrid, "UniformGrid")->RangeMultiplier(10)->Range(1000, 10000);
BENCHMARK_CAPTURE(BM_SpatialIndex_Query, Octree, "Octree")->RangeMultiplier(10)->Range(1000, 10000);
BENCHMARK_CAPTURE(BM_SpatialIndex_Query, BVH, "BVH")->RangeMultiplier(10)->Range(1000, 10000);
BENCHMARK_CAPTURE(BM_SpatialIndex_Query, PCA, "PCA")->RangeMultiplier(10)->Range(1000, 10000);

BENCHMARK_MAIN();
