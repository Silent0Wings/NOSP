#pragma once

// Discrete plane-bin labels (onion-knn-prototype-solver, plan_onion_knn_prototype_solver.md
// section 4.2, playground idea 32). A bin names one candidate of the 153-entry axis sweep:
// b = axis * 51 + offsetIndex, offsetIndex in [0, 50], offset t = offsetIndex / 50.
// Octahedral normal bins for oriented families are a follow-up (plan section 8).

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

} // namespace nosp::spatial
