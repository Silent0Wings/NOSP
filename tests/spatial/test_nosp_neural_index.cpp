#include "nosp/spatial/NOSPNeuralIndex.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <vector>

using nosp::spatial::BruteForceIndex;
using nosp::spatial::Frustum;
using nosp::spatial::FrustumPlane;
using nosp::spatial::NOSPNeuralIndex;
using nosp::SpatialSplit;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

// Frustum plane helper
Frustum MakeBoxFrustum(Vector3 center, float halfExt) {
    Frustum f;
    // Left (+X normal, distance halfExt)
    f.planes[0] = FrustumPlane{ { 1.0f, 0.0f, 0.0f }, -(center.x - halfExt) };
    // Right (-X normal)
    f.planes[1] = FrustumPlane{ { -1.0f, 0.0f, 0.0f }, center.x + halfExt };
    // Bottom (+Y normal)
    f.planes[2] = FrustumPlane{ { 0.0f, 1.0f, 0.0f }, -(center.y - halfExt) };
    // Top (-Y normal)
    f.planes[3] = FrustumPlane{ { 0.0f, -1.0f, 0.0f }, center.y + halfExt };
    // Near (+Z normal)
    f.planes[4] = FrustumPlane{ { 0.0f, 0.0f, 1.0f }, -(center.z - halfExt) };
    // Far (-Z normal)
    f.planes[5] = FrustumPlane{ { 0.0f, 0.0f, -1.0f }, center.z + halfExt };
    return f;
}

std::vector<BoundingBox> GenerateRandomScene(std::size_t count, std::uint32_t seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> posDist(-40.0f, 40.0f);
    std::uniform_real_distribution<float> sizeDist(0.5f, 3.0f);

    std::vector<BoundingBox> boxes(count);
    for (std::size_t i = 0; i < count; ++i) {
        float cx = posDist(rng);
        float cy = posDist(rng);
        float cz = posDist(rng);
        float sx = sizeDist(rng);
        float sy = sizeDist(rng);
        float sz = sizeDist(rng);

        boxes[i] = BoundingBox{
            Vector3{ cx - sx, cy - sy, cz - sz },
            Vector3{ cx + sx, cy + sy, cz + sz }
        };
    }
    return boxes;
}

void TestOracleParity() {
    auto boxes = GenerateRandomScene(150, 42);

    BruteForceIndex oracle;
    oracle.Build(boxes);

    NOSPNeuralIndex nospIndex;
    nospIndex.Build(boxes);

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> nospVisible;
    oracleVisible.reserve(boxes.size());
    nospVisible.reserve(boxes.size());

    std::mt19937 rng(1337);
    std::uniform_real_distribution<float> centerDist(-35.0f, 35.0f);
    std::uniform_real_distribution<float> extentDist(5.0f, 25.0f);
    std::uniform_real_distribution<float> splitOffsetDist(0.05f, 0.95f);
    std::uniform_int_distribution<int> axisDist(0, 2);

    // Test across 500 different frustums and dynamic split planes
    for (int i = 0; i < 500; ++i) {
        Vector3 center = { centerDist(rng), centerDist(rng), centerDist(rng) };
        float halfExt = extentDist(rng);
        Frustum f = MakeBoxFrustum(center, halfExt);

        // Dynamically perturb the split plane
        SpatialSplit split{ axisDist(rng), splitOffsetDist(rng) };
        nospIndex.SetSplit(split);

        oracle.Query(f, oracleVisible);
        nospIndex.Query(f, nospVisible);

        CHECK(oracleVisible.size() == nospVisible.size());
        if (oracleVisible.size() == nospVisible.size()) {
            bool matches = std::equal(oracleVisible.begin(), oracleVisible.end(), nospVisible.begin());
            CHECK(matches);
        }
    }
}

void TestIViewDependentInterface() {
    auto boxes = GenerateRandomScene(50, 999);
    NOSPNeuralIndex nospIndex;
    nospIndex.Build(boxes);

    Camera3D cam{};
    cam.position = { 0.0f, 50.0f, 0.0f }; // Looking down Y axis
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.up = { 0.0f, 0.0f, 1.0f };
    cam.fovy = 45.0f;

    nospIndex.SetView(cam);
    // Dominant forward axis is Y (axis 1)
    CHECK(nospIndex.GetActiveSplit().axis == 1);

    // Manual split override
    nospIndex.SetSplit({ 0, 0.3f });
    CHECK(nospIndex.GetActiveSplit().axis == 0);
    CHECK(nospIndex.GetActiveSplit().offset == 0.3f);
    CHECK(nospIndex.GetLeftCount() > 0);
    CHECK(nospIndex.GetRightCount() > 0);
}

void TestSubvolumeRejection() {
    // Left cluster: X in [-30, -10]
    // Right cluster: X in [10, 30]
    std::vector<BoundingBox> boxes = {
        { { -25.0f, -2.0f, -2.0f }, { -20.0f, 2.0f, 2.0f } },
        { { -18.0f, -2.0f, -2.0f }, { -12.0f, 2.0f, 2.0f } },
        { { 12.0f, -2.0f, -2.0f }, { 18.0f, 2.0f, 2.0f } },
        { { 20.0f, -2.0f, -2.0f }, { 25.0f, 2.0f, 2.0f } }
    };

    NOSPNeuralIndex nospIndex;
    nospIndex.Build(boxes);
    nospIndex.SetSplit({ 0, 0.5f }); // Split around X=0

    // Frustum covering only X in [5, 35]
    Frustum f = MakeBoxFrustum({ 20.0f, 0.0f, 0.0f }, 15.0f);

    std::vector<std::size_t> visible;
    nospIndex.Query(f, visible);

    CHECK(visible.size() == 2);
    CHECK(visible[0] == 2);
    CHECK(visible[1] == 3);
}

void TestDynamicUpdate() {
    auto boxes = GenerateRandomScene(20, 123);
    BruteForceIndex oracle;
    oracle.Build(boxes);

    NOSPNeuralIndex nospIndex;
    nospIndex.Build(boxes);

    // Relocate box 0 to opposite side
    BoundingBox newBox{ { 100.0f, 100.0f, 100.0f }, { 105.0f, 105.0f, 105.0f } };
    oracle.Update(0, newBox);
    nospIndex.Update(0, newBox);

    Frustum f = MakeBoxFrustum({ 102.5f, 102.5f, 102.5f }, 10.0f);

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> nospVisible;
    oracle.Query(f, oracleVisible);
    nospIndex.Query(f, nospVisible);

    CHECK(oracleVisible.size() == 1);
    CHECK(nospVisible.size() == 1);
    CHECK(nospVisible[0] == 0);
}

void TestEmptyAndDegenerateScenes() {
    NOSPNeuralIndex nospIndex;
    std::vector<BoundingBox> empty;
    nospIndex.Build(empty);

    Frustum f = MakeBoxFrustum({ 0.0f, 0.0f, 0.0f }, 10.0f);
    std::vector<std::size_t> visible;
    nospIndex.Query(f, visible);

    CHECK(visible.empty());
    CHECK(nospIndex.MemoryUsage() > 0);
    CHECK(nospIndex.Name() != nullptr);
}

} // namespace

int main() {
    std::printf("Running nosp neural index unit tests...\n");

    TestOracleParity();
    TestIViewDependentInterface();
    TestSubvolumeRejection();
    TestDynamicUpdate();
    TestEmptyAndDegenerateScenes();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
