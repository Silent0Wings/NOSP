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
// AUTHORITATIVE CONVENTION: the split-plane sign convention is defined in ONE
// place -- SplitPlane in nosp/spatial/MeshSplitter.hpp -- and is NOT restated
// here. Read it there before reasoning about near/far. The only consequence
// this header relies on: "near" maps to MeshSplitter's "left" and "far" to
// "right", so the existing partition logic and invariants are reused verbatim
// rather than duplicated.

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

/// Inset applied to each end of the geometry depth range when deriving a
/// ViewDepthBand: this fraction of the range is kept clear of the endpoints so
/// a candidate plane cannot land ON a centroid depth through floating-point
/// round-trip error. 2% is orders of magnitude above the ~1e-7 relative error
/// of the DepthAt(NormalizedDepth(.)) round trip at any scene scale, while
/// leaving the band at 96% of the usable range.
inline constexpr float kViewDepthBandMargin = 0.02f;

/// Usable sub-band of the normalized view-depth slider for ONE pose: the range
/// of t values whose plane provably cuts the geometry into two non-empty sides.
///
/// WHY THIS EXISTS (backlog `view-depth-degenerate-split-guard`): the outer
/// clamp [kMinViewDepthT, kMaxViewDepthT] is applied against the AABB-projected
/// interval, and the AABB is routinely much wider than the actual geometry
/// along a thin view axis -- a plane at t = 0.05 of the AABB can sit entirely
/// outside the mesh, which makes `SplitConstrainedBuilder::BuildWithSplit`
/// silently fall back to a single-leaf tree (the artifact behind the withdrawn
/// +23.09% box-test "win"). A band derived from the TRIANGLE CENTROID DEPTHS --
/// the exact quantity MeshSplitter::ClassifyTriangles partitions on -- makes
/// every candidate two-sided by construction.
///
/// Invariants when `degenerate == false`:
///   * kMinViewDepthT <= tMin < tMax <= kMaxViewDepthT (the outer clamp from
///     ClampViewDepthT is never widened; consumers that only know the clamp
///     constants keep working unchanged);
///   * for EVERY t in [tMin, tMax], BuildViewDepthSplit(interval, t) leaves at
///     least one triangle on each side (verified against the real signed-
///     distance arithmetic at both endpoints, then held inward by monotonicity
///     of the centroid classification).
///
/// When `degenerate == true` no such t exists inside the outer clamp (empty
/// input, no centroid depth range, or the usable window collapsed); tMin/tMax
/// then hold the band midpoint and no sweep should be generated.
struct ViewDepthBand {
    float tMin = kMinViewDepthT;
    float tMax = kMaxViewDepthT;
    bool degenerate = false;
};

/// Fill \p out with \p numSteps uniform samples of t in
/// [band.tMin, band.tMax], endpoints pinned to the band exactly. Same
/// arithmetic as the outer-clamp overload, so a band equal to the outer clamp
/// reproduces kViewDepthSweep bit-for-bit.
/// Returns 0 (writing nothing) when \p band is degenerate or \p numSteps is 0;
/// a degenerate band must never yield candidate planes.
std::uint32_t BuildViewDepthSweep(std::span<float> out, std::uint32_t numSteps,
                                  const ViewDepthBand& band) noexcept;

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

/// Derive the usable slider band of \p tris under \p interval: the sub-band of
/// [kMinViewDepthT, kMaxViewDepthT] whose planes provably partition \p tris
/// two-sided with each side holding at least \p minRatio of the triangles (see
/// ViewDepthBand for the full contract and rationale). The default ratio is
/// MeshSplitter::kDefaultMinTriangleRatio, i.e. the SAME threshold
/// MeshSplitter::ValidateSplit enforces, so every band candidate passes the
/// evaluator's pre-scoring guard rather than only its non-emptiness half.
///
/// Allocation-free (two scalar extrema plus a bounded verification loop over
/// the triangle span), so it is safe on the evaluator's per-pose hot path.
[[nodiscard]] ViewDepthBand ComputeViewDepthBand(
    const ViewDepthInterval& interval,
    std::span<const Triangle> tris,
    float minRatio = MeshSplitter::kDefaultMinTriangleRatio) noexcept;

/// Result of partitioning a primitive set against a view-depth plane.
///
/// `stats.leftBox`/`stats.leftCount` are the NEAR side; `stats.rightBox`/
/// `stats.rightCount` are the FAR side.
///
/// See nosp/spatial/MeshSplitter.hpp for the authoritative sign convention.
struct ViewDepthPartitionResult {
    SplitStats stats{};
    SplitPlane plane{};          ///< Oriented plane; h >= 0 <=> NEAR (see SplitPlane)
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
///
/// See nosp/spatial/MeshSplitter.hpp for the authoritative sign convention
/// (h >= 0 is NEAR).
[[nodiscard]] SplitPlane BuildViewDepthSplit(
    const ViewDepthInterval& interval,
    float tDepth) noexcept;

/// Oriented split plane at an ABSOLUTE camera distance \p dSplit along the view
/// axis, NOT clamped to the object's band (view-depth-camera-to-object-slide:
/// planes between the camera and the object are one-sided and must be shown,
/// not hidden). BuildViewDepthSplit(i, t) == BuildViewDepthSplitAtDistance(i,
/// i.DepthAt(ClampViewDepthT(t))) by construction (it calls this).
[[nodiscard]] SplitPlane BuildViewDepthSplitAtDistance(
    const ViewDepthInterval& interval,
    float dSplit) noexcept;

/// Which side of a view-depth plane a world point falls on.
enum class ViewDepthSide : std::uint8_t {
    Near = 0, ///< h >= 0: at or closer than the plane
    Far = 1,  ///< h < 0: beyond the plane
};

/// Classify one world-space point (an instance centroid, say) against the
/// plane. Points whose depth is exactly on the plane are NEAR.
///
/// See nosp/spatial/MeshSplitter.hpp for the authoritative sign convention.
[[nodiscard]] ViewDepthSide ClassifyViewDepthPoint(
    const ViewDepthInterval& interval,
    float tDepth,
    const Vector3& point) noexcept;

/// Where a whole BOX lies relative to the view-depth plane
/// (neural-index-center-proxy-classification).
enum class ViewDepthBoxSide : std::uint8_t {
    Near = 0,     ///< every point of the box has h >= 0
    Far = 1,      ///< every point of the box has h < 0
    Straddle = 2, ///< the plane cuts the box
};

/// Classify an axis-aligned box against the plane by its depth RANGE, not its
/// centre: with c the box centre, e its half-extents and v the view axis,
/// z_min/z_max = z(c) -/+ (|v.x| e.x + |v.y| e.y + |v.z| e.z) -- the 8-corner
/// min/max identity the shared AABB-frustum test uses. Fully NEAR iff
/// dSplit - z_max >= 0, fully FAR iff dSplit - z_min < 0, else Straddle. A
/// zero-extent box reproduces ClassifyViewDepthPoint exactly (ties on the
/// plane are NEAR); a degenerate interval or a non-finite box is NEAR, the
/// "keep everything, drop nothing" rule. Allocation-free, inverted boxes are
/// handled through |extent|.
///
/// Straddle policy used by NOSPNeuralIndex (owner decision 2026-10-15): a
/// straddler goes to the side its CENTRE is on (ClassifyViewDepthPoint). The
/// plan's recommendation A (straddler -> NEAR, a valid whole-object
/// front-to-back order) was measured first on 1k bunny instances, 48 poses,
/// t = 0.5: median NEAR/FAR overlap / scene volume 0.1997 vs 0.1915 for the
/// centre rule, failing the pre-set "median non-increasing" tightness gate.
/// "Larger depth share" (B) is identical to the centre rule, because a box's
/// depth range is symmetric about its centre. nearCount + farCount == N holds
/// (no duplication).
[[nodiscard]] ViewDepthBoxSide ClassifyViewDepthBox(
    const ViewDepthInterval& interval,
    float tDepth,
    const BoundingBox& box) noexcept;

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
