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

[[nodiscard]] float Dot3(const Vector3& a, const Vector3& b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

/// Camera pose encoded by a cached M x M ray grid; false when the span is not a
/// square grid of usable rays, in which case the caller must report "no depth
/// label" instead of inventing an axis.
///
/// WHY the cached entry point reconstructs a pose instead of being handed one:
/// its contract is "rays, not a camera", and its callers deliberately reuse ONE
/// ray buffer across poses. Accepting a camera parameter alongside that buffer
/// would let the two disagree, and a label built from a stale camera is
/// silently wrong geometry -- worse than no label at all. The rays that were
/// actually traced are the single source of truth for the viewpoint, and the
/// convenience path reaches the depth family only through this same function,
/// so the two entry points cannot disagree about which plane candidate t means.
///
/// Both halves of the recovery are exact for the un-jittered grids the labeler
/// generates (ViewpointMetricProfiler::GenerateRayGrid with jitterSeed == 0):
///   * the grid is row-major, so pixel (i, j) lives at index j * M + i;
///   * every ray starts on the near plane and runs through the camera, so any
///     two rays intersect exactly at the camera position;
///   * the two central pixels are point-symmetric about the view axis --
///     (+1/M, -1/M) and (-1/M, +1/M) in NDC for even M, the exact centre for
///     odd M -- so their direction sum cancels laterally and what survives is
///     parallel to the view axis.
/// Sub-pixel jitter moves those two samples by up to a pixel, leaving the axis
/// within that fraction of a pixel of the true one; the labeler never jitters.
[[nodiscard]] bool RecoverViewPose(std::span<const Ray> rays, Camera3D& outPose) noexcept {
    const std::size_t count = rays.size();
    if (count < 4) return false;

    const auto side = static_cast<std::uint32_t>(
        std::lround(std::sqrt(static_cast<double>(count))));
    if (side < 2 || static_cast<std::size_t>(side) * side != count) return false;

    // Column/row of the two central pixels; for odd M both name the same exact
    // centre pixel, whose direction already IS the view axis.
    const std::size_t centreHi = side / 2;
    const std::size_t centreLo = (side + 1) / 2 - 1;
    const Ray& a = rays[centreHi * side + centreHi];
    const Ray& b = rays[centreLo * side + centreLo];

    const Vector3 axisSum{ a.direction.x + b.direction.x,
                           a.direction.y + b.direction.y,
                           a.direction.z + b.direction.z };
    const float axisLenSq = Dot3(axisSum, axisSum);
    if (!std::isfinite(axisLenSq) || !(axisLenSq > kMinViewDepthExtent * kMinViewDepthExtent)) {
        return false;
    }

    // Camera position: closest approach of the two opposite corner rays. Their
    // directions are far from parallel for a perspective grid; an orthographic
    // grid has parallel rays that never meet, but there the near-plane origins
    // are offset laterally only, so the depth projection (which reads just the
    // along-axis component) is already correct with any of them.
    const Ray& c = rays[0];
    const Ray& d = rays[count - 1];
    const float dirDot = Dot3(c.direction, d.direction);
    const float denom = 1.0f - dirDot * dirDot;

    Vector3 position{};
    if (denom > 1e-6f) {
        const Vector3 w{ c.position.x - d.position.x,
                         c.position.y - d.position.y,
                         c.position.z - d.position.z };
        const float alongC = (dirDot * Dot3(d.direction, w) - Dot3(c.direction, w)) / denom;
        const float alongD = (Dot3(d.direction, w) - dirDot * Dot3(c.direction, w)) / denom;
        // Midpoint of the two closest points: symmetric in the two rays, so the
        // result does not favour whichever corner happens to be listed first.
        position = { 0.5f * (c.position.x + alongC * c.direction.x +
                             d.position.x + alongD * d.direction.x),
                     0.5f * (c.position.y + alongC * c.direction.y +
                             d.position.y + alongD * d.direction.y),
                     0.5f * (c.position.z + alongC * c.direction.z +
                             d.position.z + alongD * d.direction.z) };
    } else {
        position = c.position;
    }
    if (!std::isfinite(position.x) || !std::isfinite(position.y) || !std::isfinite(position.z)) {
        return false;
    }

    const float invAxisLen = 1.0f / std::sqrt(axisLenSq);
    outPose = Camera3D{};
    outPose.position = position;
    // Any point one axis-length ahead is enough: ComputeViewDepthInterval reads
    // only position/target (via ComputeViewForward), never up/fovy/projection.
    outPose.target = { position.x + axisSum.x * invAxisLen,
                       position.y + axisSum.y * invAxisLen,
                       position.z + axisSum.z * invAxisLen };
    outPose.up = { 0.0f, 1.0f, 0.0f };
    outPose.fovy = 45.0f;
    outPose.projection = CAMERA_PERSPECTIVE;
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
        tris, sceneBounds, cachedRays, scratchHits, scratchIndices, arena, config);
}

EvaluationResult OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
    std::span<const Triangle> tris,
    const BoundingBox& sceneBounds,
    std::span<const Ray> cachedRays,
    std::span<RayHit> scratchHits,
    std::span<std::uint32_t> scratchIndices,
    BuildArena& arena,
    const EvaluatorConfig& config) {

    EvaluationResult result{};
    if (tris.empty() || cachedRays.empty()) return result;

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
    // candidate is rejected, leaving `out` untouched.
    auto scorePlane = [&](const SplitPlane& plane, CandidateSplit& out) -> bool {
        // Pre-validate partition balance via MeshSplitter classification
        std::iota(scratchIndices.begin(), scratchIndices.end(), 0u);
        std::uint32_t leftCount = 0;
        MeshSplitter::ClassifyTriangles(plane, tris, scratchIndices, leftCount);
        const std::uint32_t rightCount = static_cast<std::uint32_t>(tris.size()) - leftCount;

        if (MeshSplitter::ValidateSplit(leftCount, rightCount, config.minTriangleRatio) !=
            SplitReject::None) {
            return false;
        }

        // Build BVH forced with candidate root split
        const FlatBVH candidateBvh = SplitConstrainedBuilder::BuildWithSplit(
            tris, plane, config.buildConfig, arena);

        // Profile traversal metrics
        const camera::ViewpointMetrics metrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
            candidateBvh, tris, cachedRays, scratchHits, profCfg);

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

        if (!scorePlane(plane, cand)) {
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
        Camera3D rayPose{};
        if (RecoverViewPose(cachedRays, rayPose)) {
            const ViewDepthInterval interval = ComputeViewDepthInterval(rayPose, sceneBounds);
            if (!interval.degenerate) {
                // Candidate sliders: the frozen compile-time table for the
                // default count (so the labeler and the runtime controller cannot
                // drift apart about candidate k), the frozen generator for any
                // other count (bit-identical to the table when the counts match).
                std::vector<float> generatedSweep;
                std::span<const float> sweep{};
                if (config.viewDepthSteps == kDefaultViewDepthSteps) {
                    sweep = std::span<const float>(kViewDepthSweep.data(), kViewDepthSweep.size());
                } else {
                    generatedSweep.resize(config.viewDepthSteps);
                    const std::uint32_t written =
                        BuildViewDepthSweep(generatedSweep, config.viewDepthSteps);
                    sweep = std::span<const float>(generatedSweep.data(), written);
                }

                for (std::size_t k = 0; k < sweep.size(); ++k) {
                    // Clamp before scoring so the recorded slider is exactly the
                    // one the plane was built from (BuildViewDepthSplit clamps
                    // internally) and so the [kMinViewDepthT, kMaxViewDepthT]
                    // invariant holds by construction, not by luck of the sweep.
                    const float tDepth = ClampViewDepthT(sweep[k]);
                    CandidateSplit cand;      // stack: no per-candidate allocation
                    cand.axis = kViewDepthAxis; // no world axis; the view direction orients it
                    cand.offset = tDepth;
                    if (!scorePlane(BuildViewDepthSplit(interval, tDepth), cand)) continue; // stays +inf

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
            }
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

} // namespace nosp::spatial
