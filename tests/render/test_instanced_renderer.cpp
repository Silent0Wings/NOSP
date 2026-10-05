#include "nosp/render/InstancedRenderer.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>

using nosp::render::InstancedRenderer;
using nosp::render::InstancedRendererConfig;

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

#define CHECK_NEAR(a, b, eps)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (std::fabs((a) - (b)) > (eps)) {                                          \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: |%f - %f| > %f\n",                      \
                         __FILE__, __LINE__, static_cast<double>(a),                 \
                         static_cast<double>(b), static_cast<double>(eps));          \
        }                                                                            \
    } while (0)

void TestCapacityAndReservation() {
    InstancedRendererConfig cfg;
    cfg.initialCapacity = 256;
    InstancedRenderer renderer(cfg);

    CHECK(renderer.GetCapacity() >= 256);
    CHECK(renderer.GetGatheredCount() == 0);

    renderer.Reserve(4096);
    CHECK(renderer.GetCapacity() >= 4096);
}

void TestGatherTransforms() {
    InstancedRenderer renderer;
    renderer.Reserve(100);

    std::vector<Matrix> allTransforms(50);
    for (std::size_t i = 0; i < 50; ++i) {
        allTransforms[i] = MatrixTranslate(static_cast<float>(i), 0.0f, 0.0f);
    }

    std::vector<std::size_t> visible = { 4, 12, 25, 39, 999 }; // 999 is invalid/out-of-bounds
    renderer.GatherTransforms(visible, allTransforms);

    CHECK(renderer.GetGatheredCount() == 4);
    auto gathered = renderer.GetGatheredTransforms();
    CHECK(gathered.size() == 4);

    CHECK_NEAR(gathered[0].m12, 4.0f, 1e-5f);
    CHECK_NEAR(gathered[1].m12, 12.0f, 1e-5f);
    CHECK_NEAR(gathered[2].m12, 25.0f, 1e-5f);
    CHECK_NEAR(gathered[3].m12, 39.0f, 1e-5f);
}

void TestChunkingLogic() {
    InstancedRendererConfig cfg;
    cfg.initialCapacity = 100;
    cfg.maxBatchSize = 10;
    InstancedRenderer renderer(cfg);

    std::vector<Matrix> transforms(25);
    for (std::size_t i = 0; i < 25; ++i) {
        transforms[i] = MatrixIdentity();
    }
    renderer.SetTransforms(transforms);

    CHECK(renderer.GetGatheredCount() == 25);

    Mesh dummyMesh{};
    renderer.Submit(dummyMesh);

    const auto& stats = renderer.GetLastStats();
    CHECK(stats.gatheredInstances == 25);
    CHECK(stats.batchCount == 3); // 10 + 10 + 5
}

void TestZeroAllocationDuringHotPath() {
    InstancedRenderer renderer;
    const std::size_t reservedCap = 5000;
    renderer.Reserve(reservedCap);

    std::vector<Matrix> allTransforms(1000, MatrixIdentity());
    std::vector<std::size_t> visible(800);
    for (std::size_t i = 0; i < 800; ++i) {
        visible[i] = i;
    }

    const std::size_t initialCap = renderer.GetCapacity();

    // 100 frames simulation
    for (int frame = 0; frame < 100; ++frame) {
        renderer.GatherTransforms(visible, allTransforms);
        CHECK(renderer.GetGatheredCount() == 800);
        CHECK(renderer.GetCapacity() == initialCap); // No reallocation
    }
}

void TestMoveSemanticsAndRAII() {
    InstancedRenderer renderer1;
    renderer1.Reserve(1024);

    std::vector<Matrix> transforms = { MatrixIdentity(), MatrixIdentity() };
    renderer1.SetTransforms(transforms);
    CHECK(renderer1.GetGatheredCount() == 2);

    InstancedRenderer renderer2(std::move(renderer1));
    CHECK(renderer2.GetGatheredCount() == 2);
    CHECK(renderer2.GetCapacity() >= 1024);

    InstancedRenderer renderer3;
    renderer3 = std::move(renderer2);
    CHECK(renderer3.GetGatheredCount() == 2);
}

void TestHeadlessSubmissionSafety() {
    InstancedRenderer renderer;
    Mesh dummy{};
    renderer.Submit(dummy); // empty
    CHECK(renderer.GetLastStats().gatheredInstances == 0);
    CHECK(renderer.GetLastStats().batchCount == 0);

    std::vector<Matrix> single = { MatrixIdentity() };
    renderer.SetTransforms(single);
    renderer.Submit(dummy);
    CHECK(renderer.GetLastStats().gatheredInstances == 1);
    CHECK(renderer.GetLastStats().batchCount == 1);
}

} // namespace

int main() {
    std::printf("Running nosp instanced renderer unit tests...\n");

    TestCapacityAndReservation();
    TestGatherTransforms();
    TestChunkingLogic();
    TestZeroAllocationDuringHotPath();
    TestMoveSemanticsAndRAII();
    TestHeadlessSubmissionSafety();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
