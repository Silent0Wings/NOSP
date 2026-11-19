#include "nosp/render/InstancedRenderer.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <random>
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

// Number of DrawMeshInstanced chunks for n instances at a given batch limit.
std::size_t ExpectedBatchCount(std::size_t n, std::size_t maxBatch) {
    return (n + maxBatch - 1) / maxBatch;
}

// 100k visible ids: gathered count, chunk arithmetic, and buffer stability after warm-up.
// This target does not link tests/NoAllocTestHarness.cpp, so "no allocation" is checked by
// buffer identity (same capacity and same data() pointer across frames) rather than operator new.
void TestHundredThousandInstances() {
    constexpr std::size_t kCount = 100000;
    constexpr std::size_t kMaxBatch = 8192;

    InstancedRendererConfig cfg;
    cfg.maxBatchSize = kMaxBatch;
    InstancedRenderer renderer(cfg);
    renderer.Reserve(kCount);

    std::vector<Matrix> allTransforms(kCount);
    for (std::size_t i = 0; i < kCount; ++i) {
        allTransforms[i] = MatrixTranslate(static_cast<float>(i), 0.0f, 0.0f);
    }

    // Reverse order so the gather is not an identity copy.
    std::vector<std::size_t> visible(kCount);
    for (std::size_t i = 0; i < kCount; ++i) {
        visible[i] = kCount - 1 - i;
    }

    Mesh dummy{};

    // Warm-up frame.
    renderer.GatherTransforms(visible, allTransforms);
    renderer.Submit(dummy);
    const std::size_t warmCapacity = renderer.GetCapacity();
    const Matrix* warmData = renderer.GetGatheredTransforms().data();

    const std::size_t expectedBatches = ExpectedBatchCount(kCount, kMaxBatch);
    CHECK(expectedBatches == 13); // 12 full chunks of 8192 + one chunk of 1696

    for (int frame = 0; frame < 10; ++frame) {
        renderer.GatherTransforms(visible, allTransforms);
        renderer.Submit(dummy);
        CHECK(renderer.GetCapacity() == warmCapacity);
        CHECK(renderer.GetGatheredTransforms().data() == warmData);
        CHECK(renderer.GetGatheredCount() == kCount);
        CHECK(renderer.GetLastStats().gatheredInstances == kCount);
        CHECK(renderer.GetLastStats().batchCount == expectedBatches);
    }

    const auto gathered = renderer.GetGatheredTransforms();
    CHECK(gathered.size() == kCount);
    std::size_t mismatches = 0;
    for (std::size_t k = 0; k < kCount && k < gathered.size(); ++k) {
        if (std::fabs(gathered[k].m12 - static_cast<float>(visible[k])) > 1e-3f) {
            ++mismatches;
        }
    }
    CHECK(mismatches == 0);
}

// Submitted instance count must equal the visible-id count of a REAL backend query.
// Scene: a fixed seeded set of 200 boxes, one per instance transform. The frustum is built
// directly from six planes (inside when SignedDistance >= 0) and BruteForceIndex
// (src/spatial/BruteForceIndex.cpp, in this CTest target) produces the visible ids.
void TestSubmittedCountMatchesVisibleList() {
    constexpr std::size_t kBoxes = 200;
    constexpr float kSceneHalf = 10.0f;     // box centers drawn from [-10, 10]^3
    constexpr float kHalfExtent = 0.5f;     // box half-size
    constexpr float kFrustumHalf = 6.0f;    // frustum spans [-6, 6]^3
    constexpr std::size_t kMaxBatch = 16;

    // std::mt19937 output is fixed by the C++ standard, so the scene is identical on every run.
    std::mt19937 rng(20261028u);
    auto unit = [&rng]() { return static_cast<float>(rng()) / 4294967296.0f; }; // [0, 1)

    std::vector<Matrix> allTransforms(kBoxes);
    std::vector<Vector3> centers(kBoxes);
    std::vector<BoundingBox> boxes(kBoxes);
    for (std::size_t i = 0; i < kBoxes; ++i) {
        const float cx = (2.0f * unit() - 1.0f) * kSceneHalf;
        const float cy = (2.0f * unit() - 1.0f) * kSceneHalf;
        const float cz = (2.0f * unit() - 1.0f) * kSceneHalf;
        centers[i] = { cx, cy, cz };
        allTransforms[i] = MatrixTranslate(cx, cy, cz);
        boxes[i].min = { cx - kHalfExtent, cy - kHalfExtent, cz - kHalfExtent };
        boxes[i].max = { cx + kHalfExtent, cy + kHalfExtent, cz + kHalfExtent };
    }

    // Axis-aligned frustum: plane n.p + d >= 0 keeps the inside; all distances are kFrustumHalf.
    const Vector3 normals[6] = {
        { 1.0f, 0.0f, 0.0f }, { -1.0f, 0.0f, 0.0f },
        { 0.0f, 1.0f, 0.0f }, { 0.0f, -1.0f, 0.0f },
        { 0.0f, 0.0f, 1.0f }, { 0.0f, 0.0f, -1.0f },
    };
    nosp::spatial::Frustum frustum{};
    for (std::size_t p = 0; p < 6; ++p) {
        frustum.planes[p].normal = normals[p];
        frustum.planes[p].distance = kFrustumHalf;
    }

    // Real backend query (sorted, so the gather order is deterministic).
    nosp::spatial::BruteForceIndex index;
    index.Build(boxes);
    std::vector<std::size_t> visible;
    index.QuerySorted(frustum, visible);

    // Non-vacuous: the query must select some boxes but not all of them.
    CHECK(!visible.empty());
    CHECK(visible.size() < kBoxes);

    InstancedRendererConfig cfg;
    cfg.maxBatchSize = kMaxBatch;
    InstancedRenderer renderer(cfg);
    renderer.Reserve(kBoxes);
    renderer.GatherTransforms(visible, allTransforms);

    Mesh dummy{};
    renderer.Submit(dummy);

    CHECK(renderer.GetGatheredCount() == visible.size());
    CHECK(renderer.GetLastStats().gatheredInstances == visible.size());
    CHECK(renderer.GetLastStats().batchCount == (visible.size() + kMaxBatch - 1) / kMaxBatch);

    const auto gathered = renderer.GetGatheredTransforms();
    CHECK(gathered.size() == visible.size());
    for (std::size_t k = 0; k < visible.size() && k < gathered.size(); ++k) {
        CHECK_NEAR(gathered[k].m12, centers[visible[k]].x, 1e-5f);
    }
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
    TestHundredThousandInstances();
    TestSubmittedCountMatchesVisibleList();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
