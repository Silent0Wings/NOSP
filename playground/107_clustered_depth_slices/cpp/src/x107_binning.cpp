// Idea 107: the clustered binning of one view. See x107_binning.hpp and plan_clustered_depth_slices.md section 3.5.

#include "x107_binning.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::x107 {

namespace {

Vec3 Sub(const Vec3& a, const Vec3& b) noexcept { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
double Dot(const Vec3& a, const Vec3& b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
Vec3 Cross(const Vec3& a, const Vec3& b) noexcept {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
Vec3 Scale(const Vec3& a, double s) noexcept { return {a.x * s, a.y * s, a.z * s}; }
double Length(const Vec3& a) noexcept { return std::sqrt(Dot(a, a)); }

// The tile index range of [lo, hi] in normalised device coordinates, clipped to [0, tiles - 1].
void TileRange(double lo, double hi, std::uint32_t tiles, int& first, int& last) noexcept {
    const double scale = 0.5 * static_cast<double>(tiles);
    const double maxIndex = static_cast<double>(tiles) - 1.0;
    first = static_cast<int>(std::clamp(std::floor((lo + 1.0) * scale), 0.0, maxIndex));
    last = static_cast<int>(std::clamp(std::floor((hi + 1.0) * scale), 0.0, maxIndex));
}

} // namespace

void ViewFrame(const Pose& pose, Vec3& forward, Vec3& right, Vec3& up) {
    const Vec3 f = Sub(pose.target, pose.camera);
    forward = Scale(f, 1.0 / Length(f));
    Vec3 r = Cross(forward, pose.up);
    if (Length(r) < 1e-9) {
        r = Cross(forward, Vec3{1.0, 0.0, 0.0});
    }
    right = Scale(r, 1.0 / Length(r));
    up = Cross(right, forward);
}

void Binner::Reserve(std::size_t maxLights, std::uint32_t slices, std::uint32_t tilesX, std::uint32_t tilesY,
                     std::uint32_t capacity) {
    slices_ = slices;
    tilesX_ = tilesX;
    tilesY_ = tilesY;
    capacity_ = capacity;
    edges_.assign(static_cast<std::size_t>(slices) + 1, 0.0);
    viewLights_.assign(maxLights * 4, 0.0);
    counts_.assign(static_cast<std::size_t>(slices) * tilesX * tilesY, 0U);
}

void Binner::Run(const Pose& pose, const Light* lights, std::size_t count, double near, double far, double gamma,
                 double aspect, BinCounts& out) {
    // The slice edges: z_k = near * (far / near) ** ((k / K) ** gamma).
    for (std::uint32_t k = 0; k <= slices_; ++k) {
        const double s = static_cast<double>(k) / static_cast<double>(slices_);
        edges_[k] = near * std::pow(far / near, std::pow(s, gamma));
    }

    // The view transform of every light: x, y across the view, z along it.
    Vec3 forward{}, right{}, up{};
    ViewFrame(pose, forward, right, up);
    for (std::size_t i = 0; i < count; ++i) {
        const Vec3 rel = Sub(Vec3{lights[i].x, lights[i].y, lights[i].z}, pose.camera);
        viewLights_[4 * i + 0] = Dot(rel, right);
        viewLights_[4 * i + 1] = Dot(rel, up);
        viewLights_[4 * i + 2] = Dot(rel, forward);
        viewLights_[4 * i + 3] = lights[i].r;
    }

    const double tanY = std::tan(pose.fovyDeg * 0.5 * 3.14159265358979323846 / 180.0);
    const double tanX = tanY * aspect;  // tan(fovy / 2) horizontally, as the Python core's tan_half_x

    std::fill(counts_.begin(), counts_.end(), 0U);
    std::uint64_t tests = 0;
    for (std::size_t i = 0; i < count; ++i) {
        const double x = viewLights_[4 * i + 0];
        const double y = viewLights_[4 * i + 1];
        const double z = viewLights_[4 * i + 2];
        const double r = viewLights_[4 * i + 3];
        const bool inside = (z - r) <= 1e-6;
        const double zc = std::max(z, 1e-6);
        const double loX = inside ? -1.0 : (x - r) / (zc * tanX);
        const double hiX = inside ? 1.0 : (x + r) / (zc * tanX);
        const double loY = inside ? -1.0 : (y - r) / (zc * tanY);
        const double hiY = inside ? 1.0 : (y + r) / (zc * tanY);
        int tx0 = 0, tx1 = 0, ty0 = 0, ty1 = 0;
        TileRange(loX, hiX, tilesX_, tx0, tx1);
        TileRange(loY, hiY, tilesY_, ty0, ty1);
        for (std::uint32_t k = 0; k < slices_; ++k) {
            if (!((z + r) >= edges_[k] && (z - r) <= edges_[k + 1])) {
                continue;
            }
            for (int ty = ty0; ty <= ty1; ++ty) {
                for (int tx = tx0; tx <= tx1; ++tx) {
                    ++counts_[(static_cast<std::size_t>(k) * tilesY_ + static_cast<std::size_t>(ty)) * tilesX_ +
                              static_cast<std::size_t>(tx)];
                    ++tests;
                }
            }
        }
    }

    std::uint32_t empty = 0;
    std::uint32_t overfull = 0;
    for (const std::uint32_t c : counts_) {
        if (c == 0U) {
            ++empty;
        }
        if (c > capacity_) {
            ++overfull;
        }
    }
    out.tests = tests;
    out.empty = empty;
    out.overfull = overfull;
}

bool SelfCheck() {
    Binner binner;
    binner.Reserve(1, 1, 2, 2, 0);
    Pose pose;
    pose.camera = Vec3{0.0, 0.0, 0.0};
    pose.target = Vec3{0.0, 0.0, 1.0};
    pose.up = Vec3{0.0, 1.0, 0.0};
    pose.fovyDeg = 90.0;
    const Light light{0.0, 0.0, 1.5, 0.1};
    BinCounts counts{};
    binner.Run(pose, &light, 1, 1.0, 2.0, 1.0, 1.0, counts);
    // capacity 0 makes every occupied cluster overfull: 4 tiles hold the light, so overfull 4 and empty 0.
    return counts.tests == 4 && counts.empty == 0 && counts.overfull == 4;
}

} // namespace nosp::x107
