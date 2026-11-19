#include "nosp/spatial/PlaneBinCodec.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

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

// ---- oriented (octahedral) bins -------------------------------------------------------

namespace nosp::spatial {

float OctahedralBinSpec::MaxNormalErrorRad() const noexcept {
    return normalRes == 0 ? 3.14159265f : 3.0f * 1.41421356f / float(normalRes);
}

void OctahedralEncodeUnit(const Vector3& dir, float& u, float& v) noexcept {
    const float l1 = std::fabs(dir.x) + std::fabs(dir.y) + std::fabs(dir.z);
    if (!std::isfinite(l1) || l1 <= 0.0f) {
        u = v = 0.5f;
        return;
    }
    float x = dir.x / l1, y = dir.y / l1;
    if (dir.z < 0.0f) {
        const float ox = x, oy = y;
        x = (1.0f - std::fabs(oy)) * (ox >= 0.0f ? 1.0f : -1.0f);
        y = (1.0f - std::fabs(ox)) * (oy >= 0.0f ? 1.0f : -1.0f);
    }
    u = std::clamp(x * 0.5f + 0.5f, 0.0f, 1.0f);
    v = std::clamp(y * 0.5f + 0.5f, 0.0f, 1.0f);
}

Vector3 OctahedralDecodeUnit(float u, float v) noexcept {
    float x = std::clamp(u, 0.0f, 1.0f) * 2.0f - 1.0f;
    float y = std::clamp(v, 0.0f, 1.0f) * 2.0f - 1.0f;
    const float z = 1.0f - std::fabs(x) - std::fabs(y);
    if (z < 0.0f) {
        const float ox = x, oy = y;
        x = (1.0f - std::fabs(oy)) * (ox >= 0.0f ? 1.0f : -1.0f);
        y = (1.0f - std::fabs(ox)) * (oy >= 0.0f ? 1.0f : -1.0f);
    }
    const float len = std::sqrt(x * x + y * y + z * z);
    if (!(len > 0.0f)) return Vector3{ 0.0f, 0.0f, 1.0f };
    return Vector3{ x / len, y / len, z / len };
}

void BoxExtentAlong(const BoundingBox& root, const Vector3& n, float& lo, float& hi) noexcept {
    lo = std::numeric_limits<float>::infinity();
    hi = -std::numeric_limits<float>::infinity();
    for (int i = 0; i < 8; ++i) {
        const float px = (i & 1) ? root.max.x : root.min.x;
        const float py = (i & 2) ? root.max.y : root.min.y;
        const float pz = (i & 4) ? root.max.z : root.min.z;
        const float h = n.x * px + n.y * py + n.z * pz;
        lo = std::min(lo, h);
        hi = std::max(hi, h);
    }
}

OrientedPlaneBin EncodeOrientedPlane(const SplitPlane& plane, const BoundingBox& root,
                                     const OctahedralBinSpec& spec) noexcept {
    const OrientedPlaneBin none{ kNoOrientedBin };
    if (!spec.Valid() || !std::isfinite(plane.d)) return none;
    const float len = std::sqrt(plane.normal.x * plane.normal.x + plane.normal.y * plane.normal.y +
                                plane.normal.z * plane.normal.z);
    if (!std::isfinite(len) || !(len > 0.0f)) return none;
    const Vector3 n{ plane.normal.x / len, plane.normal.y / len, plane.normal.z / len };
    float u = 0.5f, v = 0.5f;
    OctahedralEncodeUnit(n, u, v);
    const std::uint32_t res = spec.normalRes;
    const std::uint32_t cu = std::min<std::uint32_t>(res - 1, std::uint32_t(u * float(res)));
    const std::uint32_t cv = std::min<std::uint32_t>(res - 1, std::uint32_t(v * float(res)));
    // Bucket along the cell-centre normal (what Decode uses): the bucket grid is a
    // function of the id's normal cell alone.
    const Vector3 c = OctahedralDecodeUnit((float(cu) + 0.5f) / float(res), (float(cv) + 0.5f) / float(res));
    float lo = 0.0f, hi = 0.0f;
    BoxExtentAlong(root, c, lo, hi);
    const float extent = hi - lo;
    std::uint32_t bucket = 0;
    if (extent > 0.0f && std::isfinite(extent)) {
        const float t = std::clamp((plane.d / len - lo) / extent, 0.0f, 1.0f);
        bucket = std::min<std::uint32_t>(spec.offsetBuckets - 1u, std::uint32_t(t * float(spec.offsetBuckets)));
    }
    return OrientedPlaneBin{ (cv * res + cu) * spec.offsetBuckets + bucket };
}

SplitPlane DecodeOrientedBin(OrientedPlaneBin b, const BoundingBox& root, const OctahedralBinSpec& spec) noexcept {
    if (!IsValidOrientedBin(b, spec)) return SplitPlane{};
    const std::uint32_t res = spec.normalRes;
    const std::uint32_t bucket = b.id % spec.offsetBuckets;
    const std::uint32_t cell = b.id / spec.offsetBuckets;
    const std::uint32_t cu = cell % res, cv = cell / res;
    const Vector3 n = OctahedralDecodeUnit((float(cu) + 0.5f) / float(res), (float(cv) + 0.5f) / float(res));
    float lo = 0.0f, hi = 0.0f;
    BoxExtentAlong(root, n, lo, hi);
    const float d = lo + (float(bucket) + 0.5f) / float(spec.offsetBuckets) * (hi - lo);
    return SplitPlane::Oriented(n, d);
}

} // namespace nosp::spatial
