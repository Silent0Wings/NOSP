#pragma once

// Discrete plane-bin labels (onion-knn-prototype-solver, plan_onion_knn_prototype_solver.md
// section 4.2, playground idea 32). A bin names one candidate of the 153-entry axis sweep:
// b = axis * 51 + offsetIndex, offsetIndex in [0, 50], offset t = offsetIndex / 50.
// Octahedral normal bins for oriented planes (knn-proto-octahedral-bins) are ADDITIVE and
// live in their own id space (OrientedPlaneBin, at the end of this header); the 153-entry
// axis encoding above and every .nospknn file written with it are unchanged.

#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"

#include <cstdint>

namespace nosp::spatial {

inline constexpr std::uint32_t kPlaneBinAxisSteps = 50;                        ///< AxisFamily(50)
inline constexpr std::uint32_t kPlaneBinOffsetsPerAxis = kPlaneBinAxisSteps + 1; ///< 51
inline constexpr std::uint32_t kPlaneBinCount = 3 * kPlaneBinOffsetsPerAxis;     ///< 153
inline constexpr std::uint16_t kNoPlaneBin = 0xFFFFu;  ///< Same value as neural::kNoPlane

struct PlaneBin {
    std::uint16_t id = kNoPlaneBin;
};

/// axis * 51 + offsetIndex. axis > 2 or offsetIndex > 50 -> { kNoPlaneBin }.
[[nodiscard]] PlaneBin EncodeAxisPlane(std::uint8_t axis, std::uint8_t offsetIndex) noexcept;

/// Bin of an axis candidate reported as a normalised offset t in [0, 1]
/// (PoseScore::bestAxis): offsetIndex = lround(t * 50). axis outside [0, 2], a
/// non-finite t, or an index outside [0, 50] -> { kNoPlaneBin }.
[[nodiscard]] PlaneBin PlaneBinFromAxisOffset(int axis, float offset) noexcept;

/// True for ids in [0, 153).
[[nodiscard]] constexpr bool IsValidPlaneBin(PlaneBin b) noexcept { return b.id < kPlaneBinCount; }

/// Axis (0..2) and offset index (0..50) of a valid bin. Undefined for an invalid bin.
[[nodiscard]] constexpr std::uint8_t PlaneBinAxis(PlaneBin b) noexcept {
    return static_cast<std::uint8_t>(b.id / kPlaneBinOffsetsPerAxis);
}
[[nodiscard]] constexpr std::uint8_t PlaneBinOffsetIndex(PlaneBin b) noexcept {
    return static_cast<std::uint8_t>(b.id % kPlaneBinOffsetsPerAxis);
}

/// Bin-centre plane: SplitPlane::AxisAligned(axis, root, float(offsetIndex) / 50.0f), the
/// same division AxisFamily::Generate uses, so the plane is bit-identical to the
/// evaluator's candidate `b.id`. An invalid bin returns a default SplitPlane.
[[nodiscard]] SplitPlane DecodePlaneBin(PlaneBin b, const BoundingBox& root) noexcept;

// -----------------------------------------------------------------------------
// Oriented (octahedral) plane bins -- knn-proto-octahedral-bins
// -----------------------------------------------------------------------------
// An oriented plane n.x - d (SplitPlane::Oriented convention) is binned as
//   (octahedral normal cell, offset bucket):
// the unit normal is mapped to [0,1]^2 with the octahedral map, the square is cut into
// normalRes x normalRes cells, and the offset d is bucketed uniformly over the root box's
// extent ALONG the cell-centre normal ([min_corner n.x, max_corner n.x], so the bucket
// width scales with the box). id = (cellV * normalRes + cellU) * offsetBuckets + bucket.
// Decode returns the CELL CENTRE normal and the bucket-centre offset; it is deterministic
// and Encode(Decode(id)) == id for every valid id.
//
// Error of one round trip (tested): angle(n, n') <= MaxNormalErrorRad(); the offset moves
// by at most half a bucket width along the cell-centre normal. These ids do NOT share the
// 153 axis-bin space and are not accepted by .nospknn v1 (plan section 8: v2 if the bin
// id width changes).

inline constexpr std::uint32_t kNoOrientedBin = 0xFFFFFFFFu;

struct OctahedralBinSpec {
    std::uint16_t normalRes = 32;     ///< cells per side of the octahedral square (>= 1)
    std::uint16_t offsetBuckets = 64; ///< offset buckets along the normal (>= 1)

    [[nodiscard]] constexpr std::uint32_t BinCount() const noexcept {
        return std::uint32_t(normalRes) * normalRes * offsetBuckets;
    }
    /// Also requires the bin count to fit in 32 bits below kNoOrientedBin, so ids never wrap.
    [[nodiscard]] constexpr bool Valid() const noexcept {
        return normalRes >= 1 && offsetBuckets >= 1 &&
               std::uint64_t(normalRes) * normalRes * offsetBuckets < std::uint64_t(kNoOrientedBin);
    }
    /// Conservative bound (radians) on the angle between a unit normal and its cell-centre
    /// normal: 3 * sqrt(2) / normalRes (verified by random and grid sweeps in the tests).
    [[nodiscard]] float MaxNormalErrorRad() const noexcept;
};

struct OrientedPlaneBin {
    std::uint32_t id = kNoOrientedBin;
};

[[nodiscard]] constexpr bool IsValidOrientedBin(OrientedPlaneBin b, const OctahedralBinSpec& s) noexcept {
    return s.Valid() && b.id < s.BinCount();
}

/// Continuous octahedral map of a direction (need not be unit) to [0,1]^2. A zero or
/// non-finite vector maps to (0.5, 0.5) (+Z).
void OctahedralEncodeUnit(const Vector3& dir, float& u, float& v) noexcept;
/// Inverse: (u, v) in [0,1]^2 (clamped) to a unit vector.
[[nodiscard]] Vector3 OctahedralDecodeUnit(float u, float v) noexcept;

/// Extent [lo, hi] of the root box's corners projected on n.
void BoxExtentAlong(const BoundingBox& root, const Vector3& n, float& lo, float& hi) noexcept;

/// Bin of an oriented plane. The normal (and d) are scaled to unit length first; a zero /
/// non-finite normal or d, or an invalid spec, gives { kNoOrientedBin }. d is clamped into
/// the box's extent along the cell-centre normal.
[[nodiscard]] OrientedPlaneBin EncodeOrientedPlane(const SplitPlane& plane, const BoundingBox& root,
                                                   const OctahedralBinSpec& spec) noexcept;

/// Cell-centre normal and bucket-centre offset of a valid bin; an invalid bin returns a
/// default SplitPlane.
[[nodiscard]] SplitPlane DecodeOrientedBin(OrientedPlaneBin b, const BoundingBox& root,
                                           const OctahedralBinSpec& spec) noexcept;

} // namespace nosp::spatial
