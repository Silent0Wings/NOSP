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
    double        primaryCost      = 0.0;  ///< C = Ct * boxTests + Ci * triTests (frozen contract)
    std::uint64_t boxTests         = 0;    ///< Total AABB box intersection evaluations
    std::uint64_t triTests         = 0;    ///< Total triangle intersection evaluations
    std::uint32_t maxDepth         = 0;    ///< Maximum traversal stack depth reached
    std::uint32_t hitCount         = 0;    ///< Number of rays hitting at least one primitive
    float         hitCoverage      = 0.0f; ///< Fraction of total rays hitting scene geometry
    std::uint32_t childOverlapRays = 0;    ///< Rays intersecting both left and right child AABBs of root split
    float         childAreaRatio   = 0.0f; ///< SA(left) / (SA(left) + SA(right)); 0 for degenerate trees
};

/// Deterministic, headless viewpoint metric profiler.
///
/// Relationship to nosp::spatial::ViewpointMetricProfiler: THIS module scores
/// a FlatBVH by ray traversal (Ct*boxTests + Ci*triTests); that module scores
/// raw geometry from a frustum by software rasterization (overdraw / depth
/// complexity) plus frustum culling without building or traversing a BVH.
///
/// Ray grid generation uses inverse view-projection matrix math only — no
/// Raylib windowing calls (GetScreenToWorldRay is prohibited: it depends on
/// window size; plan_viewpoint_metric_profiler.md section 3 freezes the
/// column-major unprojection convention including the perspective
/// w-divide). Profiling delegates traversal to nosp::spatial::TraceRaySet
/// (section 2.1) and performs ZERO heap allocations (section 2.2 rules L1-L5).
class ViewpointMetricProfiler {
public:
    /// FROZEN collection constant: GenerateRayGrid puts every ray origin on this
    /// near plane, so it is part of every recorded dataset (owner decision
    /// 2026-10-16, scale-aware-epsilons-unwired; measurement in the .cpp). Viewers
    /// that draw the profiled frustum read THIS constant (frozen-near-plane-coupling).
    static constexpr double kRayGridNearPlane = 0.01;

    /// Headless ray grid generation: unprojects an M x M grid of pixel-center
    /// camera rays using inverse View-Projection matrix math (zero Raylib
    /// windowing call dependencies).
    ///
    /// L1: writes into the CALLER-OWNED outRays (profiler never allocates the
    /// grid); caller reserve()s M*M entries once per view. gridResolution is
    /// clamped to [16, 128]; empty output signals invalid input (logged once).
    static void GenerateRayGrid(const Camera3D& camera,
                                std::uint32_t gridResolution,
                                float aspectRatio,
                                std::vector<Ray>& outRays,
                                std::uint32_t jitterSeed = 0);

    /// Profile a candidate FlatBVH over a pre-generated ray grid.
    /// Operates with zero heap allocations during execution:
    /// outHits is caller-owned scratch with rays.size() entries (rules L1-L4
    /// in plan section 2.2) — TraceRaySet fills it per ray, and hit coverage
    /// / child-overlap derive from it without any profiler-side allocation.
    /// The spans are valid only for the duration of one call (L3).
    /// Determinism (L5): identical (bvh, tris, rays, config) produce
    /// bit-identical ViewpointMetrics.
    [[nodiscard]] static ViewpointMetrics ProfileViewpoint(
        const nosp::spatial::FlatBVH& bvh,
        std::span<const nosp::spatial::Triangle> tris,
        std::span<const Ray> rays,
        std::span<nosp::spatial::RayHit> outHits,
        const ViewpointProfilerConfig& config = {});

    /// Convenience overload allocating temporary scratch buffer for RayHit output.
    [[nodiscard]] static ViewpointMetrics ProfileViewpoint(
        const nosp::spatial::FlatBVH& bvh,
        std::span<const nosp::spatial::Triangle> tris,
        std::span<const Ray> rays,
        const ViewpointProfilerConfig& config = {}) {
        std::vector<nosp::spatial::RayHit> scratch(rays.size());
        return ProfileViewpoint(bvh, tris, rays, scratch, config);
    }
};

} // namespace nosp::camera
