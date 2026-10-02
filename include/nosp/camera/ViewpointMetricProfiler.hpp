#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstdint>
#include <span>
#include <vector>

namespace nosp::camera {

/// Profiler parameters and scoring configuration.
struct ViewpointProfilerConfig {
    std::uint32_t gridResolution = 64;   ///< M x M ray grid density (default 64x64 = 4096 rays)
    float         aspectRatio    = 1.0f;  ///< Viewport aspect ratio (width / height)
    float         ct             = 1.0f;  ///< Cost weight per box test
    float         ci             = 1.2f;  ///< Cost weight per triangle test
    std::uint32_t jitterSeed     = 0;     ///< 0 = pixel center; >0 = deterministic sub-pixel jitter
};

/// Ground-truth viewpoint rendering and spatial metric profile.
struct ViewpointMetrics {
    double        primaryCost      = 0.0;  ///< C = Ct * boxTests + Ci * triTests
    std::uint64_t boxTests         = 0;    ///< Total AABB box intersection evaluations
    std::uint64_t triTests         = 0;    ///< Total triangle intersection evaluations
    std::uint32_t maxDepth         = 0;    ///< Maximum traversal stack depth reached
    std::uint32_t hitCount         = 0;    ///< Number of rays hitting at least one primitive
    float         hitCoverage      = 0.0f; ///< Fraction of total rays hitting scene geometry
    std::uint32_t childOverlapRays = 0;    ///< Rays intersecting both left and right child AABBs of root split
    float         childAreaRatio   = 0.0f; ///< Surface area ratio of child bounding boxes
};

/// Viewpoint metric profiler measuring rendering cost & spatial traversal efficiency.
class ViewpointMetricProfiler {
public:
    /// Headless ray grid generation: unprojects an M x M grid of pixel-center camera rays
    /// using inverse View-Projection matrix math (zero Raylib windowing dependencies).
    static void GenerateRayGrid(const Camera3D& camera,
                                std::uint32_t gridResolution,
                                float aspectRatio,
                                std::vector<Ray>& outRays,
                                std::uint32_t jitterSeed = 0);

    /// Profile a candidate FlatBVH over a pre-generated ray grid.
    /// Operates with zero heap allocations during execution.
    [[nodiscard]] static ViewpointMetrics ProfileViewpoint(
        const nosp::spatial::FlatBVH& bvh,
        std::span<const nosp::spatial::Triangle> tris,
        std::span<const Ray> rays,
        const ViewpointProfilerConfig& config = {});
};

} // namespace nosp::camera
