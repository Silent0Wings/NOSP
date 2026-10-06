#pragma once

// View-aligned depth slicing: an oriented split plane whose normal is the
// camera look axis, slid forward and backward ALONG that axis.
//
// Design intent (`.ignore/design_intent.md`, `.ignore/Model view/
// 03_bunny_view_dependent_splits.md` section 3): the third promised cut is not
// a world X/Y/Z plane but a plane orthogonal to the central view ray, placed
// by a camera-RELATIVE distance. This header owns the geometry; the training
// and runtime layers own the choice of distance.
//
// SIGN CONVENTION -- the one thing every caller must know. The plane normal is
// `-viewForward`, so a point's signed distance is
//
//     h(x) = d_split - z(x),    z(x) = dot(viewForward, x - cameraPos)
//
// and therefore `h >= 0` is the NEAR (camera-facing) side. That is exactly
// MeshSplitter's "left = h >= 0" convention, so view-depth partitioning is the
// already-tested axis-aligned partitioner driven with a rotated normal: no
// second partition implementation, and no second set of invariants to keep in
// sync. `ViewDepthPartitionResult` names the sides near/far so no caller has
// to remember which of left/right is which.

#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"    // SplitPlane, SplitStats
#include "nosp/spatial/TraversalKernel.hpp" // Triangle

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace nosp::spatial {

/// Lower bound of the normalized view-depth slider.
/// The band is inset from [0, 1] because a split at either extreme degenerates
/// to "everything on one side" (see MeshSplitter::ValidateSplit).
inline constexpr float kMinViewDepthT = 0.05f;

/// Upper bound of the normalized view-depth slider.
inline constexpr float kMaxViewDepthT = 0.95f;

/// Candidate count of the default depth sweep: t = 0.05, 0.10, ... 0.95.
inline constexpr std::uint32_t kDefaultViewDepthSteps = 19;

/// Below this view-depth extent the interval carries no usable direction to
/// slide along (camera at the target, or a bounding box seen exactly edge-on),
/// and partitioning degenerates to a single side.
inline constexpr float kMinViewDepthExtent = 1e-6f;

/// Default candidate sweep: kDefaultViewDepthSteps samples of t in
/// [kMinViewDepthT, kMaxViewDepthT], endpoints included, uniform spacing.
/// Generated at compile time so the training labeler, the runtime controller
/// and the tests cannot drift apart about what candidate k means.
/// The arithmetic here is deliberately identical to BuildViewDepthSweep's, down
/// to the operation order and the pinned final sample, so the compile-time
/// table and the runtime generator are bit-identical for the same step count.
inline constexpr auto kViewDepthSweep = [] {
    std::array<float, kDefaultViewDepthSteps> t{};
    constexpr float span = kMaxViewDepthT - kMinViewDepthT;
    constexpr float inv = 1.0f / static_cast<float>(kDefaultViewDepthSteps - 1);
    for (std::size_t i = 0; i < t.size(); ++i) {
        t[i] = kMinViewDepthT + span * (static_cast<float>(i) * inv);
    }
    t[t.size() - 1] = kMaxViewDepthT;
    return t;
}();

/// Fill \p out with \p numSteps uniform samples of t in
/// [kMinViewDepthT, kMaxViewDepthT], endpoints included. \p numSteps == 1
/// writes the lower bound; \p numSteps == 0 writes nothing.
/// Returns the number of samples written.
std::uint32_t BuildViewDepthSweep(std::span<float> out, std::uint32_t numSteps) noexcept;

/// View-depth interval of a world bounding box measured from a camera pose.
///
/// zNear/zFar are the extremes of the box's 8 corners projected onto the
/// normalized view axis (plan section 2.1). `depthExtent` is zFar - zNear, so
/// it is >= 0 by construction.
struct ViewDepthInterval {
    float zNear = 0.0f;      ///< Minimum depth along the view axis
    float zFar = 0.0f;       ///< Maximum depth along the view axis
    float depthExtent = 0.0f;///< zFar - zNear (>= 0)

    /// Normalized camera look direction. Defaults to raylib's -Z convention
    /// when the camera pose is degenerate (position == target).
    Vector3 viewForward{ 0.0f, 0.0f, -1.0f };

    Vector3 cameraPos{ 0.0f, 0.0f, 0.0f };

    /// True when this interval cannot support a meaningful depth split: the
    /// camera look direction was undefined, or `depthExtent` collapsed below
    /// kMinViewDepthExtent. Callers must then keep every primitive on one side
    /// rather than drop any (see PartitionTrianglesViewDepth).
    bool degenerate = false;

    /// Signed view depth of a world point: z(x) = dot(viewForward, x - cameraPos).
    [[nodiscard]] float DepthOf(const Vector3& x) const noexcept;

    /// Absolute split distance for a normalized slider value: zNear + t * extent.
    /// \p tDepth is expected pre-mapped into [0, 1]; it is NOT clamped here, so
    /// the value stays meaningful for callers that extrapolate deliberately.
    [[nodiscard]] float DepthAt(float tDepth) const noexcept;

    /// Inverse of DepthAt: the normalized slider value of an absolute distance.
    /// Returns 0.5 when the extent is degenerate (nothing to invert).
    [[nodiscard]] float NormalizedDepth(float distance) const noexcept;
};

/// Result of partitioning a primitive set against a view-depth plane.
///
/// `stats.leftBox`/`stats.leftCount` are the NEAR side; `stats.rightBox`/
/// `stats.rightCount` are the FAR side. The left/right names leak through from
/// SplitStats, which is reused verbatim (one bounding-box routine, one area
/// routine, one overlap routine for every splitter in the repo).
struct ViewDepthPartitionResult {
    SplitStats stats{};
    SplitPlane plane{};          ///< Oriented plane; h >= 0 <=> NEAR
    float tDepth = 0.5f;         ///< Slider value actually used (clamped/NaN-safe)
    float splitDistance = 0.0f;  ///< Absolute distance from cameraPos to the plane
    bool degenerate = false;     ///< Input interval was degenerate; all prims NEAR
};

/// Normalized camera look direction dot(target - position), falling back to
/// raylib's -Z when the pose is degenerate. Never returns a non-unit or NaN
/// vector, so downstream projections stay finite.
[[nodiscard]] Vector3 ComputeViewForward(const Camera3D& camera) noexcept;

/// Map a raw slider value into [kMinViewDepthT, kMaxViewDepthT].
/// NaN and non-finite inputs map to the band midpoint rather than propagating:
/// a NaN normal would poison every signed distance downstream (all comparisons
/// against NaN are false, so the partition would silently become one-sided).
[[nodiscard]] float ClampViewDepthT(float tDepth) noexcept;

/// Project all 8 corners of \p bounds onto the camera view axis.
/// A degenerate camera pose falls back to -Z; an empty or non-finite box yields
/// `degenerate == true` with a zeroed interval rather than infinities.
[[nodiscard]] ViewDepthInterval ComputeViewDepthInterval(
    const Camera3D& camera,
    const BoundingBox& bounds) noexcept;

/// Oriented split plane at normalized depth \p tDepth.
/// Normal is -viewForward (so h >= 0 is NEAR) and the offset is
/// `d = -(dot(viewForward, cameraPos) + splitDistance)`, which is the n.x - d
/// form SplitPlane/SplitConstrainedBuilder expect.
/// \p tDepth is clamped by ClampViewDepthT; the effective value is reported by
/// PartitionTrianglesViewDepth, never silently swallowed there.
[[nodiscard]] SplitPlane BuildViewDepthSplit(
    const ViewDepthInterval& interval,
    float tDepth) noexcept;

/// Which side of a view-depth plane a world point falls on.
enum class ViewDepthSide : std::uint8_t {
    Near = 0, ///< h >= 0: at or closer than the plane
    Far = 1,  ///< h < 0: beyond the plane
};

/// Classify one world-space point (an instance centroid, say) against the
/// plane. Points whose depth is exactly on the plane are NEAR, matching the
/// `h >= 0` convention; NaN depths are FAR, matching MeshSplitter.
[[nodiscard]] ViewDepthSide ClassifyViewDepthPoint(
    const ViewDepthInterval& interval,
    float tDepth,
    const Vector3& point) noexcept;

/// In-place, allocation-free partition of \p indices into [NEAR | FAR].
///
/// Reorders \p indices only -- the triangle array is read-only -- and computes
/// tight sub-bounding boxes, surface areas, child counts and box overlap for
/// both sides. Order within a side follows std::partition (deterministic, not
/// stable); see MeshSplitter::ClassifyTriangles for why stability is traded
/// away on this hot path.
///
/// NO PRIMITIVE IS EVER DROPPED: a degenerate interval routes every index to
/// the NEAR side with an empty FAR side, and the result's `degenerate` flag is
/// set. Callers that must cover all geometry can therefore always take the
/// union of the two child ranges as the complete input set.
[[nodiscard]] ViewDepthPartitionResult PartitionTrianglesViewDepth(
    std::span<const Triangle> tris,
    std::span<std::uint32_t> indices,
    const ViewDepthInterval& interval,
    float tDepth) noexcept;

} // namespace nosp::spatial
