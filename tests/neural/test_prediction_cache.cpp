#include "nosp/neural/PredictionCache.hpp"
#include "../NoAllocTestHarness.hpp"

#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <vector>

using nosp::SpatialSplit;
using nosp::neural::PredictionCache;
using nosp::neural::QuantizationConfig;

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

Camera3D MakePose(float x, float y, float z) {
    return Camera3D{ Vector3{ x, y, z }, Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 1.0f, 0.0f },
                     45.0f, CAMERA_PERSPECTIVE };
}

void TestHashKeyProperties() {
    PredictionCache cache;

    Camera3D c1{ Vector3{ 10.0f, 5.0f, 10.0f }, Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 1.0f, 0.0f }, 45.0f, CAMERA_PERSPECTIVE };
    Camera3D c2 = c1;

    std::uint64_t h1 = cache.ComputeHashKey(c1);
    std::uint64_t h2 = cache.ComputeHashKey(c2);
    CHECK(h1 == h2);

    Camera3D c3 = c1;
    c3.position.x += 10.0f; // Significant translation
    std::uint64_t h3 = cache.ComputeHashKey(c3);
    CHECK(h1 != h3);
}

void TestInsertAndLookup() {
    PredictionCache cache;

    Camera3D cam{ Vector3{ 15.0f, 2.0f, 15.0f }, Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 1.0f, 0.0f }, 45.0f, CAMERA_PERSPECTIVE };

    SpatialSplit splitOut{};
    float confOut = 0.0f;

    // Initially empty -> miss
    CHECK(!cache.Lookup(cam, splitOut, confOut));
    CHECK(cache.GetTelemetry().misses == 1);
    CHECK(cache.GetTelemetry().hits == 0);

    // Insert split
    SpatialSplit insertSplit{ .axis = 2, .offset = 0.72f };
    cache.Insert(cam, insertSplit, 0.85f);
    CHECK(cache.GetTelemetry().insertions == 1);

    // Exact lookup -> hit
    CHECK(cache.Lookup(cam, splitOut, confOut));
    CHECK(cache.GetTelemetry().hits == 1);
    CHECK(splitOut.axis == 2);
    CHECK_NEAR(splitOut.offset, 0.72f, 1e-6f);
    CHECK_NEAR(confOut, 0.85f, 1e-6f);

    // Sub-voxel micro perturbation (< 0.05 * 1.0) -> still hit!
    Camera3D microPerturbed = cam;
    microPerturbed.position.x += 0.005f;
    CHECK(cache.Lookup(microPerturbed, splitOut, confOut));
    CHECK(cache.GetTelemetry().hits == 2);

    // Far away camera -> miss
    Camera3D farCam = cam;
    farCam.position.x += 20.0f;
    CHECK(!cache.Lookup(farCam, splitOut, confOut));
    CHECK(cache.GetTelemetry().misses == 2);
}

void TestCameraDirtyCheck() {
    PredictionCache cache;

    Camera3D cam{ Vector3{ 5.0f, 5.0f, 5.0f }, Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 1.0f, 0.0f }, 45.0f, CAMERA_PERSPECTIVE };

    // Initially dirty because no previous camera
    CHECK(cache.IsCameraDirty(cam));

    cache.UpdateLastCamera(cam);
    // Immediately after update: not dirty
    CHECK(!cache.IsCameraDirty(cam));

    // Large move -> dirty
    Camera3D movedCam = cam;
    movedCam.position.x += 2.0f;
    CHECK(cache.IsCameraDirty(movedCam));

    // Micro move below threshold (0.01 < 0.05) -> not dirty
    Camera3D microCam = cam;
    microCam.position.x += 0.01f;
    CHECK(!cache.IsCameraDirty(microCam));
}

void TestClear() {
    PredictionCache cache;
    Camera3D cam{ Vector3{ 5.0f, 5.0f, 5.0f }, Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 1.0f, 0.0f }, 45.0f, CAMERA_PERSPECTIVE };
    cache.Insert(cam, SpatialSplit{ .axis = 0, .offset = 0.5f }, 0.9f);

    SpatialSplit s; float c;
    CHECK(cache.Lookup(cam, s, c));

    cache.Clear();
    CHECK(!cache.Lookup(cam, s, c));
    CHECK(cache.GetTelemetry().hits == 0);
    CHECK(cache.GetTelemetry().lookups == 1);
}

/// heuristic-cache-validity-audit, adversarial: entries keyed under one
/// quantization must not answer lookups after SetConfig() changes it. Pose A
/// at x = 1 with step 0.05 and pose B at x = 2 with step 0.1 both quantize to
/// qx = 20 with the same view direction, so they share one key; without an
/// invalidation B silently receives A's split.
/// Red-proved 2026-10-14 against the pre-fix code (SetConfig assigned the
/// config only); the failing output is recorded in plan_heuristic_cache_validity_audit.md.
void TestConfigChangeInvalidates() {
    QuantizationConfig coarse{};
    coarse.sceneRadius = 1.0f;   // step = 0.05 * 1 = 0.05
    PredictionCache cache(coarse);

    const Camera3D poseA{ Vector3{ 1.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 0.0f, 0.0f },
                          Vector3{ 0.0f, 1.0f, 0.0f }, 45.0f, CAMERA_PERSPECTIVE };
    const Camera3D poseB{ Vector3{ 2.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 0.0f, 0.0f },
                          Vector3{ 0.0f, 1.0f, 0.0f }, 45.0f, CAMERA_PERSPECTIVE };
    const std::uint64_t keyAUnderCoarse = cache.ComputeHashKey(poseA);
    cache.Insert(poseA, SpatialSplit{ .axis = 1, .offset = 0.25f }, 0.9f);

    QuantizationConfig fine = coarse;
    fine.sceneRadius = 2.0f;     // step = 0.05 * 2 = 0.1
    cache.SetConfig(fine);
    // Control: the collision is real (same key for a different pose).
    CHECK(cache.ComputeHashKey(poseB) == keyAUnderCoarse);

    SpatialSplit s{};
    float c = 0.0f;
    CHECK(!cache.Lookup(poseB, s, c));
}

// ---------------------------------------------------------------------------
// quantized-pose-memo / hit-rate-telemetry additions (backlog prediction-cache)
// ---------------------------------------------------------------------------

/// Hit rate is hits / lookups, 0 before any lookup.
void TestHitRateTelemetry() {
    PredictionCache cache;
    CHECK_NEAR(cache.GetTelemetry().GetHitRate(), 0.0, 1e-12);

    const Camera3D a = MakePose(15.0f, 2.0f, 15.0f);
    cache.Insert(a, SpatialSplit{ .axis = 1, .offset = 0.4f }, 1.0f);

    SpatialSplit s{};
    float c = 0.0f;
    CHECK(cache.Lookup(a, s, c));                    // hit
    CHECK(!cache.Lookup(MakePose(40.0f, 2.0f, 15.0f), s, c)); // miss
    CHECK(cache.Lookup(a, s, c));                    // hit
    CHECK(cache.GetTelemetry().lookups == 3);
    CHECK(cache.GetTelemetry().hits == 2);
    CHECK(cache.GetTelemetry().insertions == 1);
    CHECK_NEAR(cache.GetTelemetry().GetHitRate(), 2.0 / 3.0, 1e-9);
}

/// adversarial: a NaN, infinite or astronomically large pose has no cell index.
/// It must never be stored and never answer a lookup, so a finite pose cannot
/// be served a split that was produced for a non-finite camera.
void TestNonFinitePoseNeverHits() {
    PredictionCache cache;
    const Camera3D a = MakePose(15.0f, 2.0f, 15.0f);
    cache.Insert(a, SpatialSplit{ .axis = 0, .offset = 0.3f }, 0.9f);

    const float nan = std::numeric_limits<float>::quiet_NaN();
    const float inf = std::numeric_limits<float>::infinity();
    const Camera3D nanPos = MakePose(nan, 2.0f, 15.0f);
    const Camera3D infPos = MakePose(inf, 2.0f, 15.0f);
    const Camera3D hugePos = MakePose(1.0e30f, 2.0f, 15.0f);
    const Camera3D nanTarget{ a.position, Vector3{ nan, 0.0f, 0.0f }, a.up, 45.0f, CAMERA_PERSPECTIVE };

    SpatialSplit s{};
    float c = 0.0f;
    CHECK(!cache.Lookup(nanPos, s, c));
    CHECK(!cache.Lookup(infPos, s, c));
    CHECK(!cache.Lookup(hugePos, s, c));
    CHECK(!cache.Lookup(nanTarget, s, c));

    const std::uint64_t insertionsBefore = cache.GetTelemetry().insertions;
    cache.Insert(nanPos, SpatialSplit{ .axis = 2, .offset = 0.9f }, 1.0f);
    cache.Insert(hugePos, SpatialSplit{ .axis = 2, .offset = 0.9f }, 1.0f);
    CHECK(cache.GetTelemetry().insertions == insertionsBefore); // dropped, not stored
    CHECK(!cache.Lookup(nanPos, s, c));
    CHECK(!cache.Lookup(hugePos, s, c));
    CHECK(cache.ComputeHashKey(nanPos) == 0);

    // The finite pose still answers with its OWN split.
    CHECK(cache.Lookup(a, s, c));
    CHECK(s.axis == 0);
    CHECK_NEAR(s.offset, 0.3f, 1e-6f);
}

/// adversarial: a non-finite LAST camera or a non-finite CURRENT camera must
/// read as dirty. A NaN comparison that silently passed as "unchanged" would
/// let a skip path reuse a stale prediction.
void TestDirtyCheckNonFiniteIsDirty() {
    const float nan = std::numeric_limits<float>::quiet_NaN();
    const Camera3D a = MakePose(5.0f, 5.0f, 5.0f);
    const Camera3D nanPos = MakePose(nan, 5.0f, 5.0f);
    const Camera3D nanTarget{ a.position, Vector3{ nan, 0.0f, 0.0f }, a.up, 45.0f, CAMERA_PERSPECTIVE };

    PredictionCache cache;
    cache.UpdateLastCamera(a);
    CHECK(!cache.IsCameraDirty(a));
    CHECK(cache.IsCameraDirty(nanPos));
    CHECK(cache.IsCameraDirty(nanTarget));

    PredictionCache poisoned;
    poisoned.UpdateLastCamera(nanPos);
    CHECK(poisoned.IsCameraDirty(a));
}

/// Slot-aliasing search: poses whose base slot (key % kCapacity) is the same.
/// Returns \p count distinct poses from one bucket; deterministic, test-only.
std::vector<int> FindSlotAliases(const PredictionCache& probe, std::size_t count) {
    std::vector<std::vector<int>> byBucket(PredictionCache::kCapacity);
    for (int i = 1; i < 200000; ++i) {
        const float x = static_cast<float>(i) * 0.05f; // one cell per index
        const std::size_t bucket =
            probe.ComputeHashKey(MakePose(x, 2.0f, 15.0f)) % PredictionCache::kCapacity;
        byBucket[bucket].push_back(i);
        if (byBucket[bucket].size() == count) return byBucket[bucket];
    }
    return {};
}

Camera3D PoseForIndex(int i) {
    return MakePose(static_cast<float>(i) * 0.05f, 2.0f, 15.0f);
}

/// adversarial stale-hit: two distinct poses sharing a slot must never answer
/// each other, and a full probe window must never answer with another pose's
/// split. Every hit is checked against the split stored for THAT pose.
void TestSlotAliasNeverStaleHit() {
    const std::vector<int> group = FindSlotAliases(PredictionCache{}, 5);
    CHECK(group.size() == 5u);
    if (group.size() < 5u) return;

    // (a) Two poses, same base slot, one entry: the second pose misses.
    {
        PredictionCache cache;
        cache.Insert(PoseForIndex(group[0]), SpatialSplit{ .axis = 0, .offset = 0.1f }, 1.0f);
        SpatialSplit s{};
        float c = 0.0f;
        CHECK(!cache.Lookup(PoseForIndex(group[1]), s, c));
        CHECK(cache.Lookup(PoseForIndex(group[0]), s, c));
        CHECK_NEAR(s.offset, 0.1f, 1e-6f);
    }

    // (b) Five poses into one 4-probe window: each lookup is either a miss or
    //     returns that pose's OWN offset. The fifth insert evicts the base slot,
    //     so pose 0 misses and pose 4 hits.
    {
        PredictionCache cache;
        std::vector<float> ownOffset;
        for (std::size_t k = 0; k < group.size(); ++k) {
            const float off = 0.1f + 0.1f * static_cast<float>(k);
            ownOffset.push_back(off);
            cache.Insert(PoseForIndex(group[k]),
                         SpatialSplit{ .axis = static_cast<int>(k % 3), .offset = off }, 1.0f);
        }
        for (std::size_t k = 0; k < group.size(); ++k) {
            SpatialSplit s{};
            float c = 0.0f;
            if (cache.Lookup(PoseForIndex(group[k]), s, c)) {
                CHECK_NEAR(s.offset, ownOffset[k], 1e-6f);
            }
        }
        SpatialSplit s{};
        float c = 0.0f;
        CHECK(!cache.Lookup(PoseForIndex(group[0]), s, c));
        CHECK(cache.Lookup(PoseForIndex(group[4]), s, c));
        CHECK_NEAR(s.offset, ownOffset[4], 1e-6f);
    }
}

/// Fixed-capacity, no allocation after construction: the table is a std::array
/// and every operation runs inside NOSP_EXPECT_NO_ALLOC. Warm-up first, so
/// one-time lazy setup is not counted.
void TestZeroAllocTable() {
    const std::vector<int> group = FindSlotAliases(PredictionCache{}, 5);
    CHECK(group.size() == 5u);
    if (group.size() < 5u) return;

    PredictionCache cache;
    const Camera3D a = MakePose(15.0f, 2.0f, 15.0f);
    const Camera3D b = MakePose(40.0f, 2.0f, 15.0f);
    const Camera3D nanPos = MakePose(std::numeric_limits<float>::quiet_NaN(), 2.0f, 15.0f);
    const SpatialSplit split{ .axis = 1, .offset = 0.6f };
    SpatialSplit s{};
    float c = 0.0f;
    bool hit = false;
    bool dirty = false;
    std::uint64_t key = 0;

    nosp::test::WarmUpAllocator();
    cache.Insert(a, split, 0.5f);
    (void)cache.Lookup(a, s, c);
    cache.UpdateLastCamera(a);
    nosp::test::ResetAllocCounters();

    NOSP_EXPECT_NO_ALLOC(cache.Insert(b, split, 0.5f));
    NOSP_EXPECT_NO_ALLOC(hit = cache.Lookup(b, s, c));
    CHECK(hit);
    NOSP_EXPECT_NO_ALLOC(hit = cache.Lookup(nanPos, s, c));
    CHECK(!hit);
    NOSP_EXPECT_NO_ALLOC(dirty = cache.IsCameraDirty(b));
    CHECK(dirty);
    NOSP_EXPECT_NO_ALLOC(cache.UpdateLastCamera(b));
    NOSP_EXPECT_NO_ALLOC(dirty = cache.IsCameraDirty(b, 0.05f, 2.5f));
    CHECK(!dirty);
    NOSP_EXPECT_NO_ALLOC(key = cache.ComputeHashKey(b));
    CHECK(key != 0);

    // A full probe window (the eviction path) is allocation-free too.
    for (std::size_t k = 0; k < group.size(); ++k) {
        const SpatialSplit fill{ .axis = static_cast<int>(k % 3), .offset = 0.2f };
        NOSP_EXPECT_NO_ALLOC(cache.Insert(PoseForIndex(group[k]), fill, 1.0f));
    }
    NOSP_EXPECT_NO_ALLOC(hit = cache.Lookup(PoseForIndex(group[4]), s, c));
    CHECK(hit);

    NOSP_EXPECT_NO_ALLOC(cache.SetConfig(QuantizationConfig{}));
    NOSP_EXPECT_NO_ALLOC(cache.Clear());
}

} // namespace

int main() {
    std::printf("=== PredictionCache Unit Tests ===\n");
    TestHashKeyProperties();
    TestInsertAndLookup();
    TestCameraDirtyCheck();
    TestClear();
    TestConfigChangeInvalidates();
    TestHitRateTelemetry();
    TestNonFinitePoseNeverHits();
    TestDirtyCheckNonFiniteIsDirty();
    TestSlotAliasNeverStaleHit();
    TestZeroAllocTable();

    g_failures += nosp::test::GetFailureCount();
    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
