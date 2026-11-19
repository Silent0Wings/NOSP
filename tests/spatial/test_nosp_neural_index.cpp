#include "nosp/spatial/NOSPNeuralIndex.hpp"
#include "nosp/spatial/DominantAxisIndex.hpp" // the view-driven baseline (predictor = dominant axis)
#include "nosp/benchmark/ComparisonHarness.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "../NoAllocTestHarness.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <new>
#include <random>
#include <span>
#include <stdexcept>
#include <vector>

using nosp::spatial::BruteForceIndex;
using nosp::spatial::DominantAxisIndex;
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

// ---- process-wide heap allocation counter ------------------------------------
// Provided by the shared harness (tests/NoAllocTestHarness.hpp). Its aligned
// operator new/delete overloads matter as much as the plain ones: a std::vector
// of an over-aligned type bypasses operator new(std::size_t) entirely and would
// otherwise go uncounted, so a zero-allocation claim measured without them would
// be vacuous.
using nosp::test::g_allocCount;

constexpr float kNaN = std::numeric_limits<float>::quiet_NaN();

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

/// An orbital camera pose around a target: varies the look direction so the
/// view-depth normal really rotates instead of staying on one axis.
Camera3D OrbitCamera(float angleRadians, float radius, float height) {
    Camera3D cam{};
    cam.position = Vector3{ radius * std::cos(angleRadians), height, radius * std::sin(angleRadians) };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

/// Sequence equality is the pre-existing contract; set equality is what the
/// view-depth mode is allowed to preserve instead.
bool SameSequence(const std::vector<std::size_t>& a, const std::vector<std::size_t>& b) {
    return a.size() == b.size() && std::equal(a.begin(), a.end(), b.begin());
}

bool SameSet(std::vector<std::size_t> a, std::vector<std::size_t> b) {
    std::sort(a.begin(), a.end());
    std::sort(b.begin(), b.end());
    return a == b;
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

/// Fixed-orbit replay: every camera of a deterministic orbit is pushed through
/// SetView() before its Query(), exactly as a harness would. For each camera the
/// NOSPNeuralIndex visible SET must equal BruteForceIndex's, with the view-depth
/// mode off and on. Non-vacuity: the orbit must see both empty and partial
/// frusta, so an always-empty or always-full pass cannot pass by accident.
void TestOrbitReplayParity() {
    constexpr int kOrbitCount = 64;
    constexpr float kRadius = 60.0f;
    constexpr float kHeight = 15.0f;
    constexpr float kAspect = 16.0f / 9.0f;
    constexpr float kNear = 0.1f;
    constexpr float kFar = 500.0f;
    const float kTwoPi = 6.28318530717959f;

    auto boxes = GenerateRandomScene(300, 2026);
    BruteForceIndex oracle;
    oracle.Build(boxes);
    DominantAxisIndex nospIndex;
    nospIndex.Build(boxes);

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> nospVisible;
    oracleVisible.reserve(boxes.size());
    nospVisible.reserve(boxes.size());

    bool sawPartial = false;

    for (int mode = 0; mode < 2; ++mode) {
        nospIndex.SetViewDepthEnabled(mode == 1);
        nospIndex.SetViewDepthT(0.5f);

        for (int i = 0; i < kOrbitCount; ++i) {
            const float angle = kTwoPi * static_cast<float>(i) / static_cast<float>(kOrbitCount);
            const Camera3D cam = OrbitCamera(angle, kRadius, kHeight);

            // Through the harness hook (dynamic_cast to IViewDependent), as a
            // comparison harness would call it before the timed Query.
            nosp::benchmark::PrepareBackendForView(nospIndex, cam);

            const nosp::spatial::Frustum frustum =
                nosp::render::MakeFrustumFromCamera(cam, kAspect, kNear, kFar);

            oracleVisible.clear();
            nospVisible.clear();
            oracle.Query(frustum, oracleVisible);
            nospIndex.Query(frustum, nospVisible);

            if (!oracleVisible.empty() && oracleVisible.size() < boxes.size()) sawPartial = true;

            const bool exact = SameSet(nospVisible, oracleVisible);
            if (!exact) {
                std::fprintf(stderr, "orbit parity failure: mode=%s camera=%d oracle=%zu index=%zu\n",
                             (mode == 1) ? "depth" : "axis", i, oracleVisible.size(), nospVisible.size());
            }
            CHECK(exact);
        }
    }

    CHECK(sawPartial);
}

void TestIViewDependentInterface() {
    auto boxes = GenerateRandomScene(50, 999);
    DominantAxisIndex nospIndex;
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

// ---------------------------------------------------------------------------
// View-aligned depth mode.
// ---------------------------------------------------------------------------

/// Mode OFF must be indistinguishable from the pre-change index: same SET and
/// same ascending SEQUENCE, for every frustum and every split.
void TestViewDepthOffIsUnchanged() {
    auto boxes = GenerateRandomScene(200, 7);

    BruteForceIndex oracle;
    oracle.Build(boxes);

    NOSPNeuralIndex fresh;          // never told about view depth at all
    fresh.Build(boxes);

    NOSPNeuralIndex explicitOff;    // toggled on and back off again
    explicitOff.Build(boxes);
    explicitOff.SetViewDepthEnabled(true);
    explicitOff.SetViewDepthT(0.25f);
    explicitOff.SetViewDepthEnabled(false);

    CHECK(!fresh.IsViewDepthEnabled());
    CHECK(!explicitOff.IsViewDepthEnabled());

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> freshVisible;
    std::vector<std::size_t> offVisible;
    oracleVisible.reserve(boxes.size());
    freshVisible.reserve(boxes.size());
    offVisible.reserve(boxes.size());

    std::mt19937 rng(9001);
    std::uniform_real_distribution<float> centerDist(-35.0f, 35.0f);
    std::uniform_real_distribution<float> extentDist(6.0f, 30.0f);
    std::uniform_real_distribution<float> splitOffsetDist(0.05f, 0.95f);
    std::uniform_int_distribution<int> axisDist(0, 2);

    int sequenceMatches = 0;
    for (int i = 0; i < 300; ++i) {
        const Vector3 center = { centerDist(rng), centerDist(rng), centerDist(rng) };
        const Frustum f = MakeBoxFrustum(center, extentDist(rng));
        const SpatialSplit split{ axisDist(rng), splitOffsetDist(rng) };

        fresh.SetSplit(split);
        explicitOff.SetSplit(split);

        oracle.Query(f, oracleVisible);
        fresh.Query(f, freshVisible);
        explicitOff.Query(f, offVisible);

        if (SameSequence(oracleVisible, freshVisible)) ++sequenceMatches;
        CHECK(SameSequence(freshVisible, offVisible));
    }

    // The ascending-sequence contract is asserted over the whole sweep, not a
    // single lucky frustum: every iteration must have matched exactly.
    CHECK(sequenceMatches == 300);
}

/// Mode ON: the visible ID SET still equals the oracle's, across rotating
/// camera poses, slider positions and frusta. Ordering is explicitly NOT
/// asserted here -- that is TestViewDepthNearFirstOrdering's job.
void TestViewDepthSetParityWithOracle() {
    auto boxes = GenerateRandomScene(200, 4242);

    BruteForceIndex oracle;
    oracle.Build(boxes);

    DominantAxisIndex nospIndex;
    nospIndex.Build(boxes);
    nospIndex.SetViewDepthEnabled(true);
    CHECK(nospIndex.IsViewDepthEnabled());

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> nospVisible;
    oracleVisible.reserve(boxes.size());
    nospVisible.reserve(boxes.size());

    std::mt19937 rng(20240607);
    std::uniform_real_distribution<float> centerDist(-35.0f, 35.0f);
    std::uniform_real_distribution<float> extentDist(6.0f, 30.0f);
    std::uniform_real_distribution<float> tDist(-0.4f, 1.4f); // deliberately past both band ends

    int bothSidesSeen = 0;
    for (int i = 0; i < 240; ++i) {
        const float angle = static_cast<float>(i) * 0.26f;
        nospIndex.SetView(OrbitCamera(angle, 60.0f, 25.0f));
        nospIndex.SetViewDepthT(tDist(rng));

        const Vector3 center = { centerDist(rng), centerDist(rng), centerDist(rng) };
        const Frustum f = MakeBoxFrustum(center, extentDist(rng));

        oracle.Query(f, oracleVisible);
        nospIndex.Query(f, nospVisible);

        CHECK(SameSet(oracleVisible, nospVisible));
        if (nospIndex.GetNearCount() > 0 && nospIndex.GetFarCount() > 0) ++bothSidesSeen;
    }

    // Guard against a vacuous sweep: the slider and pose must actually produce
    // two-sided partitions, otherwise set parity would be trivially satisfied by
    // the degenerate one-sided case.
    CHECK(bothSidesSeen > 100);
}

/// Near-first submission must be OBSERVABLE in the returned sequence, and the
/// probe must fail if the ordering were silently sorted ascending again.
void TestViewDepthNearFirstOrdering() {
    // Camera at the origin looking down -Z; "far" objects carry the LOW ids so
    // an ascending sort and NEAR-first submission are distinguishable.
    Camera3D cam{};
    cam.position = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.target = Vector3{ 0.0f, 0.0f, -1.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;

    constexpr std::size_t kHalf = 10;
    std::vector<BoundingBox> boxes;
    boxes.reserve(2 * kHalf);
    for (std::size_t i = 0; i < kHalf; ++i) {
        const float x = (static_cast<float>(i) - 4.5f) * 0.8f;
        boxes.push_back(BoundingBox{ { x - 0.25f, -0.25f, -30.25f }, { x + 0.25f, 0.25f, -29.75f } });
    }
    for (std::size_t i = 0; i < kHalf; ++i) {
        const float x = (static_cast<float>(i) - 4.5f) * 0.8f;
        boxes.push_back(BoundingBox{ { x - 0.25f, -0.25f, -5.25f }, { x + 0.25f, 0.25f, -4.75f } });
    }

    // Frustum that contains every one of the 20 boxes.
    const Frustum f = MakeBoxFrustum({ 0.0f, 0.0f, -17.5f }, 20.0f);

    BruteForceIndex oracle;
    oracle.Build(boxes);

    DominantAxisIndex nospIndex;
    nospIndex.Build(boxes);

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> visible;
    oracleVisible.reserve(boxes.size());
    visible.reserve(boxes.size());

    // --- mode OFF: the historical ascending sequence ------------------------
    nospIndex.SetView(cam);
    nospIndex.Query(f, visible);
    oracle.Query(f, oracleVisible);
    CHECK(SameSequence(oracleVisible, visible));
    CHECK(std::is_sorted(visible.begin(), visible.end()));
    CHECK(visible.size() == 2 * kHalf);

    // --- mode ON: same set, NEAR group submitted first ----------------------
    nospIndex.SetViewDepthEnabled(true);
    nospIndex.SetViewDepthT(0.5f);
    nospIndex.SetView(cam);
    nospIndex.Query(f, visible);

    CHECK(SameSet(oracleVisible, visible));
    CHECK(nospIndex.GetNearCount() == kHalf);
    CHECK(nospIndex.GetFarCount() == kHalf);
    CHECK(visible.size() == 2 * kHalf);

    // The partition really did separate them: every NEAR id is >= kHalf and
    // every FAR id is < kHalf.
    CHECK(nospIndex.GetViewDepthPartition().stats.leftCount == kHalf);
    CHECK(nospIndex.GetViewDepthPartition().stats.rightCount == kHalf);

    // EVIDENCE of near-first submission: the first kHalf returned ids are
    // exactly the NEAR set {10..19} and the trailing kHalf are exactly the FAR
    // set {0..9}. An ascending sort would put 0..9 first and fail this.
    std::vector<std::size_t> firstHalf(visible.begin(), visible.begin() + kHalf);
    std::vector<std::size_t> secondHalf(visible.begin() + kHalf, visible.end());
    std::vector<std::size_t> expectedNear;
    std::vector<std::size_t> expectedFar;
    for (std::size_t i = 0; i < kHalf; ++i) {
        expectedNear.push_back(kHalf + i);
        expectedFar.push_back(i);
    }

    CHECK(SameSet(firstHalf, expectedNear));
    CHECK(SameSet(secondHalf, expectedFar));
    CHECK(visible.front() >= kHalf);
    CHECK(visible.back() < kHalf);
    CHECK(!std::is_sorted(visible.begin(), visible.end()));

    // Sliding the plane to the low end of the band must not lose any object
    // either. The invariant is membership, not which side each object lands on:
    // `t` is relative to the scene's own depth band, so at t = kMinViewDepthT the
    // plane sits at zNear + 5% of the extent and the nearest cluster can still be
    // in front of it.
    nospIndex.SetViewDepthT(0.05f);
    nospIndex.Query(f, visible);
    CHECK(SameSet(oracleVisible, visible));
    CHECK(nospIndex.GetNearCount() + nospIndex.GetFarCount() == 2 * kHalf);
    CHECK(visible.size() == 2 * kHalf);

    std::printf("near-first ordering evidence: NEAR {");
    for (std::size_t i = 0; i < kHalf; ++i) {
        std::printf("%s%zu", (i == 0) ? "" : ",", visible[i]);
    }
    std::printf("} then FAR {");
    for (std::size_t i = kHalf; i < visible.size(); ++i) {
        std::printf("%s%zu", (i == kHalf) ? "" : ",", visible[i]);
    }
    std::printf("} (t = 0.50, nearCount = %zu)\n", nospIndex.GetNearCount());

    // --- the all-FAR edge: an empty NEAR child must not swallow geometry ------
    // A thin slab pinned at the far end of the band puts every center behind the
    // plane at t = kMinViewDepthT. Both boxes span the whole band, so the plane
    // CUTS both (two straddlers); a straddler goes to its centre's side (owner
    // decision 2026-10-15), so the NEAR range is empty and FAR holds the set.
    std::vector<BoundingBox> farOnly = {
        { { -0.5f, -0.5f, -104.5f }, { 0.5f, 0.5f, -103.5f } },
        { { 1.5f, -0.5f, -104.5f }, { 2.5f, 0.5f, -103.5f } }
    };

    BruteForceIndex farOracle;
    farOracle.Build(farOnly);

    DominantAxisIndex farIndex;
    farIndex.Build(farOnly);
    farIndex.SetView(cam);
    farIndex.SetViewDepthEnabled(true);
    farIndex.SetViewDepthT(0.05f);

    CHECK(farIndex.GetNearCount() == 0);
    CHECK(farIndex.GetFarCount() == farOnly.size());
    CHECK(farIndex.GetStraddleCount() == farOnly.size());
    CHECK(farIndex.GetFarBounds().min.z < -104.0f); // tight: the real boxes, not centres

    std::vector<std::size_t> farVisible;
    std::vector<std::size_t> farExpected;
    farVisible.reserve(farOnly.size());
    const Frustum farFrustum = MakeBoxFrustum({ 0.0f, 0.0f, -104.0f }, 10.0f);
    farOracle.Query(farFrustum, farExpected);
    farIndex.Query(farFrustum, farVisible);
    CHECK(SameSet(farExpected, farVisible));
    CHECK(farVisible.size() == farOnly.size());
}

/// Slider handling: default, clamping, NaN, and the degenerate/no-camera paths.
void TestViewDepthSliderAndDegeneratePaths() {
    auto boxes = GenerateRandomScene(40, 31337);
    BruteForceIndex oracle;
    oracle.Build(boxes);

    DominantAxisIndex nospIndex;
    nospIndex.Build(boxes);

    // Default slider is 0.5, and enabling the mode without ever supplying a
    // camera leaves the interval degenerate: no plane is invented and every
    // primitive stays NEAR.
    CHECK(std::fabs(nospIndex.GetViewDepthT() - 0.5f) < 1e-6f);
    nospIndex.SetViewDepthEnabled(true);
    CHECK(nospIndex.GetViewDepthInterval().degenerate);
    CHECK(nospIndex.GetFarCount() == 0);
    CHECK(nospIndex.GetNearCount() == boxes.size());

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> visible;
    oracleVisible.reserve(boxes.size());
    visible.reserve(boxes.size());

    const Frustum f = MakeBoxFrustum({ 0.0f, 0.0f, 0.0f }, 50.0f);
    oracle.Query(f, oracleVisible);
    nospIndex.Query(f, visible);
    CHECK(SameSet(oracleVisible, visible));
    CHECK(visible.size() == 40);

    // Out-of-band and non-finite slider values are pulled into the band.
    nospIndex.SetViewDepthT(2.0f);
    CHECK(std::fabs(nospIndex.GetViewDepthT() - 0.95f) < 1e-6f);
    nospIndex.SetViewDepthT(-2.0f);
    CHECK(std::fabs(nospIndex.GetViewDepthT() - 0.05f) < 1e-6f);
    nospIndex.SetViewDepthT(kNaN);
    CHECK(std::isfinite(nospIndex.GetViewDepthT()));
    CHECK(std::fabs(nospIndex.GetViewDepthT() - 0.5f) < 1e-6f);

    // A camera exactly at the target is degenerate, not a crash.
    Camera3D degenerate{};
    degenerate.position = Vector3{ 1.0f, 2.0f, 3.0f };
    degenerate.target = degenerate.position;
    degenerate.up = Vector3{ 0.0f, 1.0f, 0.0f };
    degenerate.fovy = 45.0f;
    nospIndex.SetView(degenerate);
    CHECK(nospIndex.GetViewDepthInterval().degenerate);
    oracle.Query(f, oracleVisible);
    nospIndex.Query(f, visible);
    CHECK(SameSet(oracleVisible, visible));

    // Empty index with the mode on stays inert.
    NOSPNeuralIndex emptyIndex;
    std::vector<BoundingBox> none;
    emptyIndex.Build(none);
    emptyIndex.SetViewDepthEnabled(true);
    emptyIndex.Query(f, visible);
    CHECK(visible.empty());
    CHECK(emptyIndex.GetNearCount() == 0);
    CHECK(emptyIndex.GetFarCount() == 0);
    CHECK(emptyIndex.MemoryUsage() > 0);

    std::printf("test_view_depth_slider_and_degenerate: clamping, NaN and degenerate poses verified (PASS)\n");
}

/// Update() must keep the depth permutation consistent when an object moves
/// across the plane, without any reallocation.
void TestViewDepthDynamicUpdate() {
    Camera3D cam{};
    cam.position = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.target = Vector3{ 0.0f, 0.0f, -1.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;

    // Two anchors pin the depth band so a third, movable object can cross the
    // plane without the band itself shifting underneath it.
    std::vector<BoundingBox> boxes = {
        { { -0.5f, -0.5f, -1.0f }, { 0.5f, 0.5f, -0.5f } },   // id 0, center depth 0.75
        { { -0.5f, -0.5f, -10.0f }, { 0.5f, 0.5f, -9.0f } },  // id 1, center depth 9.50
        { { -0.5f, -0.5f, -20.0f }, { 0.5f, 0.5f, -19.0f } }  // id 2, center depth 19.50
    };

    BruteForceIndex oracle;
    oracle.Build(boxes);

    DominantAxisIndex nospIndex;
    nospIndex.Build(boxes);
    nospIndex.SetView(cam);
    nospIndex.SetViewDepthEnabled(true);
    nospIndex.SetViewDepthT(0.5f);

    // Band 0.5 .. 20.0, plane at 10.25: ids 0 and 2 are NEAR, id 2 is FAR.
    CHECK(nospIndex.GetNearCount() == 2);
    CHECK(nospIndex.GetFarCount() == 1);

    std::vector<std::size_t> visible;
    std::vector<std::size_t> oracleVisible;
    visible.reserve(boxes.size());
    oracleVisible.reserve(boxes.size());

    const Frustum f = MakeBoxFrustum({ 0.0f, 0.0f, -10.0f }, 30.0f);
    nospIndex.Query(f, visible);
    oracle.Query(f, oracleVisible);
    CHECK(SameSet(oracleVisible, visible));

    // Near-first order is the tamper-evident probe: the first nearCount ids are
    // the NEAR group.
    {
        std::vector<std::size_t> nearGroup(visible.begin(), visible.begin() + 2);
        std::vector<std::size_t> farGroup(visible.begin() + 2, visible.end());
        CHECK(SameSet(nearGroup, std::vector<std::size_t>{ 0, 1 }));
        CHECK(SameSet(farGroup, std::vector<std::size_t>{ 2 }));
    }

    // Move id 2 in front of the plane: the band shrinks to 0.5 .. 10.0 so the
    // plane lands at 5.25, and id 1 crosses to the FAR side as id 2 crosses back.
    nospIndex.Update(2, BoundingBox{ { -0.5f, -0.5f, -5.0f }, { 0.5f, 0.5f, -4.0f } });
    oracle.Update(2, BoundingBox{ { -0.5f, -0.5f, -5.0f }, { 0.5f, 0.5f, -4.0f } });
    CHECK(nospIndex.GetNearCount() == 2);
    CHECK(nospIndex.GetFarCount() == 1);

    nospIndex.Query(f, visible);
    oracle.Query(f, oracleVisible);
    CHECK(SameSet(oracleVisible, visible));
    CHECK(visible.size() == boxes.size());

    {
        std::vector<std::size_t> nearGroup(visible.begin(), visible.begin() + 2);
        std::vector<std::size_t> farGroup(visible.begin() + 2, visible.end());
        CHECK(SameSet(nearGroup, std::vector<std::size_t>{ 0, 2 }));
        CHECK(SameSet(farGroup, std::vector<std::size_t>{ 1 }));
    }

    std::printf("test_view_depth_dynamic_update: Update keeps the depth split consistent (PASS)\n");
}

/// T4-style zero-allocation guarantee, measured in BOTH modes: one warm-up call
/// per mode, then a batch of queries with the process-wide operator new counter
/// (plain and aligned overloads) checked for zero movement.
void TestViewDepthZeroAllocationQuery() {
    constexpr int kFrusta = 256;
    const auto boxes = GenerateRandomScene(1500, 555);

    DominantAxisIndex nospIndex;
    nospIndex.Build(boxes);
    nospIndex.SetView(OrbitCamera(0.7f, 70.0f, 30.0f));
    nospIndex.SetViewDepthT(0.5f);

    std::vector<Frustum> frusta;
    frusta.reserve(kFrusta);
    std::mt19937 rng(6060);
    std::uniform_real_distribution<float> centerDist(-35.0f, 35.0f);
    std::uniform_real_distribution<float> extentDist(8.0f, 35.0f);
    for (int i = 0; i < kFrusta; ++i) {
        frusta.push_back(MakeBoxFrustum({ centerDist(rng), centerDist(rng), centerDist(rng) },
                                        extentDist(rng)));
    }

    std::vector<std::size_t> out;
    out.reserve(boxes.size());

    for (int mode = 0; mode < 2; ++mode) {
        nospIndex.SetViewDepthEnabled(mode == 1);

        // Warm-up: fills the output path and any lazily-created state. The
        // measured region must not include first-call setup.
        nospIndex.Query(frusta[0], out);
        std::fflush(nullptr);

        out.clear();
        const std::size_t before = g_allocCount;
        std::size_t accumulated = 0;
        for (int i = 0; i < kFrusta; ++i) {
            nospIndex.Query(frusta[static_cast<std::size_t>(i)], out);
            accumulated += out.size();
        }
        const std::size_t delta = g_allocCount - before;

        CHECK(delta == 0);
        CHECK(accumulated > 0); // the sweep is not vacuously empty
        std::printf("zero-alloc-query (view-depth %s): %d queries -> %zu heap allocations, "
                    "%zu visible total (PASS)\n",
                    (mode == 1) ? "ON " : "OFF", kFrusta, delta, accumulated);
    }

    // Sliding the plane and moving the camera re-partition outside Query(), and
    // must not grow the buffers either: a repeat query after re-partitioning is
    // still allocation-free.
    nospIndex.SetViewDepthT(0.8f);
    nospIndex.SetView(OrbitCamera(2.1f, 55.0f, 12.0f));
    nospIndex.Query(frusta[1], out);
    std::fflush(nullptr);

    const std::size_t before = g_allocCount;
    for (int i = 0; i < kFrusta; ++i) {
        nospIndex.Query(frusta[static_cast<std::size_t>(i)], out);
    }
    CHECK(g_allocCount - before == 0);

    std::printf("test_view_depth_zero_allocation: Query allocates nothing in either mode (PASS)\n");
}

/// Group repartition on a split change touches only the group whose membership
/// flipped. Scene: an anchor spanning X in [-100, 100] (a member of both groups
/// for every split in range) plus four boxes with minimum X in [10, 11] and
/// maximum X in [12, 13]. Moving the split from X = 0 to X = 10.5 flips the
/// minimum-X test for two boxes (left group only). Every maximum-X test still
/// passes, so the right group must not be rebuilt.
void TestRepartitionTouchesOnlyChangedGroups() {
    std::vector<BoundingBox> boxes = {
        { { -100.0f, -1.0f, -1.0f }, { 100.0f, 1.0f, 1.0f } }, // anchor
        { { 10.0f, -1.0f, -1.0f }, { 12.0f, 1.0f, 1.0f } },
        { { 10.2f, -1.0f, -1.0f }, { 12.2f, 1.0f, 1.0f } },
        { { 10.8f, -1.0f, -1.0f }, { 12.5f, 1.0f, 1.0f } },
        { { 11.0f, -1.0f, -1.0f }, { 13.0f, 1.0f, 1.0f } }
    };

    BruteForceIndex oracle;
    oracle.Build(boxes);
    NOSPNeuralIndex nospIndex;
    nospIndex.Build(boxes);

    // Build's split is X = 0: only the anchor has minimum X <= 0; all five have maximum X >= 0.
    CHECK(nospIndex.GetLeftCount() == 1);
    CHECK(nospIndex.GetRightCount() == 5);

    // The same split again: the pass must find nothing to rebuild.
    nospIndex.SetSplit(SpatialSplit{ 0, 0.5f });
    CHECK(nospIndex.GetTelemetry().lastGroupRebuilds == 0);
    CHECK(nospIndex.GetLeftCount() == 1);

    // Offset 0.5525 over [-100, 100] gives X = -100 + 110.5 = 10.5.
    nospIndex.SetSplit(SpatialSplit{ 0, 0.5525f });
    CHECK(nospIndex.GetTelemetry().lastGroupRebuilds == 1);
    CHECK(nospIndex.GetLeftCount() == 3); // anchor + the boxes with minimum X 10 and 10.2
    CHECK(nospIndex.GetRightCount() == 5);

    // Parity with the oracle after the partial repartition.
    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> nospVisible;
    const float centres[] = { -50.0f, 0.0f, 10.6f, 11.5f, 12.3f, 30.0f };
    for (const float cx : centres) {
        const Frustum f = MakeBoxFrustum({ cx, 0.0f, 0.0f }, 1.0f);
        oracleVisible.clear();
        nospVisible.clear();
        oracle.Query(f, oracleVisible);
        nospIndex.Query(f, nospVisible);
        CHECK(SameSet(nospVisible, oracleVisible));
    }
}

/// Seeded camera path, checked every frame against the oracle. Each frame:
/// an orbit camera (SetView via the harness hook), a split change on odd
/// frames, one instance moved (Update on both indices) on every third frame,
/// and the view-depth mode toggled every five frames. Every Query must return
/// exactly the oracle's SET after the group repartitions that frame.
void TestGroupRepartitionParityOverSeededPath() {
    constexpr int kFrames = 240;
    constexpr float kAspect = 16.0f / 9.0f;
    constexpr float kNear = 0.1f;
    constexpr float kFar = 500.0f;
    const float kTwoPi = 6.28318530717959f;

    std::vector<BoundingBox> current = GenerateRandomScene(400, 7331);
    BruteForceIndex oracle;
    oracle.Build(current);
    DominantAxisIndex nospIndex;
    nospIndex.Build(current);

    std::mt19937 rng(8642);
    std::uniform_real_distribution<float> angleDist(0.0f, kTwoPi);
    std::uniform_real_distribution<float> radiusDist(40.0f, 80.0f);
    std::uniform_real_distribution<float> heightDist(-20.0f, 30.0f);
    std::uniform_real_distribution<float> offsetDist(0.05f, 0.95f);
    std::uniform_real_distribution<float> moveDist(-6.0f, 6.0f);
    std::uniform_int_distribution<int> axisDist(0, 2);
    std::uniform_int_distribution<std::size_t> idDist(0, current.size() - 1);

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> nospVisible;
    oracleVisible.reserve(current.size());
    nospVisible.reserve(current.size());

    int partialFrames = 0;
    for (int frame = 0; frame < kFrames; ++frame) {
        if (frame % 3 == 0) {
            const std::size_t id = idDist(rng);
            const float dx = moveDist(rng);
            const float dy = moveDist(rng);
            const float dz = moveDist(rng);
            const BoundingBox before = current[id];
            current[id] = BoundingBox{
                Vector3{ before.min.x + dx, before.min.y + dy, before.min.z + dz },
                Vector3{ before.max.x + dx, before.max.y + dy, before.max.z + dz } };
            oracle.Update(id, current[id]);
            nospIndex.Update(id, current[id]);
        }

        const Camera3D cam = OrbitCamera(angleDist(rng), radiusDist(rng), heightDist(rng));
        nospIndex.SetViewDepthEnabled((frame / 5) % 2 == 1);
        nosp::benchmark::PrepareBackendForView(nospIndex, cam);
        if (frame % 2 == 1) {
            nospIndex.SetSplit(SpatialSplit{ axisDist(rng), offsetDist(rng) });
        }

        const Frustum frustum = nosp::render::MakeFrustumFromCamera(cam, kAspect, kNear, kFar);
        oracleVisible.clear();
        nospVisible.clear();
        oracle.Query(frustum, oracleVisible);
        nospIndex.Query(frustum, nospVisible);

        if (!oracleVisible.empty() && oracleVisible.size() < current.size()) ++partialFrames;

        const bool exact = SameSet(nospVisible, oracleVisible);
        if (!exact) {
            std::fprintf(stderr, "seeded path parity failure: frame=%d oracle=%zu index=%zu\n",
                         frame, oracleVisible.size(), nospVisible.size());
        }
        CHECK(exact);
    }

    CHECK(partialFrames > 0); // non-vacuity: some frames cull something
    CHECK(nospIndex.GetTelemetry().queryCalls == static_cast<std::uint64_t>(kFrames));
    CHECK(nospIndex.GetTelemetry().inferenceCalls == static_cast<std::uint64_t>(kFrames));
    CHECK(nospIndex.GetTelemetry().groupRebuilds > 0);
    std::printf("group repartition seeded path: %d frames, %d partial, %llu group rebuilds (PASS)\n",
                kFrames, partialFrames,
                static_cast<unsigned long long>(nospIndex.GetTelemetry().groupRebuilds));
}

/// Steady-state SetView + SetSplit + Query, with the view-depth mode on, must
/// allocate nothing once each path has run once. Every input is generated
/// before the measured region.
void TestSteadyStateRepartitionZeroAllocation() {
    constexpr int kFrames = 256;
    const auto boxes = GenerateRandomScene(1500, 3141);

    DominantAxisIndex nospIndex;
    nospIndex.Build(boxes);
    nospIndex.SetViewDepthEnabled(true);

    std::vector<Camera3D> cams;
    std::vector<SpatialSplit> splits;
    std::vector<Frustum> frusta;
    cams.reserve(kFrames);
    splits.reserve(kFrames);
    frusta.reserve(kFrames);

    std::mt19937 rng(2024);
    std::uniform_real_distribution<float> angleDist(0.0f, 6.28318530717959f);
    std::uniform_real_distribution<float> centerDist(-35.0f, 35.0f);
    std::uniform_real_distribution<float> extentDist(8.0f, 35.0f);
    std::uniform_real_distribution<float> offsetDist(0.05f, 0.95f);
    std::uniform_int_distribution<int> axisDist(0, 2);
    for (int i = 0; i < kFrames; ++i) {
        cams.push_back(OrbitCamera(angleDist(rng), 70.0f, 25.0f));
        splits.push_back(SpatialSplit{ axisDist(rng), offsetDist(rng) });
        frusta.push_back(MakeBoxFrustum({ centerDist(rng), centerDist(rng), centerDist(rng) },
                                        extentDist(rng)));
    }

    std::vector<std::size_t> out;
    out.reserve(boxes.size());

    // Warm-up: the first call down each path.
    nospIndex.SetView(cams[0]);
    nospIndex.SetSplit(splits[0]);
    nospIndex.Query(frusta[0], out);
    std::fflush(nullptr);

    const std::size_t before = g_allocCount;
    std::size_t accumulated = 0;
    for (int i = 0; i < kFrames; ++i) {
        const auto idx = static_cast<std::size_t>(i);
        nospIndex.SetView(cams[idx]);
        nospIndex.SetSplit(splits[idx]);
        nospIndex.Query(frusta[idx], out);
        accumulated += out.size();
    }
    const std::size_t delta = g_allocCount - before;

    CHECK(delta == 0);
    CHECK(accumulated > 0); // the sweep is not vacuously empty
    std::printf("steady-state repartition + query: %d frames -> %zu heap allocations, "
                "%zu visible total (PASS)\n",
                kFrames, delta, accumulated);
}

} // namespace

// neural-index-center-proxy-classification: the box classifier.
//  (1) point-box identity: a zero-extent box classifies exactly like its point,
//      over 20,000 random (camera, scene, t, point) draws;
//  (2) constructed boxes are fully NEAR / fully FAR / STRADDLE as built;
//  (3) degenerate interval and non-finite boxes are NEAR.
void TestViewDepthBoxClassifier() {
    using nosp::spatial::ClassifyViewDepthBox;
    using nosp::spatial::ClassifyViewDepthPoint;
    using nosp::spatial::ComputeViewDepthInterval;
    using nosp::spatial::ViewDepthBoxSide;
    using nosp::spatial::ViewDepthSide;

    std::mt19937 rng(20261015u);
    std::uniform_real_distribution<float> u(-50.0f, 50.0f);
    std::uniform_real_distribution<float> tu(0.0f, 1.0f);
    int mismatches = 0;
    for (int i = 0; i < 20000; ++i) {
        Camera3D cam{};
        cam.position = { u(rng), u(rng), u(rng) };
        cam.target = { u(rng), u(rng), u(rng) };
        cam.up = { 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        const BoundingBox scene{ { -20.0f, -20.0f, -20.0f }, { 20.0f, 20.0f, 20.0f } };
        const auto interval = ComputeViewDepthInterval(cam, scene);
        if (interval.degenerate) continue;
        const float t = tu(rng);
        const Vector3 p{ u(rng) * 0.4f, u(rng) * 0.4f, u(rng) * 0.4f };
        const ViewDepthSide ps = ClassifyViewDepthPoint(interval, t, p);
        const ViewDepthBoxSide bs = ClassifyViewDepthBox(interval, t, BoundingBox{ p, p });
        const bool same = (ps == ViewDepthSide::Near) ? (bs == ViewDepthBoxSide::Near)
                                                      : (bs == ViewDepthBoxSide::Far);
        if (!same) ++mismatches;
    }
    CHECK(mismatches == 0);

    // Camera on +Z looking down -Z at a 20-deep scene: depth = 10 - z.
    Camera3D cam{};
    cam.position = { 0.0f, 0.0f, 10.0f };
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    const BoundingBox scene{ { -10.0f, -10.0f, -10.0f }, { 10.0f, 10.0f, 10.0f } };
    const auto iv = ComputeViewDepthInterval(cam, scene);
    CHECK(!iv.degenerate);
    const float t = 0.5f; // plane at the middle of the band (z ~ 0)
    const BoundingBox nearBox{ { -1.0f, -1.0f, 4.0f }, { 1.0f, 1.0f, 6.0f } };
    const BoundingBox farBox{ { -1.0f, -1.0f, -6.0f }, { 1.0f, 1.0f, -4.0f } };
    const BoundingBox cutBox{ { -1.0f, -1.0f, -2.0f }, { 1.0f, 1.0f, 2.0f } };
    const BoundingBox invertedCut{ cutBox.max, cutBox.min };
    CHECK(ClassifyViewDepthBox(iv, t, nearBox) == ViewDepthBoxSide::Near);
    CHECK(ClassifyViewDepthBox(iv, t, farBox) == ViewDepthBoxSide::Far);
    CHECK(ClassifyViewDepthBox(iv, t, cutBox) == ViewDepthBoxSide::Straddle);
    CHECK(ClassifyViewDepthBox(iv, t, invertedCut) == ViewDepthBoxSide::Straddle);
    // The centre rule this replaces would have put cutBox wholly on one side.

    BoundingBox nanBox = farBox;
    nanBox.min.x = kNaN;
    CHECK(ClassifyViewDepthBox(iv, t, nanBox) == ViewDepthBoxSide::Near);
    Camera3D still{}; // position == target -> degenerate interval
    const auto deg = ComputeViewDepthInterval(still, scene);
    CHECK(deg.degenerate);
    CHECK(ClassifyViewDepthBox(deg, t, farBox) == ViewDepthBoxSide::Near);
    std::printf("view-depth box classifier: point-box identity 0 mismatches / 20000 draws; "
                "near/far/straddle/inverted/NaN/degenerate cases as built (%s)\n",
                mismatches == 0 ? "PASS" : "FAIL");
}

// Straddle policy inside the index (owner decision 2026-10-15: centre side):
// fully-near, fully-far and straddling boxes; a straddler whose centre is in
// front goes NEAR, one whose centre is behind goes FAR; nothing is lost or
// duplicated, and the oracle set is returned.
void TestViewDepthStraddlePolicy() {
    Camera3D cam{};
    cam.position = { 0.0f, 0.0f, 30.0f };
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 60.0f;
    const std::vector<BoundingBox> boxes = {
        { { -1.0f, -1.0f, 8.0f }, { 1.0f, 1.0f, 10.0f } },     // near
        { { 2.0f, -1.0f, 6.0f }, { 4.0f, 1.0f, 8.0f } },       // near
        { { -1.0f, -1.0f, -10.0f }, { 1.0f, 1.0f, -8.0f } },   // far
        { { 2.0f, -1.0f, -8.0f }, { 4.0f, 1.0f, -6.0f } },     // far
        { { -1.0f, 3.0f, -3.0f }, { 1.0f, 5.0f, 3.0f } },      // straddles z = 0
        { { 5.0f, -1.0f, -4.0f }, { 7.0f, 1.0f, 2.0f } },      // straddles, centre behind
    };
    DominantAxisIndex index;
    index.Build(boxes);
    index.SetView(cam);
    index.SetViewDepthEnabled(true);
    index.SetViewDepthT(0.5f);

    CHECK(index.GetStraddleCount() == 2);
    CHECK(index.GetNearCount() == 3); // 2 near + the straddler centred on the plane
    CHECK(index.GetFarCount() == 3);  // 2 far + the straddler centred behind
    CHECK(index.GetNearCount() + index.GetFarCount() == boxes.size());
    // Tight child boxes from the REAL boxes: the FAR straddler reaches z = 2.
    CHECK(index.GetFarBounds().max.z == 2.0f);

    BruteForceIndex oracle;
    oracle.Build(boxes);
    std::vector<std::size_t> expect;
    std::vector<std::size_t> got;
    const Frustum f = MakeBoxFrustum({ 0.0f, 0.0f, 0.0f }, 50.0f);
    oracle.Query(f, expect);
    index.Query(f, got);
    CHECK(SameSet(expect, got));
    std::printf("straddle policy (centre side): near %zu, far %zu, %zu straddlers, far box max.z "
                "%.2f (== 2), oracle-equal\n",
                index.GetNearCount(), index.GetFarCount(), index.GetStraddleCount(),
                static_cast<double>(index.GetFarBounds().max.z));
}

// ---- predictor injection (neural-index-real-predictor) ----------------------

namespace {

/// Scripted SplitPredictor. Answers (axis, offset) as given, rejects
/// (valid == false), or throws; counts its calls and records the feature length.
class FakePredictor final : public nosp::neural::SplitPredictor {
public:
    enum class Mode { Answer, Reject, Throw };

    FakePredictor(int axis, float offset, Mode mode = Mode::Answer) noexcept
        : axis_(axis), offset_(offset), mode_(mode) {}

    bool Predict(std::span<const float> features, nosp::neural::SplitPrediction& out) override {
        ++calls;
        lastFeatureCount = features.size();
        if (mode_ == Mode::Throw) {
            throw std::runtime_error("FakePredictor: scripted failure");
        }
        if (mode_ == Mode::Reject) {
            out.valid = false;
            return true;
        }
        out.axis = axis_;
        out.offset = offset_;
        out.valid = true;
        return true;
    }
    [[nodiscard]] const char* Name() const noexcept override { return "FakePredictor"; }

    int calls = 0;
    std::size_t lastFeatureCount = 0;

private:
    int axis_;
    float offset_;
    Mode mode_;
};

} // namespace

/// U: the injected predictor's answer is the split, and it is fed the encoded pose.
void TestInjectedPredictorDrivesSplit() {
    auto boxes = GenerateRandomScene(50, 999);
    FakePredictor fake(2, 0.3f);
    NOSPNeuralIndex nospIndex(&fake);
    nospIndex.Build(boxes);
    CHECK(nospIndex.GetPredictor() == &fake);

    nospIndex.SetView(OrbitCamera(0.4f, 60.0f, 10.0f));
    CHECK(fake.calls == 1);
    CHECK(fake.lastFeatureCount == nosp::neural::PoseTensorEncoder::kBaseFeatureDim);
    CHECK(nospIndex.GetActiveSplit().axis == 2);
    CHECK(nospIndex.GetActiveSplit().offset == 0.3f);
    CHECK(nospIndex.GetTelemetry().inferenceCalls == 1);
    CHECK(nospIndex.GetTelemetry().rejectedPredictions == 0);
}

/// N: no predictor means SetView() throws and leaves the index untouched.
void TestNoPredictorThrows() {
    auto boxes = GenerateRandomScene(50, 999);
    NOSPNeuralIndex nospIndex;
    nospIndex.Build(boxes);
    const SpatialSplit before = nospIndex.GetActiveSplit();
    const Camera3D cam = OrbitCamera(0.4f, 60.0f, 10.0f);

    bool threw = false;
    try {
        nospIndex.SetView(cam);
    } catch (const std::logic_error&) {
        threw = true;
    }
    CHECK(threw);
    CHECK(nospIndex.GetActiveSplit().axis == before.axis);
    CHECK(nospIndex.GetActiveSplit().offset == before.offset);
    CHECK(nospIndex.GetTelemetry().inferenceCalls == 0);

    // A manual split needs no predictor.
    nospIndex.SetSplit({ 1, 0.5f });
    CHECK(nospIndex.GetActiveSplit().axis == 1);

    // Installing a predictor lifts the refusal; clearing it restores the refusal.
    FakePredictor fake(0, 0.5f);
    nospIndex.SetPredictor(&fake);
    nospIndex.SetView(cam);
    CHECK(nospIndex.GetActiveSplit().axis == 0);

    nospIndex.SetPredictor(nullptr);
    threw = false;
    try {
        nospIndex.SetView(cam);
    } catch (const std::logic_error&) {
        threw = true;
    }
    CHECK(threw);
}

/// U: a predictor answer that fails the sanity checks keeps the previous split
/// and is counted; an offset outside [0, 1] is clamped, not rejected.
void TestRejectedPredictionKeepsSplit() {
    auto boxes = GenerateRandomScene(50, 999);
    const Camera3D cam = OrbitCamera(0.4f, 60.0f, 10.0f);
    NOSPNeuralIndex nospIndex;
    nospIndex.Build(boxes);
    nospIndex.SetSplit({ 2, 0.3f });

    FakePredictor reject(0, 0.5f, FakePredictor::Mode::Reject);
    nospIndex.SetPredictor(&reject);
    nospIndex.SetView(cam);
    CHECK(nospIndex.GetActiveSplit().axis == 2);
    CHECK(nospIndex.GetActiveSplit().offset == 0.3f);

    FakePredictor badAxis(3, 0.5f);
    nospIndex.SetPredictor(&badAxis);
    nospIndex.SetView(cam);
    CHECK(nospIndex.GetActiveSplit().axis == 2);

    FakePredictor nanOffset(1, kNaN);
    nospIndex.SetPredictor(&nanOffset);
    nospIndex.SetView(cam);
    CHECK(nospIndex.GetActiveSplit().axis == 2);
    CHECK(nospIndex.GetActiveSplit().offset == 0.3f);

    CHECK(nospIndex.GetTelemetry().rejectedPredictions == 3);
    CHECK(nospIndex.GetTelemetry().inferenceCalls == 3); // three SetView calls so far, one inference each

    FakePredictor wide(1, 1.7f);
    nospIndex.SetPredictor(&wide);
    nospIndex.SetView(cam);
    CHECK(nospIndex.GetActiveSplit().axis == 1);
    CHECK(nospIndex.GetActiveSplit().offset == 1.0f);
    CHECK(nospIndex.GetTelemetry().rejectedPredictions == 3);
}

/// U: a predictor that throws propagates the exception; nothing is applied.
void TestPredictorThrowPropagates() {
    auto boxes = GenerateRandomScene(50, 999);
    FakePredictor thrower(0, 0.5f, FakePredictor::Mode::Throw);
    NOSPNeuralIndex nospIndex(&thrower);
    nospIndex.Build(boxes);
    nospIndex.SetSplit({ 2, 0.3f });

    bool threw = false;
    try {
        nospIndex.SetView(OrbitCamera(0.4f, 60.0f, 10.0f));
    } catch (const std::runtime_error&) {
        threw = true;
    }
    CHECK(threw);
    CHECK(nospIndex.GetActiveSplit().axis == 2);
    CHECK(nospIndex.GetActiveSplit().offset == 0.3f);
    CHECK(nospIndex.GetTelemetry().inferenceCalls == 0);
    CHECK(nospIndex.GetTelemetry().rejectedPredictions == 0);
}

/// G: whatever split an injected predictor returns, the visible SET equals
/// BruteForceIndex's, with the view-depth mode off and on, over 64 orbit cameras
/// and 1k boxes. Non-vacuity: the orbit must still see partial frusta.
void TestParityAllPredictors() {
    constexpr int kOrbitCount = 64;
    constexpr float kRadius = 60.0f;
    constexpr float kHeight = 15.0f;
    constexpr float kAspect = 16.0f / 9.0f;
    constexpr float kNear = 0.1f;
    constexpr float kFar = 500.0f;
    const float kTwoPi = 6.28318530717959f;

    auto boxes = GenerateRandomScene(1000, 1234);
    BruteForceIndex oracle;
    oracle.Build(boxes);

    struct Case { int axis; float offset; };
    const Case cases[] = { { 0, 0.05f }, { 1, 0.5f }, { 2, 0.95f }, { 1, 0.0f }, { 0, 1.0f }, { 2, 0.25f } };

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> nospVisible;
    oracleVisible.reserve(boxes.size());
    nospVisible.reserve(boxes.size());
    bool sawPartial = false;

    for (const Case& c : cases) {
        FakePredictor fake(c.axis, c.offset);
        NOSPNeuralIndex nospIndex(&fake);
        nospIndex.Build(boxes);

        for (int mode = 0; mode < 2; ++mode) {
            nospIndex.SetViewDepthEnabled(mode == 1);
            nospIndex.SetViewDepthT(0.5f);
            for (int i = 0; i < kOrbitCount; ++i) {
                const float angle = kTwoPi * static_cast<float>(i) / static_cast<float>(kOrbitCount);
                const Camera3D cam = OrbitCamera(angle, kRadius, kHeight);
                nosp::benchmark::PrepareBackendForView(nospIndex, cam);

                const Frustum frustum = nosp::render::MakeFrustumFromCamera(cam, kAspect, kNear, kFar);
                oracleVisible.clear();
                nospVisible.clear();
                oracle.Query(frustum, oracleVisible);
                nospIndex.Query(frustum, nospVisible);

                if (!oracleVisible.empty() && oracleVisible.size() < boxes.size()) sawPartial = true;
                CHECK(SameSet(nospVisible, oracleVisible));
            }
        }

        CHECK(fake.calls == 2 * kOrbitCount);
        CHECK(nospIndex.GetActiveSplit().axis == c.axis);
        CHECK(nospIndex.GetActiveSplit().offset == c.offset);
    }
    CHECK(sawPartial);
}

int main() {
    std::printf("Running nosp neural index unit tests...\n");

    TestOracleParity();
    TestOrbitReplayParity();
    TestIViewDependentInterface();
    TestSubvolumeRejection();
    TestDynamicUpdate();
    TestEmptyAndDegenerateScenes();
    TestViewDepthOffIsUnchanged();
    TestViewDepthSetParityWithOracle();
    TestViewDepthNearFirstOrdering();
    TestViewDepthSliderAndDegeneratePaths();
    TestViewDepthDynamicUpdate();
    TestViewDepthZeroAllocationQuery();
    TestRepartitionTouchesOnlyChangedGroups();
    TestGroupRepartitionParityOverSeededPath();
    TestSteadyStateRepartitionZeroAllocation();
    TestViewDepthBoxClassifier();
    TestViewDepthStraddlePolicy();
    TestInjectedPredictorDrivesSplit();
    TestNoPredictorThrows();
    TestRejectedPredictionKeepsSplit();
    TestPredictorThrowPropagates();
    TestParityAllPredictors();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
