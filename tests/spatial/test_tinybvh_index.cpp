#include "nosp/spatial/TinyBVHIndex.hpp"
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
using nosp::spatial::TinyBVHIndex;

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

Frustum MakeBoxFrustum(Vector3 center, float halfExt) {
    Frustum f;
    f.planes[0] = FrustumPlane{ { 1.0f, 0.0f, 0.0f }, -(center.x - halfExt) };
    f.planes[1] = FrustumPlane{ { -1.0f, 0.0f, 0.0f }, center.x + halfExt };
    f.planes[2] = FrustumPlane{ { 0.0f, 1.0f, 0.0f }, -(center.y - halfExt) };
    f.planes[3] = FrustumPlane{ { 0.0f, -1.0f, 0.0f }, center.y + halfExt };
    f.planes[4] = FrustumPlane{ { 0.0f, 0.0f, 1.0f }, -(center.z - halfExt) };
    f.planes[5] = FrustumPlane{ { 0.0f, 0.0f, -1.0f }, center.z + halfExt };
    return f;
}

std::vector<BoundingBox> GenerateRandomScene(std::size_t count, std::uint32_t seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> posDist(-50.0f, 50.0f);
    std::uniform_real_distribution<float> sizeDist(0.5f, 4.0f);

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
    auto boxes = GenerateRandomScene(120, 777);

    BruteForceIndex oracle;
    oracle.Build(boxes);

    TinyBVHIndex bvhIndex;
    bvhIndex.Build(boxes);

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> bvhVisible;
    oracleVisible.reserve(boxes.size());
    bvhVisible.reserve(boxes.size());

    std::mt19937 rng(888);
    std::uniform_real_distribution<float> centerDist(-40.0f, 40.0f);
    std::uniform_real_distribution<float> extentDist(5.0f, 30.0f);

    for (int i = 0; i < 400; ++i) {
        Vector3 center = { centerDist(rng), centerDist(rng), centerDist(rng) };
        float halfExt = extentDist(rng);
        Frustum f = MakeBoxFrustum(center, halfExt);

        oracle.Query(f, oracleVisible);
        bvhIndex.Query(f, bvhVisible);

        CHECK(oracleVisible.size() == bvhVisible.size());
        if (oracleVisible.size() == bvhVisible.size()) {
            bool matches = std::equal(oracleVisible.begin(), oracleVisible.end(), bvhVisible.begin());
            CHECK(matches);
        }
    }
}

void TestDynamicUpdate() {
    auto boxes = GenerateRandomScene(30, 543);
    BruteForceIndex oracle;
    oracle.Build(boxes);

    TinyBVHIndex bvhIndex;
    bvhIndex.Build(boxes);

    // Update object 5 to far position
    BoundingBox newBox{ { 200.0f, 200.0f, 200.0f }, { 205.0f, 205.0f, 205.0f } };
    oracle.Update(5, newBox);
    bvhIndex.Update(5, newBox);

    Frustum f = MakeBoxFrustum({ 202.5f, 202.5f, 202.5f }, 10.0f);

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> bvhVisible;
    oracle.Query(f, oracleVisible);
    bvhIndex.Query(f, bvhVisible);

    CHECK(oracleVisible.size() == 1);
    CHECK(bvhVisible.size() == 1);
    CHECK(bvhVisible[0] == 5);
}

void TestEmptyScene() {
    TinyBVHIndex bvhIndex;
    std::vector<BoundingBox> empty;
    bvhIndex.Build(empty);

    Frustum f = MakeBoxFrustum({ 0.0f, 0.0f, 0.0f }, 10.0f);
    std::vector<std::size_t> visible;
    bvhIndex.Query(f, visible);

    CHECK(visible.empty());
    CHECK(bvhIndex.MemoryUsage() > 0);
    CHECK(bvhIndex.Name() != nullptr);
}

} // namespace

int main() {
    std::printf("Running nosp tinybvh index unit tests...\n");

    TestOracleParity();
    TestDynamicUpdate();
    TestEmptyScene();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
