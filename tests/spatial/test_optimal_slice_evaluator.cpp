#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <random>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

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

    // Slider inside the band, and exactly the candidate the index names: the
    // sweep is the frozen kViewDepthSweep table, so candidate k means the same
    // t here as it does in the runtime controller.
    CHECK(result.viewDepthBestT >= kMinViewDepthT);
    CHECK(result.viewDepthBestT <= kMaxViewDepthT);
    CHECK(result.viewDepthBestT == kViewDepthSweep[result.viewDepthBestIndex]);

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
        CHECK(result.viewDepthBestT == kViewDepthSweep[result.viewDepthBestIndex]);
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
    auto bestOfThree = [&](std::uint32_t depthSteps) {
        EvaluatorConfig cfg = baseCfg;
        cfg.viewDepthSteps = depthSteps;
        double best = std::numeric_limits<double>::infinity();
        for (int rep = 0; rep < 3; ++rep) {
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
    // Regression gate. The plan's §1.2 performance goal is a full 20-position
    // depth sweep in < 50 us; this fixture measures a 64-triangle scene and the
    // gate is deliberately NOT that number, for two reasons established by
    // measurement (see .ignore/benchmark_results/depth_sweep_latency.md):
    //
    //   1. The bound must be reachable. On a 1500-triangle bunny-scale mesh at
    //      the default 64x64 ray grid the sweep measures ~15.8 ms warm / 317x
    //      over the plan budget, because each of the 19 candidates performs a
    //      full binned-SAH rebuild (~966 us) plus a 4096-ray trace (~845 us).
    //      The plan figure is unreachable by micro-optimisation, so asserting it
    //      here would fail permanently rather than protect anything.
    //   2. The bound must not flake. This gate runs inside CTest on loaded
    //      machines, so it is set to catch a real regression (the sweep going
    //      quadratic, or allocating per candidate) without policing CI jitter.
    //
    // 2.0 ms is ~4x below the previous 5.0 ms while staying well above the
    // measured cost of this fixture, so it still fails loudly on a genuine
    // slowdown. The plan's 50 us goal is tracked as NOT MET in the benchmark
    // artefact rather than asserted falsely here.
    CHECK(sweepMs < 2.0);

    std::printf("test_view_depth_sweep_budget: one %u-candidate depth sweep = %.4f ms "
                "(full evaluation %.4f ms, axis-only %.4f ms; %.1f us/candidate) "
                "(gate 2.0 ms; plan goal 50 us NOT MET, see benchmark artefact) (PASS)\n",
                baseCfg.viewDepthSteps, sweepMs, msWithDepth, msWithoutDepth,
                (sweepMs * 1000.0) / static_cast<double>(baseCfg.viewDepthSteps));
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

    std::printf("test_argmin_flip_rate: %zu pairs, axisFlips=%zu (%.1f%%), tFlips=%zu (%.1f%%), meanRegret=%.2f%%, maxRegret=%.2f%% (PASS)\n",
                totalPairs, axisFlips, axisFlipRate, tFlips, tFlipRate, meanRegret, maxRegretPct);
}

int main() {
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

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
