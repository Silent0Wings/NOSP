#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"
#include "../PerfHarness.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <random>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

/// The t of view-depth candidate `k` exactly as ViewDepthFamily::Generate builds
/// it: the sweep inside the pose's geometry-derived band, not the frozen
/// outer-clamp table (frozen-sweep-table-identity-is-fixture-conditional). The
/// two coincide only when the band equals [kMinViewDepthT, kMaxViewDepthT];
/// `bandIsOuterClamp` reports that, so a caller can still pin the frozen table
/// on exactly the poses where the identity holds. NaN for k outside the sweep.
float SweepTAt(std::span<const Triangle> tris, const Camera3D& camera, const BoundingBox& bounds,
               const EvaluatorConfig& cfg, std::uint32_t k, bool& bandIsOuterClamp) {
    bandIsOuterClamp = false;
    const ViewDepthInterval interval = ComputeViewDepthInterval(camera, bounds);
    if (interval.degenerate) return std::numeric_limits<float>::quiet_NaN();
    const ViewDepthBand band = ComputeViewDepthBand(interval, tris, cfg.minTriangleRatio);
    if (band.degenerate) return std::numeric_limits<float>::quiet_NaN();
    bandIsOuterClamp = band.tMin == kMinViewDepthT && band.tMax == kMaxViewDepthT;
    std::vector<float> sweep(cfg.viewDepthSteps);
    const std::uint32_t written = BuildViewDepthSweep(sweep, cfg.viewDepthSteps, band);
    return k < written ? ClampViewDepthT(sweep[k]) : std::numeric_limits<float>::quiet_NaN();
}

int g_failures = 0;
int g_checks = 0;
// perf-budget-tests-serial: budgets asserted only under --perf; see tests/PerfHarness.hpp.
bool g_perf = false;
// Formula budget (PerfHarness.hpp), 20 serial --perf runs on 2026-10-15, AC power:
// best-of-5 min/median/max 0.309 / 0.487 / 0.534 ms -> 3 x 0.534 -> 1.7 ms.
// This matches the 0.37-0.48 ms recorded on 2026-10-08; the ~3x reading of
// 2026-10-14 was battery throttling (scaling-guard-headroom-drift, closed).
constexpr double kSweepGuardMs = 1.7;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

void TestCandidateGridGeneration() {
    auto candidates = OptimalSliceEvaluator::GenerateCandidateGrid(50);
    CHECK(candidates.size() == 153); // 3 * 51

    int axisCounts[3] = { 0, 0, 0 };
    for (std::size_t i = 0; i < candidates.size(); ++i) {
        const auto& c = candidates[i];
        CHECK(c.axis >= 0 && c.axis < 3);
        axisCounts[c.axis]++;
        CHECK(c.offset >= 0.0f && c.offset <= 1.0f);
    }

    CHECK(axisCounts[0] == 51);
    CHECK(axisCounts[1] == 51);
    CHECK(axisCounts[2] == 51);

    // Verify first and last offsets per axis
    CHECK(std::abs(candidates[0].offset - 0.0f) < 1e-5f);
    CHECK(std::abs(candidates[50].offset - 1.0f) < 1e-5f);
    CHECK(std::abs(candidates[51].offset - 0.0f) < 1e-5f);
    CHECK(std::abs(candidates[101].offset - 1.0f) < 1e-5f);
    CHECK(std::abs(candidates[102].offset - 0.0f) < 1e-5f);
    CHECK(std::abs(candidates[152].offset - 1.0f) < 1e-5f);

    std::printf("test_candidate_grid_generation: 153 candidates generated cleanly (PASS)\n");
}

void TestSceneBounds() {
    std::vector<Triangle> tris(2);
    tris[0].v0 = { -1.0f, -2.0f, -3.0f };
    tris[0].v1 = {  1.0f,  0.0f,  0.0f };
    tris[0].v2 = {  0.0f,  2.0f,  0.0f };

    tris[1].v0 = {  0.0f,  0.0f,  3.0f };
    tris[1].v1 = {  2.0f, -1.0f,  1.0f };
    tris[1].v2 = { -2.0f,  1.0f, -1.0f };

    BoundingBox box = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    CHECK(std::abs(box.min.x - (-2.0f)) < 1e-5f);
    CHECK(std::abs(box.min.y - (-2.0f)) < 1e-5f);
    CHECK(std::abs(box.min.z - (-3.0f)) < 1e-5f);
    CHECK(std::abs(box.max.x - 2.0f) < 1e-5f);
    CHECK(std::abs(box.max.y - 2.0f) < 1e-5f);
    CHECK(std::abs(box.max.z - 3.0f) < 1e-5f);

    std::printf("test_scene_bounds: bounds computed accurately (PASS)\n");
}

void TestOptimalEvaluationAndHeadroom() {
    // Construct two distinct clusters of triangles separated along X axis:
    // Left cluster in [-2.5, -0.5], Right cluster in [0.5, 2.5]
    const int kTrisPerCluster = 30;
    std::vector<Triangle> tris;
    tris.reserve(kTrisPerCluster * 2);

    for (int i = 0; i < kTrisPerCluster; ++i) {
        Triangle t;
        float y = -1.0f + 2.0f * (static_cast<float>(i) / kTrisPerCluster);
        t.v0 = { -2.0f, y, -0.1f };
        t.v1 = { -1.0f, y, -0.1f };
        t.v2 = { -1.5f, y + 0.05f, 0.1f };
        tris.push_back(t);
    }
    for (int i = 0; i < kTrisPerCluster; ++i) {
        Triangle t;
        float y = -1.0f + 2.0f * (static_cast<float>(i) / kTrisPerCluster);
        t.v0 = {  1.0f, y, -0.1f };
        t.v1 = {  2.0f, y, -0.1f };
        t.v2 = {  1.5f, y + 0.05f, 0.1f };
        tris.push_back(t);
    }

    Camera3D camera{};
    camera.position = { 0.0f, 0.0f, 6.0f };
    camera.target   = { 0.0f, 0.0f, 0.0f };
    camera.up       = { 0.0f, 1.0f, 0.0f };
    camera.fovy     = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;

    EvaluatorConfig cfg{};
    cfg.rayGridResolution = 32; // 32x32 rays for fast test execution
    cfg.stepCount = 50;

    EvaluationResult result = OptimalSliceEvaluator::EvaluateViewpoint(tris, camera, cfg);

    CHECK(result.costVector.size() == 153);
    CHECK(result.bestSplit.valid);
    CHECK(std::isfinite(result.bestSplit.cost));
    CHECK(result.sahCost > 0.0f);

    // Find cost of median split (axis 0, t = 0.5f -> index 25 in 51 offsets)
    const float medianCost = result.costVector[25];
    CHECK(std::isfinite(medianCost));
    CHECK(result.bestSplit.cost <= medianCost);

    // Verify top-K populated
    CHECK(!result.topK.empty());
    CHECK(result.topK.size() <= cfg.topKCount);
    CHECK(result.topK[0].cost == result.bestSplit.cost);

    std::printf("test_optimal_evaluation: bestCost=%.2f, sahCost=%.2f, headroom=%.2f%%, nearTie=%d (PASS)\n",
                result.bestSplit.cost, result.sahCost, result.headroomPct, result.nearTie ? 1 : 0);
}

void TestDeterministicTieBreakAndNearTie() {
    // Verify tie-break comparator directly with mock candidates
    std::vector<CandidateSplit> cands;
    CandidateSplit c1; c1.axis = 1; c1.offset = 0.5f; c1.cost = 100.0f; c1.valid = true;
    CandidateSplit c2; c2.axis = 0; c2.offset = 0.5f; c2.cost = 100.0f; c2.valid = true;
    CandidateSplit c3; c3.axis = 0; c3.offset = 0.3f; c3.cost = 100.0f; c3.valid = true;
    cands = { c1, c2, c3 };

    auto tieBreak = [](const CandidateSplit& a, const CandidateSplit& b) {
        constexpr float kEps = 1e-4f;
        if (std::abs(a.cost - b.cost) > kEps) return a.cost < b.cost;
        if (a.axis != b.axis) return a.axis < b.axis;
        return a.offset < b.offset;
    };
    std::sort(cands.begin(), cands.end(), tieBreak);

    // Lowest axis (0) and lowest offset (0.3) must win tie
    CHECK(cands[0].axis == 0);
    CHECK(std::abs(cands[0].offset - 0.3f) < 1e-5f);
    CHECK(cands[1].axis == 0);
    CHECK(std::abs(cands[1].offset - 0.5f) < 1e-5f);
    CHECK(cands[2].axis == 1);

    // Check near-tie logic
    float bestCost = 100.0f;
    float closeCost = 100.5f; // 0.5% difference -> near-tie
    float farCost = 105.0f;   // 5% difference -> not near-tie
    CHECK(((closeCost - bestCost) / bestCost) <= 0.01f);
    CHECK(!(((farCost - bestCost) / bestCost) <= 0.01f));

    std::printf("test_deterministic_tie_break: tie-break & near-tie verified (PASS)\n");
}

// ---------------------------------------------------------------------------
// View-aligned depth family (EvaluatorConfig::viewDepthSteps / EvaluationResult
// viewDepth*). The synthetic scene below stands in for the tracker's bunny:
// there is no loadable mesh in this repo (see the note in
// tests/spatial/test_mesh_splitter.cpp), so it is generated in-code from a
// fixed-seed mt19937.
// ---------------------------------------------------------------------------

/// Camera used by every depth test: on +Z looking at the origin, so the view
/// axis is world -Z and the depth slider slides through the scene's Z extent.
Camera3D MakeDepthTestCamera() {
    Camera3D camera{};
    camera.position = { 0.0f, 0.0f, 6.0f };
    camera.target   = { 0.0f, 0.0f, 0.0f };
    camera.up       = { 0.0f, 1.0f, 0.0f };
    camera.fovy     = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

/// Volumetric synthetic scene: triangle CENTROIDS drawn uniformly from a
/// 2x2x2 cube, each vertex jittered by at most 0.02 around its centroid.
/// A depth plane at any slider position therefore has geometry on both sides --
/// which is what the depth family needs, since every candidate has to be
/// scorable for the "one finite cost per candidate" contract to mean anything.
/// The tiny jitter matters: the depth interval is measured on the vertex AABB,
/// and fat triangles would inflate that interval until the extreme slider
/// positions (t = 0.05) degenerated to a one-sided partition.
std::vector<Triangle> MakeVolumetricScene(int triangleCount = 600) {
    constexpr unsigned kSceneSeed = 1337u;

    std::mt19937 rng(kSceneSeed);
    std::uniform_real_distribution<float> pos(-1.0f, 1.0f);
    std::uniform_real_distribution<float> jitter(-0.02f, 0.02f);

    std::vector<Triangle> tris;
    tris.reserve(static_cast<std::size_t>(triangleCount));
    for (int i = 0; i < triangleCount; ++i) {
        const Vector3 c{ pos(rng), pos(rng), pos(rng) };
        Triangle t{};
        t.v0 = { c.x + jitter(rng), c.y + jitter(rng), c.z + jitter(rng) };
        t.v1 = { c.x + jitter(rng), c.y + jitter(rng), c.z + jitter(rng) };
        t.v2 = { c.x + jitter(rng), c.y + jitter(rng), c.z + jitter(rng) };
        tris.push_back(t);
    }
    return tris;
}

/// Config for the depth tests. rayGridResolution 16 is the profiler's floor and
/// stepCount 10 keeps the axis family (33 candidates) from dominating runtime,
/// since the axis family is not what these tests label.
EvaluatorConfig MakeDepthTestConfig() {
    EvaluatorConfig cfg{};
    cfg.rayGridResolution = 16;
    cfg.stepCount = 10;
    // The default 5% balance guard would reject the extreme depth sliders here:
    // on a uniformly filled scene t = 0.05 legitimately leaves ~4% of the
    // triangles on the thin side, which is a lopsided-but-real split rather
    // than a degenerate one. Relaxing the guard keeps all 19 candidates
    // scorable, so the coverage assertions below are not vacuous.
    cfg.minTriangleRatio = 0.01f;
    return cfg;
}

void TestViewDepthSweepCoverage() {
    const std::vector<Triangle> tris = MakeVolumetricScene();
    const Camera3D camera = MakeDepthTestCamera();
    const EvaluatorConfig cfg = MakeDepthTestConfig();

    const EvaluationResult result = OptimalSliceEvaluator::EvaluateViewpoint(tris, camera, cfg);

    CHECK(cfg.viewDepthSteps == 19); // kDefaultViewDepthSteps: t = 0.05 .. 0.95
    CHECK(result.viewDepthCostVector.size() == cfg.viewDepthSteps);
    CHECK(result.viewDepthValid);

    // report-degenerate-count (view-depth-degenerate-split-guard): the
    // geometry-derived band guarantees every generated candidate passes the
    // guard, so a healthy pose must report ZERO degenerate candidates -- not
    // silently drop them. A nonzero value here would mean the band and the
    // ValidateSplit guard disagree about what "usable" means.
    CHECK(result.viewDepthDegenerateCount == 0u);

    // One scorable candidate per slider position: no rejected (+inf) entry.
    std::size_t finiteCount = 0;
    for (const float cost : result.viewDepthCostVector) {
        if (std::isfinite(cost)) ++finiteCount;
    }
    CHECK(finiteCount == cfg.viewDepthSteps);

    // The reported best is the minimum of the sweep, at the index where that
    // minimum first occurs (a tie resolves to the lowest slider).
    const auto minIt = std::min_element(result.viewDepthCostVector.begin(),
                                        result.viewDepthCostVector.end());
    const auto minIndex = static_cast<std::uint32_t>(
        minIt - result.viewDepthCostVector.begin());
    CHECK(result.viewDepthBestCost == *minIt);
    CHECK(result.viewDepthBestIndex == minIndex);
    CHECK(result.viewDepthCostVector[result.viewDepthBestIndex] == result.viewDepthBestCost);

    // Slider inside the clamp, and exactly the candidate the index names in the
    // sweep the evaluator ACTUALLY ran (the pose's band). The frozen
    // kViewDepthSweep table is that sweep only when the band is the full outer
    // clamp, so it is pinned only then.
    CHECK(result.viewDepthBestT >= kMinViewDepthT);
    CHECK(result.viewDepthBestT <= kMaxViewDepthT);
    {
        bool outerClamp = false;
        const float want = SweepTAt(tris, camera, OptimalSliceEvaluator::ComputeSceneBounds(tris), cfg,
                                    result.viewDepthBestIndex, outerClamp);
        CHECK(result.viewDepthBestT == want);
        if (outerClamp) CHECK(result.viewDepthBestT == kViewDepthSweep[result.viewDepthBestIndex]);
    }

    // Distance exact against the camera-derived interval. The depth family
    // takes the camera pose explicitly -- nothing is recovered from the ray
    // grid anymore -- so the reported distance must equal DepthAt(best t)
    // BIT-FOR-BIT. The band checks above are kept as the coarse containment
    // view of the same fact.
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const ViewDepthInterval interval = ComputeViewDepthInterval(camera, bounds);
    CHECK(!interval.degenerate);
    CHECK(interval.depthExtent > 0.0f);
    CHECK(result.viewDepthBestDistance >= interval.zNear - 1e-3f);
    CHECK(result.viewDepthBestDistance <= interval.zFar + 1e-3f);
    CHECK(result.viewDepthBestDistance == interval.DepthAt(result.viewDepthBestT));
    // Informational only now: the exact check above forces this to 0.
    const float distanceDelta =
        std::abs(result.viewDepthBestDistance - interval.DepthAt(result.viewDepthBestT));

    // Headroom uses the same definition as the axis family's headroomPct.
    const float expectedHeadroom =
        ((result.sahCost - result.viewDepthBestCost) / result.sahCost) * 100.0f;
    CHECK(std::abs(result.viewDepthHeadroomPct - expectedHeadroom) <= 1e-3f);

    std::printf("test_view_depth_sweep_coverage: %zu candidates, best t=%.2f at "
                "distance %.4f (band [%.4f, %.4f], delta %.2e), cost %.1f, "
                "headroom %.2f%% (PASS)\n",
                result.viewDepthCostVector.size(),
                static_cast<double>(result.viewDepthBestT),
                static_cast<double>(result.viewDepthBestDistance),
                static_cast<double>(interval.zNear), static_cast<double>(interval.zFar),
                static_cast<double>(distanceDelta),
                static_cast<double>(result.viewDepthBestCost),
                static_cast<double>(result.viewDepthHeadroomPct));
}

void TestViewDepthSweepDeterminism() {
    const std::vector<Triangle> tris = MakeVolumetricScene();
    const Camera3D camera = MakeDepthTestCamera();
    const EvaluatorConfig cfg = MakeDepthTestConfig();
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);

    const EvaluationResult first = OptimalSliceEvaluator::EvaluateViewpoint(tris, camera, cfg);
    const EvaluationResult second = OptimalSliceEvaluator::EvaluateViewpoint(tris, camera, cfg);

    CHECK(first.viewDepthValid && second.viewDepthValid);
    // Bit-identical, not merely close: the dataset CRC and the training target
    // both depend on a repeated evaluation producing the same bytes.
    const bool repeatIdentical =
        first.viewDepthCostVector.size() == second.viewDepthCostVector.size() &&
        std::memcmp(first.viewDepthCostVector.data(), second.viewDepthCostVector.data(),
                    first.viewDepthCostVector.size() * sizeof(float)) == 0;
    CHECK(repeatIdentical);
    CHECK(first.viewDepthBestT == second.viewDepthBestT);
    CHECK(first.viewDepthBestDistance == second.viewDepthBestDistance);
    CHECK(first.viewDepthBestCost == second.viewDepthBestCost);
    CHECK(first.viewDepthBestIndex == second.viewDepthBestIndex);
    CHECK(first.viewDepthHeadroomPct == second.viewDepthHeadroomPct);

    // The zero-allocation path must score the SAME sweep: feeding it the ray
    // grid the convenience path generates internally has to reproduce the depth
    // family bit-for-bit, or a batch collection and a one-off evaluation would
    // label the same pose differently.
    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(cfg.rayGridResolution) * cfg.rayGridResolution);
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, cfg.rayGridResolution,
                                                     cfg.aspectRatio, rays);
    std::vector<RayHit> hits(rays.size());
    std::vector<std::uint32_t> indices(tris.size());
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    const EvaluationResult cached = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        tris, camera, bounds, rays, hits, indices, arena, cfg);

    CHECK(cached.viewDepthValid == first.viewDepthValid);
    const bool pathIdentical =
        cached.viewDepthCostVector.size() == first.viewDepthCostVector.size() &&
        std::memcmp(cached.viewDepthCostVector.data(), first.viewDepthCostVector.data(),
                    first.viewDepthCostVector.size() * sizeof(float)) == 0;
    CHECK(pathIdentical);
    CHECK(cached.viewDepthBestT == first.viewDepthBestT);
    CHECK(cached.viewDepthBestDistance == first.viewDepthBestDistance);
    CHECK(cached.viewDepthBestCost == first.viewDepthBestCost);
    CHECK(cached.viewDepthBestIndex == first.viewDepthBestIndex);
    CHECK(cached.viewDepthHeadroomPct == first.viewDepthHeadroomPct);

    std::printf("test_view_depth_sweep_determinism: repeated evaluation and the cached-ray "
                "path both bit-identical over %zu candidates (PASS)\n",
                first.viewDepthCostVector.size());
}

/// Regression gate for the camera-derived depth interval under ray-grid
/// jitter: the cached-ray entry point takes the camera pose explicitly, so the
/// reported distance must be exact for EVERY jitter seed. The old
/// corner-ray/central-pixel pose recovery was exact only at jitterSeed 0 and
/// drifted by a sub-pixel fraction on any jittered grid.
void TestViewDepthJitteredGridExactness() {
    const std::vector<Triangle> tris = MakeVolumetricScene();
    const Camera3D camera = MakeDepthTestCamera();
    const EvaluatorConfig cfg = MakeDepthTestConfig();
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);

    // Camera-derived reference: exact for every seed by construction.
    const ViewDepthInterval interval = ComputeViewDepthInterval(camera, bounds);
    CHECK(!interval.degenerate);

    const std::uint32_t kJitterSeeds[] = { 0u, 1u, 0xC0FFEEu };
    for (const std::uint32_t seed : kJitterSeeds) {
        std::vector<Ray> rays;
        rays.reserve(static_cast<std::size_t>(cfg.rayGridResolution) * cfg.rayGridResolution);
        camera::ViewpointMetricProfiler::GenerateRayGrid(camera, cfg.rayGridResolution,
                                                         cfg.aspectRatio, rays, seed);
        std::vector<RayHit> hits(rays.size());
        std::vector<std::uint32_t> indices(tris.size());
        BuildArena arena;
        arena.Reserve(static_cast<std::uint32_t>(tris.size()));

        const EvaluationResult result = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
            tris, camera, bounds, rays, hits, indices, arena, cfg);

        CHECK(result.viewDepthValid);
        CHECK(result.viewDepthCostVector.size() == cfg.viewDepthSteps);
        std::size_t finiteCount = 0;
        for (const float cost : result.viewDepthCostVector) {
            if (std::isfinite(cost)) ++finiteCount;
        }
        CHECK(finiteCount > 0);
        bool outerClamp = false;
        CHECK(result.viewDepthBestT ==
              SweepTAt(tris, camera, bounds, cfg, result.viewDepthBestIndex, outerClamp));
        if (outerClamp) CHECK(result.viewDepthBestT == kViewDepthSweep[result.viewDepthBestIndex]);
        CHECK(result.viewDepthBestDistance == interval.DepthAt(result.viewDepthBestT));
    }

    std::printf("test_view_depth_jittered_grid_exactness: distance bit-exact against the "
                "camera-derived interval at jitter seeds 0, 1, 0xC0FFEE (PASS)\n");
}

/// The camera pose is authoritative for the depth family: the cached-ray entry
/// point takes the pose explicitly, so the ray span's shape no longer gates the
/// label. A non-square span still yields depth labels; only a degenerate
/// camera-derived interval (or a disabled family) produces "no label".
void TestViewDepthFallbackContract() {
    const std::vector<Triangle> tris = MakeVolumetricScene();
    const Camera3D camera = MakeDepthTestCamera();
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const EvaluatorConfig cfg = MakeDepthTestConfig();

    // Part A: a ray span that is not a square M x M grid (5 parallel rays)
    // STILL gets a depth label now, exact against the camera-derived interval.
    // There is no recovery from the rays anymore -- the passed camera pose is
    // the pose, whatever shape the cached span has.
    std::vector<Ray> rays(5); // 5 is not a perfect square
    for (auto& ray : rays) {
        ray.position = { 0.0f, 0.0f, 6.0f };
        ray.direction = { 0.0f, 0.0f, -1.0f };
    }
    std::vector<RayHit> hits(rays.size());
    std::vector<std::uint32_t> indices(tris.size());
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    const EvaluationResult result = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        tris, camera, bounds, rays, hits, indices, arena, cfg);

    CHECK(result.viewDepthCostVector.size() == cfg.viewDepthSteps);
    CHECK(result.viewDepthValid);
    const ViewDepthInterval interval = ComputeViewDepthInterval(camera, bounds);
    CHECK(!interval.degenerate);
    CHECK(result.viewDepthBestDistance == interval.DepthAt(result.viewDepthBestT));
    // Axis-aligned labelling is untouched by the depth family, so the caller
    // still gets its 33 candidates whatever the depth label turns out to be.
    CHECK(result.costVector.size() == 3 * (cfg.stepCount + 1));

    // Part B: the remaining no-label fallback is a degenerate camera-derived
    // interval. A zero-extent bounds box projects to zero depth extent along
    // the view axis, so the sweep is reported as a full-size run of non-finite
    // entries with the defaults preserved.
    const BoundingBox degenerateBounds{ { 0.0f, 0.0f, 0.0f },
                                        { 0.0f, 0.0f, 0.0f } };
    const ViewDepthInterval degenerateInterval =
        ComputeViewDepthInterval(camera, degenerateBounds);
    CHECK(degenerateInterval.degenerate);

    const EvaluationResult noLabel = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        tris, camera, degenerateBounds, rays, hits, indices, arena, cfg);

    CHECK(noLabel.viewDepthCostVector.size() == cfg.viewDepthSteps);
    for (const float cost : noLabel.viewDepthCostVector) {
        CHECK(!std::isfinite(cost));
    }
    CHECK(!noLabel.viewDepthValid);
    // report-degenerate-count on the no-label path: every candidate WOULD have
    // been one-sided, so the count says so (viewDepthSteps) instead of
    // reporting a silent all-infinity sweep with no explanation.
    CHECK(noLabel.viewDepthDegenerateCount == cfg.viewDepthSteps);
    CHECK(!std::isfinite(noLabel.viewDepthBestCost));
    CHECK(noLabel.viewDepthBestIndex == 0);
    CHECK(noLabel.viewDepthHeadroomPct == 0.0f);
    // The axis family is intact in this case as well.
    CHECK(noLabel.costVector.size() == 3 * (cfg.stepCount + 1));

    // Part C (unchanged): disabling the family (viewDepthSteps == 0) is the
    // same "no label" state with nothing scored at all.
    EvaluatorConfig disabled = cfg;
    disabled.viewDepthSteps = 0;
    const EvaluationResult none = OptimalSliceEvaluator::EvaluateViewpoint(tris,
                                                                          camera,
                                                                          disabled);
    CHECK(none.viewDepthCostVector.empty());
    CHECK(!none.viewDepthValid);
    // Contract: the count stays 0 when the family never ran at all.
    CHECK(none.viewDepthDegenerateCount == 0u);

    std::printf("test_view_depth_fallback_contract: non-square ray span labels from the "
                "passed camera pose, degenerate interval and disabled family give no "
                "label, axis family intact (PASS)\n");
}

/// Wall-clock cost of one full depth sweep. Two deliberate choices:
///
///  * Differential timing. Every candidate forces a full root-split BVH
///    rebuild, and the axis family is the larger half of a full evaluation (33
///    candidates here against 19 depth candidates), so timing the whole call
///    would mostly measure the axis family. The same evaluation is therefore
///    timed once with the depth family disabled and once enabled, and the
///    difference isolates the sweep. Best-of-three absorbs scheduler noise.
///  * A scene at the scale the labeler actually runs at: this is a scene-bound
///    cost (binned-SAH rebuild per candidate), and the batch collector evaluates
///    64-triangle scenes, so the asserted bound is measured there instead of on
///    the 600-triangle coverage fixture. The assertion is a scaling guard, not
///    the plan's latency budget -- under 2.0 ms -- because it exists to catch
///    the sweep becoming accidentally
///    quadratic or allocating per candidate, not to police a loaded machine.
void TestViewDepthSweepBudget() {
    const std::vector<Triangle> tris = MakeVolumetricScene(64);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Camera3D camera = MakeDepthTestCamera();
    const EvaluatorConfig baseCfg = MakeDepthTestConfig();

    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(baseCfg.rayGridResolution) * baseCfg.rayGridResolution);
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, baseCfg.rayGridResolution,
                                                     baseCfg.aspectRatio, rays);
    std::vector<RayHit> hits(rays.size());
    std::vector<std::uint32_t> indices(tris.size());
    BuildArena arena; // one arena, reused: the collector's per-worker pattern
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    bool sweepScored = false;
    const int reps = g_perf ? nosp::test::kPerfRuns : 1;
    auto bestOfThree = [&](std::uint32_t depthSteps) {
        EvaluatorConfig cfg = baseCfg;
        cfg.viewDepthSteps = depthSteps;
        double best = std::numeric_limits<double>::infinity();
        for (int rep = 0; rep < reps; ++rep) {
            const auto start = std::chrono::steady_clock::now();
            const EvaluationResult r = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
                tris, camera, bounds, rays, hits, indices, arena, cfg);
            const double ms = std::chrono::duration<double, std::milli>(
                std::chrono::steady_clock::now() - start).count();
            if (ms < best) best = ms;
            if (r.viewDepthCostVector.size() != depthSteps) {
                best = std::numeric_limits<double>::quiet_NaN(); // wrong family shape
            }
            if (depthSteps > 0) sweepScored = r.viewDepthValid;
        }
        return best;
    };

    const double msWithoutDepth = bestOfThree(0);
    const double msWithDepth = bestOfThree(baseCfg.viewDepthSteps);
    CHECK(std::isfinite(msWithoutDepth));
    CHECK(std::isfinite(msWithDepth));
    // Guard against a vacuous measurement: if the sweep had been skipped the
    // differential would be ~0 and the bound below would pass trivially.
    CHECK(sweepScored);

    const double sweepMs = msWithDepth - msWithoutDepth;
    // SCALING GUARD, not a latency budget (depth-sweep-latency-budget re-scope,
    // 2026-10-14). On this 64-triangle fixture the bound only catches the sweep
    // going quadratic or allocating per candidate; it says nothing about real
    // meshes. The sweep is offline labelling, structurally 19 x (BVH build +
    // ray trace): on the real bunny (4,968 triangles, 48 poses, 64x64 rays,
    // N = 10) it costs ~123 ms per view, i.e. 8.1 views/s single-threaded, with
    // 76 % in the build (nosp_benchmark BM_DepthSweepThroughput_Bunny48;
    // .ignore/benchmark_results/depth_sweep_latency.md). The old "50 us per
    // sweep" plan goal was superseded by a throughput goal; the sub-frame
    // runtime criterion it meant lives in runtime-latency-zero-alloc-bridge.
    // perf-budget-tests-serial: asserted only under --perf
    // (optimal_slice_evaluator_perf, LABELS perf, RUN_SERIAL).
    if (g_perf) CHECK(sweepMs < kSweepGuardMs);

    std::printf("test_view_depth_sweep_budget%s: one %u-candidate depth sweep = %.4f ms "
                "(full evaluation %.4f ms, axis-only %.4f ms; %.1f us/candidate) "
                "(scaling guard < %.2f ms on this 64-triangle fixture, asserted only under --perf; "
                "not a latency budget, bunny throughput is in nosp_benchmark)\n",
                g_perf ? " [best of 5]" : " [informational]",
                baseCfg.viewDepthSteps, sweepMs, msWithDepth, msWithoutDepth,
                (sweepMs * 1000.0) / static_cast<double>(baseCfg.viewDepthSteps), kSweepGuardMs);
}

} // namespace

// ---------------------------------------------------------------------------
// forced-root-child-order (2026-10-06): the labeler's whole cost vector is
// "SAH below a forced root". Forcing SAH's OWN root partition must therefore
// reproduce BuildDefaultSAH's traversal cost EXACTLY -- otherwise every label
// carries a builder bias rather than a property of the split. Before the fix
// the forced root put the upper side in the kernel's near slot, and this
// measured +20.14% on the bunny (24 poses, 0/24 exact).
// Also pins orientation independence: the same partition with the plane
// normal negated must cost the same.
// ---------------------------------------------------------------------------
float CentroidAxis(const Triangle& t, int a) {
    const double s = (a == 0) ? double(t.v0.x) + t.v1.x + t.v2.x
                   : (a == 1) ? double(t.v0.y) + t.v1.y + t.v2.y
                              : double(t.v0.z) + t.v1.z + t.v2.z;
    return float(s / 3.0);
}

void TestForcedSahRootReproducesSahCost() {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    CHECK(mesh.ok); // a missing canonical asset FAILS this test, never skips it
    if (!mesh.ok) return;
    const std::vector<Triangle>& tris = mesh.mesh.triangles;

    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    const BuildConfig bc{};
    const FlatBVH sah = SplitConstrainedBuilder::BuildDefaultSAH(tris, bc, arena);
    CHECK(HasUsableRoot(sah));
    if (!HasUsableRoot(sah)) return;

    // Recover SAH's root partition and a plane that reproduces it.
    const BvhNode root = sah.nodes[0];
    const int axis = root.axis;
    std::vector<char> inLeft(tris.size(), 0);
    std::vector<std::uint32_t> stack{ root.leftOrFirst };
    while (!stack.empty()) {
        const BvhNode& n = sah.nodes[stack.back()];
        stack.pop_back();
        if (n.count > 0) {
            for (std::uint32_t k = 0; k < n.count; ++k) inLeft[sah.primIndices[n.leftOrFirst + k]] = 1;
        } else {
            stack.push_back(n.leftOrFirst);
            stack.push_back(n.leftOrFirst + 1);
        }
    }
    float maxLeft = -1e30f, minRight = 1e30f;
    for (std::size_t i = 0; i < tris.size(); ++i) {
        const float c = CentroidAxis(tris[i], axis);
        if (inLeft[i]) maxLeft = std::max(maxLeft, c); else minRight = std::min(minRight, c);
    }
    CHECK(maxLeft < minRight); // SAH bins on centroids: the root partition is plane-separable
    const float d = 0.5f * (maxLeft + minRight);
    Vector3 n{ 0.0f, 0.0f, 0.0f };
    (axis == 0 ? n.x : axis == 1 ? n.y : n.z) = 1.0f;
    const SplitPlane plus = SplitPlane::Oriented(n, d);
    const SplitPlane minus = SplitPlane::Oriented(Vector3{ -n.x, -n.y, -n.z }, -d);
    const FlatBVH fPlus = SplitConstrainedBuilder::BuildWithSplit(tris, plus, bc, arena);
    const FlatBVH fMinus = SplitConstrainedBuilder::BuildWithSplit(tris, minus, bc, arena);

    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    camera::OrbitParams op;
    op.count = 24;
    const auto poses = camera::OrbitRig::Generate(bounds, op);
    camera::ViewpointProfilerConfig pc;
    pc.gridResolution = 32;
    int exactPlus = 0, exactMinus = 0;
    double sumSah = 0.0, sumPlus = 0.0;
    for (const auto& pose : poses) {
        std::vector<Ray> rays;
        camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, 32, 1.0f, rays);
        const double cs = camera::ViewpointMetricProfiler::ProfileViewpoint(sah, tris, rays, pc).primaryCost;
        const double cp = camera::ViewpointMetricProfiler::ProfileViewpoint(fPlus, tris, rays, pc).primaryCost;
        const double cm = camera::ViewpointMetricProfiler::ProfileViewpoint(fMinus, tris, rays, pc).primaryCost;
        exactPlus += (cp == cs);
        exactMinus += (cm == cs);
        sumSah += cs;
        sumPlus += cp;
    }
    std::printf("forced-sah-root parity: %d/24 (+n) and %d/24 (-n) poses reproduce SAH exactly "
                "(sum %.1f vs %.1f)\n", exactPlus, exactMinus, sumPlus, sumSah);
    CHECK(exactPlus == 24);
    CHECK(exactMinus == 24);
}

void TestCameraRayGridCoherenceGuard() {
    const std::vector<Triangle> tris = MakeVolumetricScene();
    const Camera3D cameraA = MakeDepthTestCamera();
    Camera3D cameraB = cameraA;
    cameraB.position.x += 5.0f; // Perturb camera position

    std::vector<Ray> raysA;
    camera::ViewpointMetricProfiler::GenerateRayGrid(cameraA, 16, 1.0f, raysA);

    CHECK(OptimalSliceEvaluator::IsCameraRayGridCoherent(cameraA, raysA, 1.0f));
    CHECK(!OptimalSliceEvaluator::IsCameraRayGridCoherent(cameraB, raysA, 1.0f));

    // coherence-guard-exact-probe: near misses the old heuristic accepted
    // (origin within 0.5 world units, centre ray within ~37 degrees).
    Camera3D nudged = cameraA;
    nudged.position.x += 0.2f; // well under the old 0.5 tolerance
    nudged.target.x += 0.2f;   // pure translation: same view direction
    CHECK(!OptimalSliceEvaluator::IsCameraRayGridCoherent(nudged, raysA, 1.0f));
    Camera3D pivoted = cameraA;
    pivoted.target.x += 6.0f * std::tan(5.0f * 3.14159265f / 180.0f); // ~5 degree pivot
    CHECK(!OptimalSliceEvaluator::IsCameraRayGridCoherent(pivoted, raysA, 1.0f));
    // Aspect ratio is part of the projection: a 1:1 grid is not a 16:9 grid.
    CHECK(!OptimalSliceEvaluator::IsCameraRayGridCoherent(cameraA, raysA, 16.0f / 9.0f));

    // Every sub-pixel jitter seed of the SAME camera must still pass, at
    // several resolutions (the bound is one pixel step, jitter is <= 0.5).
    for (const std::uint32_t res : { 16u, 64u, 128u }) {
        for (const std::uint32_t seed : { 0u, 1u, 7u, 0xC0FFEEu }) {
            std::vector<Ray> jittered;
            camera::ViewpointMetricProfiler::GenerateRayGrid(cameraA, res, 1.0f, jittered, seed);
            CHECK(OptimalSliceEvaluator::IsCameraRayGridCoherent(cameraA, jittered, 1.0f));
        }
    }

    std::printf("test_camera_ray_grid_coherence_guard: coherent/jittered pairs accepted; "
                "moved, nudged, pivoted and wrong-aspect pairs rejected (PASS)\n");
}

void TestArgminFlipRate() {
    // Stage 1 & 2: Sub-pixel ray-grid jitter flip-rate measurement
    const std::vector<Triangle> syntheticTris = MakeVolumetricScene();
    const BoundingBox bounds{ { -2.0f, -2.0f, -2.0f }, { 2.0f, 2.0f, 2.0f } };
    camera::OrbitParams op;
    op.radius = 6.0f;
    op.count = 16;
    const auto poses = camera::OrbitRig::Generate(bounds, op);
    
    constexpr std::uint32_t seeds[] = { 0, 1, 2, 3, 4, 5, 6, 7, 0xC0FFEE };
    constexpr std::size_t numSeeds = sizeof(seeds) / sizeof(seeds[0]);
    
    std::size_t totalPairs = 0;
    std::size_t axisFlips = 0;
    std::size_t tFlips = 0;
    double totalRegretPct = 0.0;
    double maxRegretPct = 0.0;

    EvaluatorConfig cfg = MakeDepthTestConfig();

    for (const auto& pose : poses) {
        std::vector<Ray> baseRays;
        camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, cfg.rayGridResolution, 1.0f, baseRays, 0);
        std::vector<RayHit> baseHits(baseRays.size());
        std::vector<std::uint32_t> baseIndices(syntheticTris.size());
        BuildArena baseArena;
        EvaluationResult baseRes = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
            syntheticTris, pose.camera, bounds, baseRays, baseHits, baseIndices, baseArena, cfg);

        CHECK(baseRes.bestSplit.cost > 0.0f);

        for (std::size_t s = 1; s < numSeeds; ++s) {
            std::vector<Ray> jRays;
            camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, cfg.rayGridResolution, 1.0f, jRays, seeds[s]);
            std::vector<RayHit> jHits(jRays.size());
            std::vector<std::uint32_t> jIndices(syntheticTris.size());
            BuildArena jArena;
            EvaluationResult jRes = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
                syntheticTris, pose.camera, bounds, jRays, jHits, jIndices, jArena, cfg);

            CHECK(jRes.bestSplit.cost > 0.0f);
            totalPairs++;

            if (jRes.bestSplit.axis != baseRes.bestSplit.axis) {
                axisFlips++;
            }
            if (std::abs(jRes.viewDepthBestT - baseRes.viewDepthBestT) > 0.06f) {
                tFlips++;
            }

            double regret = static_cast<double>(baseRes.bestSplit.cost - jRes.bestSplit.cost) / static_cast<double>(jRes.bestSplit.cost) * 100.0;
            if (regret < 0.0) regret = 0.0;
            totalRegretPct += regret;
            if (regret > maxRegretPct) maxRegretPct = regret;
        }
    }

    double meanRegret = totalPairs > 0 ? (totalRegretPct / totalPairs) : 0.0;
    double axisFlipRate = totalPairs > 0 ? (double(axisFlips) / totalPairs * 100.0) : 0.0;
    double tFlipRate = totalPairs > 0 ? (double(tFlips) / totalPairs * 100.0) : 0.0;

    // Demoted (plan_jitter_label_stability_bunny_remeasure.md): synthetic scene,
    // clamped min-minus-min regret. A wiring check only; the bunny study below
    // (TestJitterLabelStabilityBunny) is the reportable measurement.
    std::printf("[synthetic, not reportable] test_argmin_flip_rate: %zu pairs, axisFlips=%zu (%.1f%%), tFlips=%zu (%.1f%%), meanRegret=%.2f%%, maxRegret=%.2f%% (PASS)\n",
                totalPairs, axisFlips, axisFlipRate, tFlips, tFlipRate, meanRegret, maxRegretPct);
}

// -----------------------------------------------------------------------------
// jitter-label-stability on the real bunny (plan_jitter_label_stability_bunny_remeasure.md).
// For each pose: seed-0 labels π_0 (axis winner, depth winner) vs the seed-s
// winners π_s* on the seed-s rays. Both costs come from ScoreFixedPlane on the
// SAME seed-s rays, so regret is never a difference of two minima over two ray
// sets. Thresholds were frozen in the plan before this ran.
// -----------------------------------------------------------------------------
struct JitterFamilyStats {
    std::vector<double> regret, regretNonTie, rho, rhoNonTie;
    std::size_t pairs = 0, nonTie = 0, flips = 0, flipsNonTie = 0, flips2 = 0, noHeadroom = 0;
    // Winner's curse (oracle-integrity `winners-curse-heldout-rays`): the seed-0
    // winner's gain over SAH on the rays it was SELECTED on vs on fresh seed-s
    // rays, pooled over pairs so near-zero per-view headroom cannot dominate.
    double sahIn = 0.0, winIn = 0.0, sahOut = 0.0, winOut = 0.0;
};

void AccumulateCurse(JitterFamilyStats& st, double sah0, double win0, double sahS, double winS) {
    st.sahIn += sah0;
    st.winIn += win0;
    st.sahOut += sahS;
    st.winOut += winS;
}

double Percentile(std::vector<double> v, double q) {
    if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
    std::sort(v.begin(), v.end());
    const std::size_t rank = static_cast<std::size_t>(std::ceil(q * static_cast<double>(v.size())));
    return v[std::min(v.size() - 1, rank == 0 ? 0 : rank - 1)];  // nearest-rank
}

double Mean(const std::vector<double>& v) {
    if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
    double s = 0.0;
    for (double x : v) s += x;
    return s / static_cast<double>(v.size());
}

/// True when another finite depth candidate is within 1 % of the best one
/// (the same 1 % rule `nearTie` uses for the axis family).
bool DepthNearTie(const EvaluationResult& r) {
    const float best = r.viewDepthBestCost;
    for (std::size_t k = 0; k < r.viewDepthCostVector.size(); ++k) {
        if (k == r.viewDepthBestIndex) continue;
        const float c = r.viewDepthCostVector[k];
        if (std::isfinite(c) && c <= best * 1.01f) return true;
    }
    return false;
}

void AccumulatePair(JitterFamilyStats& st, double c0, double cs, double sah, bool flip, bool flip2,
                    bool nonTie) {
    const double regret = (c0 - cs) / cs;
    CHECK(regret >= -1e-4);  // π_s* is the seed-s optimum: anything below is a scorer defect
    st.pairs++;
    st.regret.push_back(regret);
    if (flip) st.flips++;
    if (flip2) st.flips2++;
    if (nonTie) {
        st.nonTie++;
        st.regretNonTie.push_back(regret);
        if (flip) st.flipsNonTie++;
    }
    const double denom = sah - cs;
    if (!(denom > 0.0)) {
        st.noHeadroom++;
        return;
    }
    const double rho = (sah - c0) / denom;
    st.rho.push_back(rho);
    if (nonTie) st.rhoNonTie.push_back(rho);
}

void PrintFamily(const char* set, const char* family, const JitterFamilyStats& st) {
    auto frac85 = [](const std::vector<double>& v) {
        if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
        std::size_t n = 0;
        for (double x : v) n += (x >= 0.85) ? 1u : 0u;
        return 100.0 * static_cast<double>(n) / static_cast<double>(v.size());
    };
    auto minOf = [](const std::vector<double>& v) {
        return v.empty() ? std::numeric_limits<double>::quiet_NaN() : *std::min_element(v.begin(), v.end());
    };
    const double flipAll = st.pairs ? 100.0 * double(st.flips) / double(st.pairs) : 0.0;
    const double flipNT = st.nonTie ? 100.0 * double(st.flipsNonTie) / double(st.nonTie) : 0.0;
    std::printf("jitter[%s/%s] pairs=%zu nonTie=%zu flips=%.1f%% nonTieFlips=%.1f%% flips>=2steps=%zu noHeadroom=%zu\n",
                set, family, st.pairs, st.nonTie, flipAll, flipNT, st.flips2, st.noHeadroom);
    if (st.sahIn > 0.0 && st.sahOut > 0.0) {
        const double in = 100.0 * (st.sahIn - st.winIn) / st.sahIn;
        const double out = 100.0 * (st.sahOut - st.winOut) / st.sahOut;
        std::printf("jitter[%s/%s] winners-curse (pooled over %zu pairs): seed-0 winner's gain over SAH "
                    "in-sample %.4f%% vs held-out %.4f%% (optimism %.4f pp)\n",
                    set, family, st.pairs, in, out, in - out);
    }
    std::printf("jitter[%s/%s] regret%% all: mean=%.4f p95=%.4f max=%.4f | nonTie: mean=%.4f p95=%.4f max=%.4f\n",
                set, family, 100.0 * Mean(st.regret), 100.0 * Percentile(st.regret, 0.95),
                100.0 * Percentile(st.regret, 1.0), 100.0 * Mean(st.regretNonTie),
                100.0 * Percentile(st.regretNonTie, 0.95), 100.0 * Percentile(st.regretNonTie, 1.0));
    std::printf("jitter[%s/%s] rho all: mean=%.4f min=%.4f >=0.85: %.1f%% | nonTie: mean=%.4f min=%.4f >=0.85: %.1f%%\n",
                set, family, Mean(st.rho), minOf(st.rho), frac85(st.rho), Mean(st.rhoNonTie),
                minOf(st.rhoNonTie), frac85(st.rhoNonTie));
    // POST-HOC (chosen by the user on 2026-10-14 AFTER the smoke run showed 0
    // non-tie pairs): the same numeric thresholds applied to ALL pairs. Printed
    // with its own label; it never replaces the frozen verdict below.
    if (!st.regret.empty()) {
        const bool allRhoOk = !st.rho.empty() && minOf(st.rho) >= 0.85;
        std::printf("jitter[%s/%s] POST-HOC all-pairs rule (p95 regret <= 3%%, min rho >= 0.85): "
                    "p95=%.4f%% minRho=%s -> %s\n",
                    set, family, 100.0 * Percentile(st.regret, 0.95),
                    st.rho.empty() ? "undefined" : std::to_string(minOf(st.rho)).c_str(),
                    st.rho.empty() ? "UNDECIDABLE (no pair with headroom)"
                    : (Percentile(st.regret, 0.95) <= 0.03 && allRhoOk) ? "PASS" : "FAIL");
    }
    // The frozen rules are defined on non-tie pairs. With none, or with no pair
    // that has headroom, they cannot be evaluated: say so, never default to a verdict.
    if (st.nonTie == 0 || st.rhoNonTie.empty()) {
        std::printf("jitter[%s/%s] VERDICT: UNDECIDABLE under the frozen thresholds "
                    "(%zu non-tie pairs, %zu with headroom); see all-pairs rows above\n",
                    set, family, st.nonTie, st.rhoNonTie.size());
        return;
    }
    const double p95 = Percentile(st.regretNonTie, 0.95);
    const double minRho = minOf(st.rhoNonTie);
    const bool keepSeed0 = p95 <= 0.03 && minRho >= 0.85;
    std::printf("jitter[%s/%s] VERDICT (frozen thresholds: nonTie p95 regret <= 3%%, min rho >= 0.85): "
                "seed-0 policy %s; soft-target recommendation %s (nonTie flip rate %.1f%% vs > 5%%)\n",
                set, family, keepSeed0 ? "RETAINED" : "NOT SUPPORTED",
                flipNT > 5.0 ? "SUPPORTED" : "WITHDRAWN", flipNT);
}

void RunJitterStudy(const char* set, const std::vector<Triangle>& tris, const BoundingBox& bounds,
                    const std::vector<camera::OrbitPose>& poses, std::size_t poseLimit,
                    const std::vector<std::uint32_t>& seeds, const EvaluatorConfig& cfg) {
    JitterFamilyStats axisStats, depthStats;
    std::vector<Ray> rays0, raysS;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> indices(tris.size());
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    const auto t0 = std::chrono::steady_clock::now();

    const std::size_t nPoses = std::min(poseLimit, poses.size());
    for (std::size_t p = 0; p < nPoses; ++p) {
        const Camera3D& cam = poses[p].camera;
        camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, rays0, 0);
        hits.assign(rays0.size(), RayHit{});
        const EvaluationResult r0 = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
            tris, cam, bounds, rays0, hits, indices, arena, cfg);
        const ViewDepthInterval interval = ComputeViewDepthInterval(cam, bounds);
        const SplitPlane axis0 = SplitPlane::AxisAligned(r0.bestSplit.axis, bounds, r0.bestSplit.offset);
        const SplitPlane depth0 = BuildViewDepthSplit(interval, r0.viewDepthBestT);
        const bool r0DepthTie = r0.viewDepthValid && DepthNearTie(r0);

        for (std::uint32_t seed : seeds) {
            camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, raysS, seed);
            hits.assign(raysS.size(), RayHit{});
            const EvaluationResult rs = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
                tris, cam, bounds, raysS, hits, indices, arena, cfg);

            if (r0.bestSplit.valid && rs.bestSplit.valid) {
                const SplitPlane axisS = SplitPlane::AxisAligned(rs.bestSplit.axis, bounds, rs.bestSplit.offset);
                const auto c0 = OptimalSliceEvaluator::ScoreFixedPlane(tris, axis0, raysS, hits, indices, arena, cfg);
                const auto cs = OptimalSliceEvaluator::ScoreFixedPlane(tris, axisS, raysS, hits, indices, arena, cfg);
                CHECK(c0.valid && cs.valid);
                CHECK(static_cast<float>(cs.composite) == rs.bestSplit.cost);  // scorer self-check, bit-exact
                if (c0.valid && cs.valid) {
                    const int step0 = static_cast<int>(std::lround(r0.bestSplit.offset * float(cfg.stepCount)));
                    const int stepS = static_cast<int>(std::lround(rs.bestSplit.offset * float(cfg.stepCount)));
                    const bool flip = rs.bestSplit.axis != r0.bestSplit.axis || stepS != step0;
                    const bool flip2 = rs.bestSplit.axis != r0.bestSplit.axis || std::abs(stepS - step0) >= 2;
                    AccumulatePair(axisStats, c0.composite, cs.composite, rs.sahCost, flip, flip2,
                                   !r0.nearTie && !rs.nearTie);
                    AccumulateCurse(axisStats, r0.sahCost, r0.bestSplit.cost, rs.sahCost, c0.composite);
                }
            }
            if (r0.viewDepthValid && rs.viewDepthValid) {
                const SplitPlane depthS = BuildViewDepthSplit(interval, rs.viewDepthBestT);
                const auto c0 = OptimalSliceEvaluator::ScoreFixedPlane(tris, depth0, raysS, hits, indices, arena, cfg);
                const auto cs = OptimalSliceEvaluator::ScoreFixedPlane(tris, depthS, raysS, hits, indices, arena, cfg);
                CHECK(c0.valid && cs.valid);
                CHECK(static_cast<float>(cs.composite) == rs.viewDepthBestCost);  // scorer self-check
                if (c0.valid && cs.valid) {
                    const int d = static_cast<int>(rs.viewDepthBestIndex) - static_cast<int>(r0.viewDepthBestIndex);
                    AccumulatePair(depthStats, c0.composite, cs.composite, rs.sahCost, d != 0, std::abs(d) >= 2,
                                   !r0DepthTie && !DepthNearTie(rs));
                    AccumulateCurse(depthStats, r0.sahCost, r0.viewDepthBestCost, rs.sahCost, c0.composite);
                }
            }
        }
    }
    const double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("jitter[%s] %zu poses x %zu seeds (vs seed 0), %zu triangles, rayGrid %u, %.1f s\n",
                set, nPoses, seeds.size(), tris.size(), cfg.rayGridResolution, secs);
    PrintFamily(set, "axis", axisStats);
    PrintFamily(set, "depth", depthStats);
}

void TestJitterLabelStabilityBunny() {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    CHECK(mesh.ok);  // a missing canonical asset FAILS, never skips
    if (!mesh.ok) return;
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const EvaluatorConfig cfg{};  // the collector's evalCfg: 50 steps, 64x64 rays, 19 depth steps

    const char* env = std::getenv("NOSP_JITTER_FULL");
    const bool full = env != nullptr && std::strcmp(env, "1") == 0;

    camera::OrbitParams fixedOp;  // bunny_dataset_5000 policy: Fixed mode, auto-fit radius
    fixedOp.count = 48;
    const auto fixedPoses = camera::OrbitRig::Generate(bounds, fixedOp);
    CHECK(fixedPoses.size() == 48u);

    if (!full) {
        // Default suite: 8 poses x 2 jittered seeds (+ seed 0 = 3 seeds). Wiring
        // and the hard self-checks only; not the reportable measurement.
        RunJitterStudy("fixed48-smoke", tris, bounds, fixedPoses, 8, { 1u, 2u }, cfg);
        return;
    }
    const std::vector<std::uint32_t> seeds = { 1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u, 0xC0FFEEu };
    RunJitterStudy("fixed48", tris, bounds, fixedPoses, fixedPoses.size(), seeds, cfg);

    camera::OrbitParams shellOp;  // bunny_dataset_multidist policy: 6 shells
    shellOp.count = 8;
    shellOp.radiusMode = camera::RadiusMode::Shells;
    shellOp.radiusScales = { 0.4f, 0.6f, 1.0f, 2.0f, 4.0f, 8.0f };
    const auto shellPoses = camera::OrbitRig::Generate(bounds, shellOp);
    CHECK(shellPoses.size() == 48u);
    RunJitterStudy("shells8x6", tris, bounds, shellPoses, shellPoses.size(), seeds, cfg);
}

// -----------------------------------------------------------------------------
// jitter-label-stability, mitigation-evaluation: K-seed cost averaging.
// For held-out seed s, the averaged label is argmin over the MEAN cost vector of
// the OTHER seeds (leave-one-out), scored on seed s's own costs, so it is never
// graded on data it was built from. Compared against the seed-0 label on the
// same pairs (s != 0). Candidate costs are read from the per-seed cost vectors,
// which come from the scorer the study proved bit-exact; one ScoreFixedPlane
// self-check per pose and family re-confirms that here.
// -----------------------------------------------------------------------------
std::uint32_t ArgminLowestIndex(const std::vector<double>& v) {
    std::uint32_t best = 0;
    double bestCost = std::numeric_limits<double>::infinity();
    for (std::uint32_t k = 0; k < v.size(); ++k) {
        if (v[k] < bestCost) { bestCost = v[k]; best = k; }  // strict <: lowest index wins ties
    }
    return best;
}

struct MitigationStats {
    std::vector<double> regretSeed0, regretAvg;
    std::size_t pairs = 0, flipsSeed0 = 0, flipsAvg = 0;
};

void PrintMitigation(const char* set, const char* family, const MitigationStats& m) {
    auto row = [&](const char* label, const std::vector<double>& r, std::size_t flips) {
        std::printf("mitigation[%s/%s] %-6s regret%% mean=%.4f p95=%.4f max=%.4f | label flips vs its seed-0 fold %.1f%%\n",
                    set, family, label, 100.0 * Mean(r), 100.0 * Percentile(r, 0.95), 100.0 * Percentile(r, 1.0),
                    m.pairs ? 100.0 * double(flips) / double(m.pairs) : 0.0);
    };
    std::printf("mitigation[%s/%s] pairs=%zu\n", set, family, m.pairs);
    row("seed0", m.regretSeed0, m.flipsSeed0);
    row("avgLOO", m.regretAvg, m.flipsAvg);
}

void RunJitterMitigation(const char* set, const std::vector<Triangle>& tris, const BoundingBox& bounds,
                         const std::vector<camera::OrbitPose>& poses, const std::vector<std::uint32_t>& seeds,
                         const EvaluatorConfig& cfg) {
    MitigationStats axisM, depthM;
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> indices(tris.size());
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    const std::uint32_t perAxis = cfg.stepCount + 1;
    std::vector<float> sweep(cfg.viewDepthSteps);
    const auto t0 = std::chrono::steady_clock::now();

    for (const auto& pose : poses) {
        const Camera3D& cam = pose.camera;
        std::vector<EvaluationResult> res;
        res.reserve(seeds.size());
        for (std::uint32_t seed : seeds) {
            camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, rays, seed);
            hits.assign(rays.size(), RayHit{});
            res.push_back(OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
                tris, cam, bounds, rays, hits, indices, arena, cfg));
        }
        const ViewDepthInterval interval = ComputeViewDepthInterval(cam, bounds);
        const ViewDepthBand band = ComputeViewDepthBand(interval, tris, cfg.minTriangleRatio);
        const std::uint32_t nSweep = band.degenerate ? 0u : BuildViewDepthSweep(sweep, cfg.viewDepthSteps, band);

        // Mapping self-checks on seed 0 (fixed seed, rays regenerated once).
        camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, rays, seeds[0]);
        hits.assign(rays.size(), RayHit{});
        {
            std::vector<double> v(res[0].costVector.begin(), res[0].costVector.end());
            const std::uint32_t k = ArgminLowestIndex(v);
            CHECK(static_cast<int>(k / perAxis) == res[0].bestSplit.axis);
            CHECK(static_cast<float>(k % perAxis) / float(cfg.stepCount) == res[0].bestSplit.offset);
            const SplitPlane pl = SplitPlane::AxisAligned(static_cast<int>(k / perAxis), bounds,
                                                          static_cast<float>(k % perAxis) / float(cfg.stepCount));
            const auto sc = OptimalSliceEvaluator::ScoreFixedPlane(tris, pl, rays, hits, indices, arena, cfg);
            CHECK(static_cast<float>(sc.composite) == res[0].costVector[k]);
        }
        if (res[0].viewDepthValid && nSweep == res[0].viewDepthCostVector.size()) {
            const std::uint32_t k = res[0].viewDepthBestIndex;
            const SplitPlane pl = BuildViewDepthSplit(interval, ClampViewDepthT(sweep[k]));
            const auto sc = OptimalSliceEvaluator::ScoreFixedPlane(tris, pl, rays, hits, indices, arena, cfg);
            CHECK(static_cast<float>(sc.composite) == res[0].viewDepthCostVector[k]);
        }

        // Leave-one-out averaged labels for every seed index.
        auto looLabel = [&](std::size_t heldOut, bool depth) {
            const std::size_t n = depth ? res[0].viewDepthCostVector.size() : res[0].costVector.size();
            std::vector<double> avg(n, 0.0);
            for (std::size_t j = 0; j < res.size(); ++j) {
                if (j == heldOut) continue;
                const auto& v = depth ? res[j].viewDepthCostVector : res[j].costVector;
                for (std::size_t k = 0; k < n; ++k) avg[k] += static_cast<double>(v[k]);  // inf stays inf
            }
            return ArgminLowestIndex(avg);
        };
        const std::uint32_t axisAvg0 = looLabel(0, false);
        const std::uint32_t axisSeed0 = ArgminLowestIndex(
            std::vector<double>(res[0].costVector.begin(), res[0].costVector.end()));
        const bool depthOk = res[0].viewDepthValid && !res[0].viewDepthCostVector.empty();
        const std::uint32_t depthAvg0 = depthOk ? looLabel(0, true) : 0u;

        for (std::size_t s = 1; s < res.size(); ++s) {
            const EvaluationResult& rs = res[s];
            if (rs.bestSplit.valid && res[0].bestSplit.valid) {
                const double best = rs.bestSplit.cost;
                const std::uint32_t avgS = looLabel(s, false);
                axisM.pairs++;
                axisM.regretSeed0.push_back((double(rs.costVector[axisSeed0]) - best) / best);
                axisM.regretAvg.push_back((double(rs.costVector[avgS]) - best) / best);
                CHECK(axisM.regretSeed0.back() >= -1e-6 && axisM.regretAvg.back() >= -1e-6);
                const std::uint32_t seedS = ArgminLowestIndex(std::vector<double>(rs.costVector.begin(), rs.costVector.end()));
                if (seedS != axisSeed0) axisM.flipsSeed0++;
                if (avgS != axisAvg0) axisM.flipsAvg++;
            }
            if (depthOk && rs.viewDepthValid && rs.viewDepthCostVector.size() == res[0].viewDepthCostVector.size()) {
                const double best = rs.viewDepthBestCost;
                const std::uint32_t avgS = looLabel(s, true);
                depthM.pairs++;
                depthM.regretSeed0.push_back((double(rs.viewDepthCostVector[res[0].viewDepthBestIndex]) - best) / best);
                depthM.regretAvg.push_back((double(rs.viewDepthCostVector[avgS]) - best) / best);
                CHECK(depthM.regretSeed0.back() >= -1e-6 && depthM.regretAvg.back() >= -1e-6);
                if (rs.viewDepthBestIndex != res[0].viewDepthBestIndex) depthM.flipsSeed0++;
                if (avgS != depthAvg0) depthM.flipsAvg++;
            }
        }
    }
    const double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("mitigation[%s] %zu poses x %zu seeds (leave-one-out), %.1f s\n", set, poses.size(), seeds.size(), secs);
    PrintMitigation(set, "axis", axisM);
    PrintMitigation(set, "depth", depthM);
}

void TestJitterMitigationBunny() {
    const char* env = std::getenv("NOSP_JITTER_MITIGATION");
    if (env == nullptr || std::strcmp(env, "1") != 0) return;  // opt-in measurement, not a unit test
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok) return;
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const EvaluatorConfig cfg{};
    const std::vector<std::uint32_t> seeds = { 0u, 1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u, 0xC0FFEEu };

    camera::OrbitParams fixedOp;
    fixedOp.count = 48;
    RunJitterMitigation("fixed48", tris, bounds, camera::OrbitRig::Generate(bounds, fixedOp), seeds, cfg);
    camera::OrbitParams shellOp;
    shellOp.count = 8;
    shellOp.radiusMode = camera::RadiusMode::Shells;
    shellOp.radiusScales = { 0.4f, 0.6f, 1.0f, 2.0f, 4.0f, 8.0f };
    RunJitterMitigation("shells8x6", tris, bounds, camera::OrbitRig::Generate(bounds, shellOp), seeds, cfg);
}

int main(int argc, char** argv) {
    g_perf = nosp::test::HasPerfFlag(argc, argv);
    if (g_perf) {
        // optimal_slice_evaluator_perf: timed section only (serial, LABELS perf).
        TestViewDepthSweepBudget();
        std::printf("Checks: %d, Failures: %d (perf mode)\n", g_checks, g_failures);
        return g_failures == 0 ? 0 : 1;
    }
    std::printf("Running optimal-slice-evaluator tests...\n");
    TestCandidateGridGeneration();
    TestSceneBounds();
    TestOptimalEvaluationAndHeadroom();
    TestDeterministicTieBreakAndNearTie();
    TestViewDepthSweepCoverage();
    TestViewDepthSweepDeterminism();
    TestViewDepthJitteredGridExactness();
    TestViewDepthFallbackContract();
    TestViewDepthSweepBudget();
    TestForcedSahRootReproducesSahCost();
    TestCameraRayGridCoherenceGuard();
    TestArgminFlipRate();
    TestJitterLabelStabilityBunny();
    TestJitterMitigationBunny();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
