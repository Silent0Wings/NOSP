#pragma once

#include "nosp/Core.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Evaluated candidate split configuration.
struct CandidateSplit {
    int axis = 0;           ///< 0: X, 1: Y, 2: Z
    float offset = 0.5f;    ///< Normalized offset t in [0.0, 1.0]
    float cost = std::numeric_limits<float>::infinity(); ///< Traversal cost (infinity if degenerate)
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    bool valid = false;
};

/// Ground truth evaluation result across all candidate split planes for a viewpoint.
struct EvaluationResult {
    CandidateSplit bestSplit;         ///< Optimal split minimizing viewpoint traversal cost
    float sahCost = 0.0f;             ///< Viewpoint traversal cost of standard unconstrained SAH BVH
    float headroomPct = 0.0f;         ///< Headroom delta: (sahCost - bestSplit.cost) / sahCost * 100.0f
    bool nearTie = false;             ///< True if 2nd best candidate cost is within 1% of bestSplit.cost
    std::vector<float> costVector;    ///< Full cost vector for all candidates (size = 3 * (stepCount + 1))
    std::vector<CandidateSplit> topK; ///< Top-K valid candidates sorted ascending by cost
};

/// Configuration for optimal slice evaluation sweeps.
struct EvaluatorConfig {
    std::uint32_t stepCount = 50;     ///< Offsets = stepCount + 1 (50 -> 51 samples, dt = 0.02)
    float minTriangleRatio = MeshSplitter::kDefaultMinTriangleRatio; ///< Degenerate threshold (0.05)
    std::uint32_t rayGridResolution = 64; ///< Ray grid resolution (64x64 = 4096 rays)
    float aspectRatio = 1.0f;         ///< Viewport aspect ratio
    float ct = 1.0f;                  ///< Node box test cost weight
    float ci = 1.2f;                  ///< Primitive intersection cost weight
    std::uint32_t topKCount = 5;      ///< Number of top-k split candidates to record
    BuildConfig buildConfig{};        ///< Underlying BVH build configuration
};

/// Ground-truth optimal spatial partition evaluator.
///
/// Sweeps 153 candidate split planes (3 axes x 51 offsets t in [0.0, 1.0]) per camera pose
/// using ViewpointMetricProfiler to find the empirical optimal split slice* and compute
/// SAH headroom.
class OptimalSliceEvaluator {
public:
    /// Generate deterministic grid of candidates: 3 axes * (stepCount + 1) offsets.
    /// Integer-driven generation guarantees exactly 3 * (stepCount + 1) candidates without float drift.
    [[nodiscard]] static std::vector<CandidateSplit> GenerateCandidateGrid(std::uint32_t stepCount = 50);

    /// Compute tight bounding box over input triangles.
    [[nodiscard]] static BoundingBox ComputeSceneBounds(std::span<const Triangle> tris);

    /// Evaluate candidate splits against a viewpoint with full automatic caching.
    [[nodiscard]] static EvaluationResult EvaluateViewpoint(
        std::span<const Triangle> tris,
        const Camera3D& camera,
        const EvaluatorConfig& config = {});

    /// Overload with pre-cached ray grid and reusable arenas to achieve zero runtime heap allocations.
    [[nodiscard]] static EvaluationResult EvaluateViewpointWithCachedRays(
        std::span<const Triangle> tris,
        const BoundingBox& sceneBounds,
        std::span<const Ray> cachedRays,
        std::span<RayHit> scratchHits,
        std::span<std::uint32_t> scratchIndices,
        BuildArena& arena,
        const EvaluatorConfig& config = {});
};

} // namespace nosp::spatial
