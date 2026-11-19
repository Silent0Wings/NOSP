#include "nosp/spatial/CpuHiZ.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace nosp::spatial {

namespace {

constexpr float kInf = std::numeric_limits<float>::infinity();

/// Footprint padding in pixels: a pixel centre this close to the projected
/// rect edge still counts as covered, so rounding never drops a centre.
constexpr double kFootprintPadPx = 1e-3;

[[nodiscard]] double Dot(const Vector3& a, const Vector3& b) noexcept {
    return static_cast<double>(a.x) * b.x + static_cast<double>(a.y) * b.y +
           static_cast<double>(a.z) * b.z;
}

[[nodiscard]] std::uint32_t SideOfLevel(std::uint32_t resolution, std::uint32_t level) noexcept {
    return (resolution + (1u << level) - 1u) >> level;
}

} // namespace

std::uint32_t CpuHiZ::LevelCount(std::uint32_t resolution) noexcept {
    if (resolution == 0) return 0;
    std::uint32_t levels = 1;
    while (SideOfLevel(resolution, levels - 1) > 1 && levels < kMaxLevels) ++levels;
    return levels;
}

std::size_t CpuHiZ::RequiredFloats(std::uint32_t resolution) noexcept {
    std::size_t total = 0;
    const std::uint32_t levels = LevelCount(resolution);
    for (std::uint32_t k = 0; k < levels; ++k) {
        const std::size_t side = SideOfLevel(resolution, k);
        total += side * side;
    }
    return total;
}

bool CpuHiZ::Build(std::span<const float> depth, const ViewFrame& frame, const HiZGrid& grid,
                   std::span<float> levels) noexcept {
    ready_ = false;
    levelCount_ = 0;
    const std::uint32_t r = grid.resolution;
    if (!frame.valid || r == 0 || SideOfLevel(r, kMaxLevels - 1) > 1) return false;
    const std::size_t pixels = static_cast<std::size_t>(r) * r;
    if (depth.size() < pixels || levels.size() < RequiredFloats(r)) return false;

    levelCount_ = LevelCount(r);
    std::size_t at = 0;
    for (std::uint32_t k = 0; k < levelCount_; ++k) {
        offset_[k] = at;
        side_[k] = SideOfLevel(r, k);
        at += static_cast<std::size_t>(side_[k]) * side_[k];
    }

    for (std::size_t i = 0; i < pixels; ++i) {
        const float d = depth[i];
        levels[i] = std::isnan(d) ? kInf : d;
    }
    for (std::uint32_t k = 1; k < levelCount_; ++k) {
        const std::uint32_t src = side_[k - 1];
        const std::uint32_t dst = side_[k];
        const float* in = levels.data() + offset_[k - 1];
        float* out = levels.data() + offset_[k];
        for (std::uint32_t y = 0; y < dst; ++y) {
            for (std::uint32_t x = 0; x < dst; ++x) {
                float m = -kInf;
                for (std::uint32_t dy = 0; dy < 2; ++dy) {
                    const std::uint32_t sy = 2 * y + dy;
                    if (sy >= src) continue;
                    for (std::uint32_t dx = 0; dx < 2; ++dx) {
                        const std::uint32_t sx = 2 * x + dx;
                        if (sx >= src) continue;
                        m = std::max(m, in[static_cast<std::size_t>(sy) * src + sx]);
                    }
                }
                out[static_cast<std::size_t>(y) * dst + x] = m;
            }
        }
    }

    levels_ = levels;
    frame_ = frame;
    grid_ = grid;
    ready_ = true;
    return true;
}

float CpuHiZ::Texel(std::uint32_t level, std::uint32_t x, std::uint32_t y) const noexcept {
    if (!ready_ || level >= levelCount_) return kInf;
    const std::uint32_t side = side_[level];
    x = std::min(x, side - 1);
    y = std::min(y, side - 1);
    return levels_[offset_[level] + static_cast<std::size_t>(y) * side + x];
}

CpuHiZ::Footprint CpuHiZ::Project(const BoundingBox& box) const noexcept {
    Footprint fp;
    const double r = static_cast<double>(grid_.resolution);
    double uMin = std::numeric_limits<double>::infinity();
    double uMax = -uMin;
    double vMin = uMin;
    double vMax = -uMin;
    double zMin = uMin;
    for (int c = 0; c < 8; ++c) {
        const Vector3 corner{ (c & 1) ? box.max.x : box.min.x, (c & 2) ? box.max.y : box.min.y,
                              (c & 4) ? box.max.z : box.min.z };
        const Vector3 v{ corner.x - frame_.eye.x, corner.y - frame_.eye.y, corner.z - frame_.eye.z };
        const double z = Dot(v, frame_.forward);
        // Negated so NaN lands here too: unknown means "may be visible".
        if (!(z > 0.0)) {
            fp.behindEye = true;
            return fp;
        }
        const double sx = Dot(v, frame_.right) / (z * frame_.tanHalfH);
        const double sy = Dot(v, frame_.up) / (z * frame_.tanHalfV);
        const double u = (sx + 1.0) * 0.5 * r - 0.5;
        const double vRow = grid_.rowZeroIsTop ? (1.0 - sy) * 0.5 * r - 0.5 : (sy + 1.0) * 0.5 * r - 0.5;
        uMin = std::min(uMin, u);
        uMax = std::max(uMax, u);
        vMin = std::min(vMin, vRow);
        vMax = std::max(vMax, vRow);
        zMin = std::min(zMin, z);
    }
    const double lastPixel = r - 1.0;
    const double x0 = std::max(0.0, std::ceil(uMin - kFootprintPadPx));
    const double x1 = std::min(lastPixel, std::floor(uMax + kFootprintPadPx));
    const double y0 = std::max(0.0, std::ceil(vMin - kFootprintPadPx));
    const double y1 = std::min(lastPixel, std::floor(vMax + kFootprintPadPx));
    if (!(x0 <= x1) || !(y0 <= y1)) {
        fp.empty = true;
        return fp;
    }
    fp.x0 = static_cast<std::uint32_t>(x0);
    fp.x1 = static_cast<std::uint32_t>(x1);
    fp.y0 = static_cast<std::uint32_t>(y0);
    fp.y1 = static_cast<std::uint32_t>(y1);
    fp.nearDepth = static_cast<float>(zMin);
    return fp;
}

bool CpuHiZ::Decide(const Footprint& fp, std::uint32_t level, HiZProbe* probe) const noexcept {
    const std::uint32_t tx0 = fp.x0 >> level, tx1 = fp.x1 >> level;
    const std::uint32_t ty0 = fp.y0 >> level, ty1 = fp.y1 >> level;
    const std::uint32_t side = side_[level];
    const float* base = levels_.data() + offset_[level];
    float occluder = -kInf;
    for (std::uint32_t y = ty0; y <= ty1; ++y) {
        for (std::uint32_t x = tx0; x <= tx1; ++x) {
            occluder = std::max(occluder, base[static_cast<std::size_t>(y) * side + x]);
        }
    }
    if (probe != nullptr) {
        probe->level = level;
        probe->texelsRead = (tx1 - tx0 + 1) * (ty1 - ty0 + 1);
        probe->boxNearDepth = fp.nearDepth;
        probe->occluderDepth = occluder;
    }
    // Hidden only when every covered centre already holds a strictly nearer
    // pass-1 surface (with relative slack). +inf (uncovered) never hides.
    const bool hidden = std::isfinite(occluder) &&
                        fp.nearDepth > occluder * (1.0f + kRelativeDepthSlack);
    return !hidden;
}

bool CpuHiZ::MayBeVisible(const BoundingBox& box, HiZProbe* probe) const noexcept {
    if (!ready_) return true;
    const Footprint fp = Project(box);
    if (fp.behindEye) return true;
    if (fp.empty) return false;
    const std::uint32_t extent = std::max(fp.x1 - fp.x0, fp.y1 - fp.y0);
    // Smallest level at which the footprint spans at most 3 texels per axis.
    std::uint32_t level = 0;
    while ((extent >> level) > 1u && level + 1 < levelCount_) ++level;
    return Decide(fp, level, probe);
}

bool CpuHiZ::MayBeVisibleExact(const BoundingBox& box, HiZProbe* probe) const noexcept {
    if (!ready_) return true;
    const Footprint fp = Project(box);
    if (fp.behindEye) return true;
    if (fp.empty) return false;
    return Decide(fp, 0, probe);
}

} // namespace nosp::spatial
