#pragma once

#include "nosp/Core.hpp"
#include "nosp/camera/NeighborhoodSampler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <tuple>
#include <vector>

namespace nosp::spatial {

/// Position shells and look shells of the default NeighborhoodConfig.
inline constexpr std::size_t kProbePositionShells = std::tuple_size_v<decltype(camera::NeighborhoodConfig::positionShells)>;
inline constexpr std::size_t kProbeLookShells = std::tuple_size_v<decltype(camera::NeighborhoodConfig::lookShellsDeg)>;

/// Retention of a held plane at one neighbor pose.
///
/// Costs use the same composite measure (Ct·boxTests + Ci·triTests) for all three:
///   cHeld: the held world plane traced at the neighbor,
///   cOpt:  the neighbor's own best candidate (min over the axis and view-depth families),
///   cSah:  the unconstrained SAH tree traced at the neighbor.
struct RetentionSample {
    std::uint16_t neighborIndex = 0;             ///< Index in the NeighborPose array
    camera::NeighborKind kind = camera::NeighborKind::Noise;
    std::uint8_t shell = 0;                      ///< Position or look shell index
    double cHeld = 0.0;                          ///< +inf when the held plane is rejected at this pose
    double cOpt = 0.0;
    double cSah = 0.0;
    float rho = 0.0f;                            ///< (cSah − cHeld)/(cSah − cOpt); −inf if held rejected; NaN if flat
    bool flat = false;                           ///< Headroom below epsilonFlat: rho undefined
    bool pass = false;                           ///< flat: cHeld ≤ cOpt·(1+ε); else rho ≥ retentionThreshold
};

/// Retention metrics for one anchor pose.
struct AnchorRetention {
    std::uint32_t anchorId = 0;
    float validRadius = 0.0f;          ///< r*: position displacement (units of R) of the largest prefix of shells that all pass; 0 if shell 0 fails
    float lookToleranceDeg = 0.0f;     ///< β*: same rule over look shells at zero displacement
    float noiseFloorRho = 0.0f;        ///< Minimum non-flat ρ over the noise jitters (NaN if all flat)
    bool noiseLimited = false;         ///< The first failing shell fails only by noise-floor-sized amounts

    std::array<float, kProbePositionShells> rhoMinPerShell{};     ///< NaN when a shell has no non-flat neighbor
    std::array<float, kProbePositionShells> rhoP10PerShell{};
    std::array<float, kProbePositionShells> rhoMedianPerShell{};
    std::array<float, kProbeLookShells> rhoMinPerLook{};

    std::uint32_t flatCount = 0;       ///< Neighbors with no meaningful ρ
    std::uint32_t outOfViewCount = 0;  ///< Look neighbors skipped as out of view
};

/// Configuration for plane retention probing.
struct ProbeConfig : EvaluatorConfig {
    float epsilonFlat = 0.005f;         ///< Headroom below which a neighbor is flat (0.5%)
    float retentionThreshold = 0.97f;   ///< ρ required for a non-flat neighbor to pass
    camera::NeighborhoodConfig neighborhood{};
};

/// Cached axis-aligned candidate split with its pre-built BVH.
struct CachedAxisSplit {
    CandidateSplit candidate{};
    FlatBVH bvh;
    bool valid = false;
};

/// Reusable scratch for ProbeAnchor. Buffers grow on first use and keep capacity.
struct ProbeScratch {
    std::vector<camera::NeighborPose> neighbors;
    std::vector<Ray> rays;
    std::vector<RayHit> scratchHits;
    std::vector<std::uint32_t> scratchIndices;
    std::vector<float> rhoWork;
    std::vector<float> viewDepthSweep;
    std::vector<CandidateSplit> validCandidates;
    FlatBVH heldBvh;
    FlatBVH viewDepthBvh;
    BuildArena arena;
    bool heldValid = false;

    void Reserve(std::size_t trisCount, std::size_t rayCount,
                 std::uint32_t stepCount, std::uint32_t vdSteps) {
        if (scratchIndices.size() < trisCount) scratchIndices.resize(trisCount);
        if (rays.size() < rayCount) rays.resize(rayCount);
        if (scratchHits.size() < rayCount) scratchHits.resize(rayCount);
        arena.Reserve(static_cast<std::uint32_t>(trisCount));
        if (validCandidates.capacity() < 3 * (stepCount + 1)) validCandidates.reserve(3 * (stepCount + 1));
        if (viewDepthSweep.capacity() < vdSteps) viewDepthSweep.reserve(vdSteps);
        if (heldBvh.nodes.capacity() < 2 * trisCount) heldBvh.nodes.reserve(2 * trisCount);
        if (heldBvh.primIndices.capacity() < trisCount) heldBvh.primIndices.reserve(trisCount);
        if (viewDepthBvh.nodes.capacity() < 2 * trisCount) viewDepthBvh.nodes.reserve(2 * trisCount);
        if (viewDepthBvh.primIndices.capacity() < trisCount) viewDepthBvh.primIndices.reserve(trisCount);
    }
};

/// Aggregate per-neighbor samples into per-anchor validity metrics.
///
/// Pure function: no geometry, no labeler. `samples` holds one entry per written
/// neighbor, each with `pass` already decided. `outOfViewCount` is the number of
/// look neighbors skipped by GenerateNeighbors. `workspace` is scratch for the
/// percentile sort.
///
/// Radius rule (worst case over directions): r* is the largest position shell k such
/// that every neighbor on shells 0..k passes. Shells beyond the first failure never
/// extend the radius, even if a later shell passes. β* follows the same prefix rule
/// over look shells, and a look shell with no written neighbor (out of view) stops it.
[[nodiscard]] AnchorRetention AggregateAnchorRetention(std::uint32_t anchorId,
                                                       std::span<const RetentionSample> samples,
                                                       std::uint32_t outOfViewCount,
                                                       const ProbeConfig& config,
                                                       std::vector<float>& workspace);

/// Plane retention prober: measures how long a world-space plane stays good as the camera moves.
///
/// Builds a view-independent tree cache (unconstrained SAH tree and all axis-candidate
/// trees) once during construction. For each neighbor pose, re-traces the held plane
/// and cached trees against the new ray grid, rebuilding only view-depth candidates.
class PlaneRetentionProbe {
public:
    /// `tris` must outlive the probe.
    PlaneRetentionProbe(std::span<const Triangle> tris, const ProbeConfig& config = {});

    /// Probe one anchor pose with its held plane.
    ///
    /// @param anchor Anchor camera pose
    /// @param heldPlane World-space plane, held fixed for every neighbor (never re-derived)
    /// @param worldCenter Object center in world space
    /// @param boundingSphereRadius Scene bounding-sphere radius R
    /// @param anchorId Id recorded in the result
    /// @param samplesOut Receives one sample per written neighbor; size ≥ NeighborCount(config.neighborhood)
    /// @param scratch Reusable scratch
    /// @throws std::invalid_argument when samplesOut is too small
    [[nodiscard]] AnchorRetention ProbeAnchor(const Camera3D& anchor,
                                              const SplitPlane& heldPlane,
                                              Vector3 worldCenter,
                                              float boundingSphereRadius,
                                              std::uint32_t anchorId,
                                              std::span<RetentionSample> samplesOut,
                                              ProbeScratch& scratch) const;

    [[nodiscard]] const ProbeConfig& Config() const noexcept { return config_; }

private:
    std::span<const Triangle> tris_;
    ProbeConfig config_;
    BoundingBox sceneBounds_{};
    FlatBVH sahBvh_;
    std::vector<CachedAxisSplit> cachedAxisSplits_;
};

} // namespace nosp::spatial
