#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <algorithm>
#include <cmath>
#include <numeric>

namespace nosp::spatial {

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

    std::vector<CandidateSplit> validCandidates;
    validCandidates.reserve(candidates.size());

    for (std::size_t i = 0; i < candidates.size(); ++i) {
        auto& cand = candidates[i];
        const SplitPlane plane = SplitPlane::AxisAligned(cand.axis, sceneBounds, cand.offset);

        // Pre-validate partition balance via MeshSplitter classification
        std::iota(scratchIndices.begin(), scratchIndices.end(), 0u);
        std::uint32_t leftCount = 0;
        MeshSplitter::ClassifyTriangles(plane, tris, scratchIndices, leftCount);
        const std::uint32_t rightCount = static_cast<std::uint32_t>(tris.size()) - leftCount;

        const SplitReject reject = MeshSplitter::ValidateSplit(leftCount, rightCount, config.minTriangleRatio);
        if (reject != SplitReject::None) {
            cand.valid = false;
            cand.cost = std::numeric_limits<float>::infinity();
            result.costVector[i] = cand.cost;
            continue;
        }

        // Build BVH forced with candidate root split
        const FlatBVH candidateBvh = SplitConstrainedBuilder::BuildWithSplit(
            tris, plane, config.buildConfig, arena);

        // Profile traversal metrics
        const camera::ViewpointMetrics metrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
            candidateBvh, tris, cachedRays, scratchHits, profCfg);

        cand.valid = true;
        cand.cost = static_cast<float>(metrics.primaryCost);
        cand.boxTests = metrics.boxTests;
        cand.triTests = metrics.triTests;

        result.costVector[i] = cand.cost;
        validCandidates.push_back(cand);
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
