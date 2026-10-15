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

/// Shared retention rules for one (cHeld, cOptRaw, cSah) cost triple.
///
/// This is THE definition of flat / rho / pass used by both the neighborhood
/// probe (ProbeAnchor) and single-pose path scoring (ScorePose); keeping it in
/// one place is what makes a path-replay rho comparable to a probe rho.
///
/// Rules (bit-identical to the original ProbeAnchor loop body):
///   * cOptRaw = +inf (no optimum) means cOpt collapses to cSah.
///   * flat when there is no optimum, cSah <= 0, or headroom/cSah < epsilonFlat.
///   * flat: rho is NaN; pass when cHeld <= cOpt * (1 + epsilonFlat).
///   * non-flat: rho = (cSah - cHeld)/(cSah - cOpt); pass when rho >= threshold.
///     A rejected held plane (cHeld = +inf) yields rho = -inf and fails.
struct RetentionVerdict {
    double cOpt = 0.0;  ///< Effective optimum cost (cSah when no optimum exists)
    float rho = 0.0f;   ///< NaN when flat
    bool flat = false;
    bool pass = false;
};

[[nodiscard]] RetentionVerdict ComputeRetentionVerdict(double cHeld, double cOptRaw, double cSah,
                                                       float epsilonFlat,
                                                       float retentionThreshold) noexcept;

/// Oracle ground truth at one camera pose: the path-replay analog of
/// ProbeAnchor's per-neighbor scoring (plan onion-operational-inference-layer,
/// Phase 0). Costs use the same composite measure as RetentionSample.
struct PoseScore {
    double cSah = 0.0;                                       ///< Unconstrained SAH tree cost
    double cOptRaw = 0.0;                                    ///< Min over families; +inf when noOptimum
    bool noOptimum = true;                                   ///< No valid candidate at this pose
    CandidateSplit bestAxis{};                               ///< Winning axis candidate (valid flag)
    double viewDepthBestCost = 0.0;                          ///< +inf when viewDepthValid == false
    float viewDepthBestT = 0.5f;                             ///< Winning depth slider
    bool viewDepthValid = false;                             ///< Depth family produced a finite cost
};

/// Reusable scratch for per-pose oracle scoring. Buffers grow on first use and
/// keep capacity, so steady-state scoring performs zero heap allocations.
struct PoseScoreScratch {
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> indices;
    std::vector<float> viewDepthSweep;
    std::vector<CandidateSplit> validCandidates;
    FlatBVH viewDepthBvh;
    BuildArena arena;

    void Reserve(std::size_t trisCount, std::size_t rayCount,
                 std::uint32_t stepCount, std::uint32_t vdSteps);
};

/// Reusable scratch for ProbeAnchor. Buffers grow on first use and keep capacity.
struct ProbeScratch : PoseScoreScratch {
    std::vector<camera::NeighborPose> neighbors;
    std::vector<float> rhoWork;
    FlatBVH heldBvh;
    bool heldValid = false;

    void Reserve(std::size_t trisCount, std::size_t rayCount,
                 std::uint32_t stepCount, std::uint32_t vdSteps) {
        PoseScoreScratch::Reserve(trisCount, rayCount, stepCount, vdSteps);
        if (heldBvh.nodes.capacity() < 2 * trisCount) heldBvh.nodes.reserve(2 * trisCount);
        if (heldBvh.primIndices.capacity() < trisCount) heldBvh.primIndices.reserve(trisCount);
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

    /// Score one camera pose against the oracle (plan
    /// onion-operational-inference-layer, Phase 0). Generates the pose's
    /// unjittered ray grid (jitterSeed 0), traces the cached SAH tree and every
    /// cached axis candidate, and rebuilds + traces the view-depth family.
    /// This is the expensive ground-truth sweep: call it once per replayed
    /// frame, then derive every gate's retention from the same result via
    /// TraceHeld + ComputeRetentionVerdict.
    /// @throws std::invalid_argument when the probe holds an empty mesh
    [[nodiscard]] PoseScore ScorePose(const Camera3D& camera, PoseScoreScratch& scratch) const;

    /// Trace one held world-plane tree against an existing ray grid (typically
    /// scratch.rays of the last ScorePose call, whose hits buffer can serve as
    /// `hits`). Returns the composite cost, or +inf when the tree is empty
    /// (a held plane that was rejected as degenerate).
    [[nodiscard]] double TraceHeld(const FlatBVH& heldBvh, std::span<const Ray> rays,
                                   std::span<RayHit> hits) const;

    /// Build the traceable tree of a held world plane into caller-owned
    /// storage. This is the "switch": adopting a new plane costs exactly one
    /// rebuild, so timing this call measures the switch cost C_switch.
    /// Returns false when the plane is rejected as degenerate; `out` is then
    /// left empty (TraceHeld reports +inf for it).
    bool BuildHeldTree(const SplitPlane& plane, FlatBVH& out, PoseScoreScratch& scratch) const;

private:
    /// Shared scoring core: ray grid for `camera` with `jitterSeed`, then SAH,
    /// cached-axis, and view-depth sweeps. Used by ProbeAnchor (per neighbor)
    /// and ScorePose (single pose). `scratch.rays` holds the grid on return.
    [[nodiscard]] PoseScore ScorePoseCore(const Camera3D& camera, std::uint32_t jitterSeed,
                                          PoseScoreScratch& scratch) const;

    /// Throws std::logic_error when the caller's triangles no longer match the
    /// bytes the cached trees were built from (heuristic-cache-validity-audit):
    /// the probe refuses instead of tracing stale trees over live geometry.
    void RequireUnchangedGeometry() const;

    std::span<const Triangle> tris_;
    std::vector<Triangle> snapshot_; ///< Byte copy of tris_ at construction (exact validity key)
    ProbeConfig config_;
    BoundingBox sceneBounds_{};
    FlatBVH sahBvh_;
    std::vector<CachedAxisSplit> cachedAxisSplits_;
};

/// World-space plane of the oracle winner at a pose: the view-depth winner when
/// it is valid and cheaper than the axis winner, else the axis winner. A
/// view-depth winner is rebuilt with the same interval and slider the scorer
/// used, so its world plane is exactly the one that was scored. Falls back to
/// the scene-center X plane when the score has no valid candidate.
[[nodiscard]] SplitPlane WinningPlaneFromScore(const PoseScore& score, const Camera3D& camera,
                                               const BoundingBox& bounds);

} // namespace nosp::spatial
