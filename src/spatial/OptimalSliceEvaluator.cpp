#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>
#include <numeric>

namespace nosp::spatial {
namespace {

/// Sentinel for CandidateSplit::axis on a candidate that has no world axis: a
/// view-depth candidate is oriented by the camera view direction, not by X/Y/Z.
/// It never reaches EvaluationResult::bestSplit or topK (those stay the
/// axis-aligned family), so the negative value cannot be read as "axis 0".
inline constexpr int kViewDepthAxis = -1;

/// The single scorer behind every candidate family and ScoreFixedPlane:
/// classify, reject degenerate partitions, force the root split through
/// SplitConstrainedBuilder::BuildWithSplit, then trace `rays` through the
/// forced tree. Returns false (leaving `outMetrics` untouched) when the split
/// is rejected; `rejectOut` receives MeshSplitter::ValidateSplit's verdict
/// (None when scored).
bool ScorePlaneOnRays(std::span<const Triangle> tris,
                      const SplitPlane& plane,
                      std::span<const Ray> rays,
                      std::span<RayHit> scratchHits,
                      std::span<std::uint32_t> scratchIndices,
                      BuildArena& arena,
                      const EvaluatorConfig& config,
                      const camera::ViewpointProfilerConfig& profCfg,
                      camera::ViewpointMetrics& outMetrics,
                      SplitReject& rejectOut) {
    std::iota(scratchIndices.begin(), scratchIndices.end(), 0u);
    std::uint32_t leftCount = 0;
    MeshSplitter::ClassifyTriangles(plane, tris, scratchIndices, leftCount);
    const std::uint32_t rightCount = static_cast<std::uint32_t>(tris.size()) - leftCount;

    rejectOut = MeshSplitter::ValidateSplit(leftCount, rightCount, config.minTriangleRatio);
    if (rejectOut != SplitReject::None) {
        return false;
    }

    const FlatBVH candidateBvh = SplitConstrainedBuilder::BuildWithSplit(
        tris, plane, config.buildConfig, arena);
    outMetrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
        candidateBvh, tris, rays, scratchHits, profCfg);
    return true;
}

} // namespace

std::vector<CandidateSplit> OptimalSliceEvaluator::GenerateCandidateGrid(std::uint32_t stepCount) {
    const std::uint32_t samplesPerAxis = (stepCount > 0) ? (stepCount + 1) : 1;
    std::vector<CandidateSplit> candidates;
    candidates.reserve(3 * samplesPerAxis);

    for (int axis = 0; axis < 3; ++axis) {
        for (std::uint32_t i = 0; i <= stepCount; ++i) {
            CandidateSplit c;
            c.axis = axis;
            c.offset = (stepCount > 0) ? (static_cast<float>(i) / static_cast<float>(stepCount)) : 0.5f;
            c.cost = std::numeric_limits<float>::infinity();
            c.boxTests = 0;
            c.triTests = 0;
            c.valid = false;
            candidates.push_back(c);
        }
    }
    return candidates;
}

BoundingBox OptimalSliceEvaluator::ComputeSceneBounds(std::span<const Triangle> tris) {
    if (tris.empty()) {
        return BoundingBox{ { 0.0f, 0.0f, 0.0f }, { 0.0f, 0.0f, 0.0f } };
    }

    BoundingBox box;
    box.min = { std::numeric_limits<float>::infinity(),
                std::numeric_limits<float>::infinity(),
                std::numeric_limits<float>::infinity() };
    box.max = { -std::numeric_limits<float>::infinity(),
                -std::numeric_limits<float>::infinity(),
                -std::numeric_limits<float>::infinity() };

    for (const auto& tri : tris) {
        const Vector3 pts[3] = { tri.v0, tri.v1, tri.v2 };
        for (const auto& p : pts) {
            box.min.x = std::min(box.min.x, p.x);
            box.min.y = std::min(box.min.y, p.y);
            box.min.z = std::min(box.min.z, p.z);
            box.max.x = std::max(box.max.x, p.x);
            box.max.y = std::max(box.max.y, p.y);
            box.max.z = std::max(box.max.z, p.z);
        }
    }
    return box;
}

EvaluationResult OptimalSliceEvaluator::EvaluateViewpoint(
    std::span<const Triangle> tris,
    const Camera3D& camera,
    const EvaluatorConfig& config) {

    EvaluationResult result{};
    if (tris.empty()) return result;

    const BoundingBox sceneBounds = ComputeSceneBounds(tris);

    std::vector<Ray> cachedRays;
    cachedRays.reserve(static_cast<std::size_t>(config.rayGridResolution) * config.rayGridResolution);
    camera::ViewpointMetricProfiler::GenerateRayGrid(
        camera, config.rayGridResolution, config.aspectRatio, cachedRays);

    std::vector<RayHit> scratchHits(cachedRays.size());
    std::vector<std::uint32_t> scratchIndices(tris.size());

    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    return EvaluateViewpointWithCachedRays(
        tris, camera, sceneBounds, cachedRays, scratchHits, scratchIndices, arena, config);
}

bool OptimalSliceEvaluator::IsCameraRayGridCoherent(
    const Camera3D& camera, std::span<const Ray> cachedRays, float) {
    if (cachedRays.empty()) return true;
    const std::size_t n = cachedRays.size();
    const std::size_t res = static_cast<std::size_t>(std::sqrt(static_cast<double>(n)));
    if (res * res != n) return true;
    const Ray& centerRay = cachedRays[n / 2];
    const Vector3 viewDir = Vector3Normalize(Vector3Subtract(camera.target, camera.position));
    const float dot = Vector3DotProduct(centerRay.direction, viewDir);
    const float distPos = Vector3Distance(cachedRays[0].position, camera.position);
    return (distPos < 0.5f) && (dot > 0.8f);
}

EvaluationResult OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
    std::span<const Triangle> tris,
    const Camera3D& camera,
    const BoundingBox& sceneBounds,
    std::span<const Ray> cachedRays,
    std::span<RayHit> scratchHits,
    std::span<std::uint32_t> scratchIndices,
    BuildArena& arena,
    const EvaluatorConfig& config) {

    EvaluationResult result{};
    if (tris.empty() || cachedRays.empty()) return result;

#ifndef NDEBUG
    assert(IsCameraRayGridCoherent(camera, cachedRays, config.aspectRatio) &&
           "Camera pose and cached ray grid are not coherent!");
#endif

    // 1. Measure default static SAH baseline traversal cost
    camera::ViewpointProfilerConfig profCfg;
    profCfg.gridResolution = config.rayGridResolution;
    profCfg.aspectRatio = config.aspectRatio;
    profCfg.ct = config.ct;
    profCfg.ci = config.ci;

    const FlatBVH defaultBvh = SplitConstrainedBuilder::BuildDefaultSAH(tris, config.buildConfig, arena);
    const camera::ViewpointMetrics sahMetrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
        defaultBvh, tris, cachedRays, scratchHits, profCfg);
    result.sahCost = static_cast<float>(sahMetrics.primaryCost);

    // 2. Generate and evaluate candidate splits
    auto candidates = GenerateCandidateGrid(config.stepCount);
    result.costVector.resize(candidates.size(), std::numeric_limits<float>::infinity());

    // ONE scorer for BOTH candidate families. The two families must not diverge
    // in cost definition -- an axis-aligned and a view-aligned label computed
    // with different measures would make the training target incomparable --
    // and they must not diverge in build path either, so both go through this
    // exact sequence: classify, reject degenerate partitions, force the root
    // split through SplitConstrainedBuilder::BuildWithSplit, then score the
    // forced tree with TraceRaySet via the profiler (cost = Ct * boxTests +
    // Ci * triTests, with Ct/Ci taken from this config). Returns false when the
    // candidate is rejected, leaving `out` untouched; `rejectOut` receives
    // MeshSplitter::ValidateSplit's verdict (set to None when scored), which is
    // how the depth sweep counts one-sided candidates -- a reject of LeftEmpty/
    // RightEmpty here is exactly the candidate that would otherwise have
    // collapsed BuildWithSplit to a single-leaf tree.
    auto scorePlane = [&](const SplitPlane& plane, CandidateSplit& out,
                          SplitReject& rejectOut) -> bool {
        camera::ViewpointMetrics metrics;
        if (!ScorePlaneOnRays(tris, plane, cachedRays, scratchHits, scratchIndices,
                              arena, config, profCfg, metrics, rejectOut)) {
            return false;
        }

        out.valid = true;
        out.cost = static_cast<float>(metrics.primaryCost);
        out.boxTests = metrics.boxTests;
        out.triTests = metrics.triTests;
        return true;
    };

    std::vector<CandidateSplit> validCandidates;
    validCandidates.reserve(candidates.size());

    for (std::size_t i = 0; i < candidates.size(); ++i) {
        auto& cand = candidates[i];
        const SplitPlane plane = SplitPlane::AxisAligned(cand.axis, sceneBounds, cand.offset);

        SplitReject reject = SplitReject::None;
        if (!scorePlane(plane, cand, reject)) {
            cand.valid = false;
            cand.cost = std::numeric_limits<float>::infinity();
            result.costVector[i] = cand.cost;
            continue;
        }

        result.costVector[i] = cand.cost;
        validCandidates.push_back(cand);
    }

    // 3. View-aligned depth sweep: the same scorer, fed an ORIENTED root plane
    // slid along the camera view axis instead of a world axis plane. Scored
    // before the "no valid axis candidate" fast path so a pose whose world-axis
    // splits all degenerate still gets its depth label.
    result.viewDepthCostVector.assign(config.viewDepthSteps,
                                      std::numeric_limits<float>::infinity());
    if (config.viewDepthSteps > 0) {
        const ViewDepthInterval interval = ComputeViewDepthInterval(camera, sceneBounds);
        if (interval.degenerate) {
            // A collapsed interval has no plane at all: every candidate of
            // this sweep would be one-sided, so count them here rather than
            // reporting a silent run of infinities (the field's contract says
            // interval- OR band-degenerate counts every candidate).
            result.viewDepthDegenerateCount = config.viewDepthSteps;
        } else {
            // Geometry-derived band (view-depth-degenerate-split-guard): the
            // outer [kMinViewDepthT, kMaxViewDepthT] clamp is applied against
            // the AABB-projected interval, which is routinely far wider than
            // the geometry along a thin view axis. Sourcing the candidates
            // from the centroid-depth band makes every scored plane two-sided
            // BY CONSTRUCTION, so no candidate can collapse BuildWithSplit to
            // the single-leaf fallback the withdrawn +23.09% figure exploited.
            // The SAME minTriangleRatio the guard below enforces is passed in,
            // so band membership and ValidateSplit cannot disagree.
            const ViewDepthBand band =
                ComputeViewDepthBand(interval, tris, config.minTriangleRatio);
            if (band.degenerate) {
                // No two-sided plane exists inside the outer clamp: every
                // candidate WOULD have been one-sided, so say so up front
                // rather than publishing a sweep of silent infinities.
                result.viewDepthDegenerateCount = config.viewDepthSteps;
            } else {
            // Candidate sliders: generated across the band (bit-identical to
            // the frozen compile-time table when the band equals the outer
            // clamp, so the labeler and the runtime controller still cannot
            // drift apart about candidate k).
            std::vector<float> generatedSweep;
            generatedSweep.resize(config.viewDepthSteps);
            const std::uint32_t written =
                BuildViewDepthSweep(generatedSweep, config.viewDepthSteps, band);
            const std::span<const float> sweep(generatedSweep.data(), written);

            for (std::size_t k = 0; k < sweep.size(); ++k) {
                // Clamp before scoring so the recorded slider is exactly the
                // one the plane was built from (BuildViewDepthSplit clamps
                // internally) and so the [kMinViewDepthT, kMaxViewDepthT]
                // invariant holds by construction, not by luck of the sweep.
                const float tDepth = ClampViewDepthT(sweep[k]);
                CandidateSplit cand;      // stack: no per-candidate allocation
                cand.axis = kViewDepthAxis; // no world axis; the view direction orients it
                cand.offset = tDepth;
                SplitReject reject = SplitReject::None;
                if (!scorePlane(BuildViewDepthSplit(interval, tDepth), cand, reject)) {
                    // Rejected candidates stay +infinity in the cost vector, and
                    // a LeftEmpty/RightEmpty verdict -- the candidate that would
                    // otherwise collapse BuildWithSplit to a single-leaf tree --
                    // is surfaced through viewDepthDegenerateCount rather than
                    // passing silently (view-depth-degenerate-split-guard).
                    if (reject == SplitReject::LeftEmpty || reject == SplitReject::RightEmpty) {
                        ++result.viewDepthDegenerateCount;
                    }
                    continue;
                }

                result.viewDepthCostVector[k] = cand.cost;
                // Strict less-than: the FIRST minimum wins, i.e. the lowest
                // slider on a tie. Cheap, and it makes the recorded label
                // independent of floating-point comparison orderings.
                if (std::isfinite(cand.cost) && cand.cost < result.viewDepthBestCost) {
                    result.viewDepthBestCost = cand.cost;
                    result.viewDepthBestIndex = static_cast<std::uint32_t>(k);
                    result.viewDepthBestT = tDepth;
                    result.viewDepthBestDistance = interval.DepthAt(tDepth);
                    result.viewDepthValid = true;
                }
            }

            if (result.viewDepthValid && result.sahCost > 0.0f) {
                result.viewDepthHeadroomPct =
                    ((result.sahCost - result.viewDepthBestCost) / result.sahCost) * 100.0f;
            }
            } // else: geometry-derived band sweep
        }
    }

    // Deterministic comparator: cost ascending -> lowest axis -> lowest offset
    auto tieBreakComparator = [](const CandidateSplit& a, const CandidateSplit& b) {
        constexpr float kEps = 1e-4f;
        if (std::abs(a.cost - b.cost) > kEps) {
            return a.cost < b.cost;
        }
        if (a.axis != b.axis) {
            return a.axis < b.axis;
        }
        return a.offset < b.offset;
    };

    if (validCandidates.empty()) {
        result.bestSplit = candidates.empty() ? CandidateSplit{} : candidates[0];
        result.headroomPct = 0.0f;
        result.nearTie = false;
        return result;
    }

    std::sort(validCandidates.begin(), validCandidates.end(), tieBreakComparator);

    result.bestSplit = validCandidates[0];

    // Compute headroom delta over default SAH baseline
    if (result.sahCost > 0.0f && std::isfinite(result.bestSplit.cost)) {
        result.headroomPct = ((result.sahCost - result.bestSplit.cost) / result.sahCost) * 100.0f;
    } else {
        result.headroomPct = 0.0f;
    }

    // Near-tie detection: check if 2nd best candidate cost is within 1% of best
    if (validCandidates.size() >= 2) {
        const float bestCost = validCandidates[0].cost;
        const float secondCost = validCandidates[1].cost;
        if (bestCost > 0.0f && ((secondCost - bestCost) / bestCost) <= 0.01f) {
            result.nearTie = true;
        } else {
            result.nearTie = false;
        }
    } else {
        result.nearTie = false;
    }

    // Populate top-K candidates
    const std::size_t k = std::min<std::size_t>(validCandidates.size(), config.topKCount);
    result.topK.assign(validCandidates.begin(), validCandidates.begin() + k);

    return result;
}

OptimalSliceEvaluator::FixedPlaneScore OptimalSliceEvaluator::ScoreFixedPlane(
    std::span<const Triangle> tris,
    const SplitPlane& plane,
    std::span<const Ray> rays,
    std::span<RayHit> scratchHits,
    std::span<std::uint32_t> scratchIndices,
    BuildArena& arena,
    const EvaluatorConfig& config) {

    FixedPlaneScore result{};
    if (tris.empty() || rays.empty()) {
        return result;
    }

    camera::ViewpointProfilerConfig profCfg;
    profCfg.gridResolution = config.rayGridResolution;
    profCfg.aspectRatio = config.aspectRatio;
    profCfg.ct = config.ct;
    profCfg.ci = config.ci;

    camera::ViewpointMetrics metrics;
    SplitReject reject = SplitReject::None;
    if (!ScorePlaneOnRays(tris, plane, rays, scratchHits, scratchIndices,
                          arena, config, profCfg, metrics, reject)) {
        return result;
    }

    result.valid = true;
    result.composite = metrics.primaryCost;
    result.boxTests = metrics.boxTests;
    result.triTests = metrics.triTests;
    return result;
}

} // namespace nosp::spatial
