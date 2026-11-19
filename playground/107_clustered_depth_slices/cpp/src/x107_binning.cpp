// Idea 107: the clustered binning of one view. See x107_binning.hpp and plan_clustered_depth_slices.md section 3.5.

#include "x107_binning.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::x107 {

namespace {

constexpr double kPi = 3.14159265358979323846;

Vec3 Sub(const Vec3& a, const Vec3& b) noexcept { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
double Dot(const Vec3& a, const Vec3& b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
Vec3 Cross(const Vec3& a, const Vec3& b) noexcept {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
Vec3 Scale(const Vec3& a, double s) noexcept { return {a.x * s, a.y * s, a.z * s}; }
double Length(const Vec3& a) noexcept { return std::sqrt(Dot(a, a)); }

// The tile index range of [lo, hi] in normalised device coordinates, clipped to [0, tiles - 1]. Only called for a box that
// overlaps the screen, so the clip only trims the part of the box that lies off the screen.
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

void PrepareView(const Pose& pose, const Light* lights, std::size_t count, std::uint32_t tilesX, std::uint32_t tilesY,
                 double aspect, PreparedView& out) {
    out.zLo.clear();
    out.zHi.clear();
    out.tx0.clear();
    out.tx1.clear();
    out.ty0.clear();
    out.ty1.clear();

    Vec3 forward{}, right{}, up{};
    ViewFrame(pose, forward, right, up);
    const double tanY = std::tan(pose.fovyDeg * 0.5 * kPi / 180.0);
    const double tanX = tanY * aspect;  // tan(fovy / 2) horizontally, as the Python core's tan_half_x

    for (std::size_t i = 0; i < count; ++i) {
        const Vec3 rel = Sub(Vec3{lights[i].x, lights[i].y, lights[i].z}, pose.camera);
        const double x = Dot(rel, right);
        const double y = Dot(rel, up);
        const double z = Dot(rel, forward);
        const double r = lights[i].r;
        if (z + r <= 0.0) {
            continue;  // entirely behind the camera
        }

        const bool inside = (z - r) <= 1e-6;
        const double zc = std::max(z, 1e-6);
        const double loX = inside ? -1.0 : (x - r) / (zc * tanX);
        const double hiX = inside ? 1.0 : (x + r) / (zc * tanX);
        const double loY = inside ? -1.0 : (y - r) / (zc * tanY);
        const double hiY = inside ? 1.0 : (y + r) / (zc * tanY);
        if (hiX < -1.0 || loX > 1.0 || hiY < -1.0 || loY > 1.0) {
            continue;  // off the screen: skipped, not clamped into a border tile
        }

        int tx0 = 0, tx1 = 0, ty0 = 0, ty1 = 0;
        TileRange(loX, hiX, tilesX, tx0, tx1);
        TileRange(loY, hiY, tilesY, ty0, ty1);
        out.zLo.push_back(z - r);
        out.zHi.push_back(z + r);
        out.tx0.push_back(tx0);
        out.tx1.push_back(tx1);
        out.ty0.push_back(ty0);
        out.ty1.push_back(ty1);
    }
}

void Binner::Reserve(std::uint32_t slices, std::uint32_t tilesX, std::uint32_t tilesY, std::uint32_t capacity) {
    slices_ = slices;
    tilesX_ = tilesX;
    tilesY_ = tilesY;
    capacity_ = capacity;
    edges_.assign(static_cast<std::size_t>(slices) + 1, 0.0);
    counts_.assign(static_cast<std::size_t>(slices) * tilesX * tilesY, 0U);
}

std::uint64_t Binner::Run(const PreparedView& view, double zNear, double zFar, double gamma) {
    // The slice edges of this arm: z_k = zNear * (zFar / zNear) ** ((k / K) ** gamma).
    for (std::uint32_t k = 0; k <= slices_; ++k) {
        const double s = static_cast<double>(k) / static_cast<double>(slices_);
        edges_[k] = zNear * std::pow(zFar / zNear, std::pow(s, gamma));
    }

    std::fill(counts_.begin(), counts_.end(), 0U);
    std::uint64_t tests = 0;
    const auto* first = edges_.data();
    const auto* last = edges_.data() + edges_.size();
    const std::int64_t slices = static_cast<std::int64_t>(slices_);
    const std::size_t count = view.zLo.size();
    for (std::size_t i = 0; i < count; ++i) {
        // Slice k overlaps when edges[k] <= zHi and edges[k + 1] >= zLo: a binary search bounds the loop.
        const auto lb = static_cast<std::int64_t>(std::lower_bound(first, last, view.zLo[i]) - first);
        const auto ub = static_cast<std::int64_t>(std::upper_bound(first, last, view.zHi[i]) - first);
        const std::int64_t k0 = std::max<std::int64_t>(0, lb - 1);
        const std::int64_t k1 = std::min<std::int64_t>(slices - 1, ub - 1);
        for (std::int64_t k = k0; k <= k1; ++k) {
            for (int ty = view.ty0[i]; ty <= view.ty1[i]; ++ty) {
                for (int tx = view.tx0[i]; tx <= view.tx1[i]; ++tx) {
                    ++counts_[(static_cast<std::size_t>(k) * tilesY_ + static_cast<std::size_t>(ty)) * tilesX_ +
                              static_cast<std::size_t>(tx)];
                    ++tests;
                }
            }
        }
    }
    return tests;
}

void Binner::Summarise(BinCounts& out) const {
    std::uint64_t tests = 0;
    std::uint32_t empty = 0;
    std::uint32_t overfull = 0;
    std::uint32_t occupied = 0;
    for (const std::uint32_t c : counts_) {
        tests += c;
        if (c == 0U) {
            ++empty;
        } else {
            ++occupied;
        }
        if (c > capacity_) {
            ++overfull;
        }
    }
    out.tests = tests;
    out.empty = empty;
    out.overfull = overfull;
    out.occupied = occupied;
}

bool SelfCheck() {
    Pose pose;
    pose.camera = Vec3{0.0, 0.0, 0.0};
    pose.target = Vec3{0.0, 0.0, 1.0};
    pose.up = Vec3{0.0, 1.0, 0.0};
    pose.fovyDeg = 90.0;
    const Light light{0.0, 0.0, 1.5, 0.1};
    PreparedView view;
    PrepareView(pose, &light, 1, 2, 2, 1.0, view);
    Binner binner;
    binner.Reserve(1, 2, 2, 0);
    const std::uint64_t returned = binner.Run(view, 1.0, 2.0, 1.0);
    BinCounts counts{};
    binner.Summarise(counts);
    // capacity 0 makes every occupied cluster overfull: 4 tiles hold the light, so overfull 4 and empty 0.
    return returned == 4 && counts.tests == 4 && counts.empty == 0 && counts.overfull == 4 && counts.occupied == 4;
}

} // namespace nosp::x107
