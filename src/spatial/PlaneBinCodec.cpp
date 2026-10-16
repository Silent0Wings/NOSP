#include "nosp/spatial/PlaneBinCodec.hpp"

#include <cmath>

namespace nosp::spatial {

PlaneBin EncodeAxisPlane(std::uint8_t axis, std::uint8_t offsetIndex) noexcept {
    if (axis > 2 || offsetIndex > kPlaneBinAxisSteps) return PlaneBin{ kNoPlaneBin };
    return PlaneBin{ static_cast<std::uint16_t>(axis * kPlaneBinOffsetsPerAxis + offsetIndex) };
}

PlaneBin PlaneBinFromAxisOffset(int axis, float offset) noexcept {
    if (axis < 0 || axis > 2 || !std::isfinite(offset)) return PlaneBin{ kNoPlaneBin };
    const double scaled = double(offset) * double(kPlaneBinAxisSteps);
    // Range-check before lround: its result is unspecified outside long's range.
    if (!(scaled >= -0.5 && scaled < double(kPlaneBinAxisSteps) + 0.5)) return PlaneBin{ kNoPlaneBin };
    const long index = std::lround(scaled);
    if (index < 0 || index > static_cast<long>(kPlaneBinAxisSteps)) return PlaneBin{ kNoPlaneBin };
    return EncodeAxisPlane(static_cast<std::uint8_t>(axis), static_cast<std::uint8_t>(index));
}

SplitPlane DecodePlaneBin(PlaneBin b, const BoundingBox& root) noexcept {
    if (!IsValidPlaneBin(b)) return SplitPlane{};
    // Same float division as AxisFamily::Generate, so the plane is bit-identical.
    const float offset = static_cast<float>(PlaneBinOffsetIndex(b)) / static_cast<float>(kPlaneBinAxisSteps);
    return SplitPlane::AxisAligned(PlaneBinAxis(b), root, offset);
}

} // namespace nosp::spatial
