#include "nosp/neural/PredictionCache.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>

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

} // namespace

int main() {
    std::printf("=== PredictionCache Unit Tests ===\n");
    TestHashKeyProperties();
    TestInsertAndLookup();
    TestCameraDirtyCheck();
    TestClear();
    TestConfigChangeInvalidates();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
