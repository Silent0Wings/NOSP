// Idea 102: vertex-clustering decimation of one triangle group. Declarations and the contract: x102_decimate.hpp.
// Plan: .ignore/implementation/plan_occlusion_node_lod.md, section 3.

#include "x102_decimate.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::x102 {

namespace {

constexpr int kCellBits = 20;                                  // cell index per axis, 0 .. 2^20 - 1
constexpr std::uint64_t kMaxCell = (std::uint64_t{ 1 } << kCellBits) - 1;
constexpr int kSearchSteps = 48;                               // bisection steps on log(cell size); fixed for determinism

/// Cell index along one axis: floor((v - origin) * inv), clamped to the grid.
std::uint64_t AxisCell(double v, double origin, double inv) noexcept {
    double c = std::floor((v - origin) * inv);
    if (c < 0.0) c = 0.0;
    if (c > static_cast<double>(kMaxCell)) c = static_cast<double>(kMaxCell);
    return static_cast<std::uint64_t>(c);
}

/// One 60-bit key per vertex cell: x, y and z cell indices packed side by side.
std::uint64_t CellKey(Vector3 p, Vector3 origin, double inv) noexcept {
    return AxisCell(p.x, origin.x, inv) | (AxisCell(p.y, origin.y, inv) << kCellBits) |
           (AxisCell(p.z, origin.z, inv) << (2 * kCellBits));
}

} // namespace

std::size_t ClusteredTriangleCount(std::span<const spatial::Triangle> tris, Vector3 origin, double cellSize) {
    const double inv = 1.0 / cellSize;
    std::size_t count = 0;
    for (const spatial::Triangle& t : tris) {
        const std::uint64_t a = CellKey(t.v0, origin, inv);
        const std::uint64_t b = CellKey(t.v1, origin, inv);
        const std::uint64_t c = CellKey(t.v2, origin, inv);
        if (a != b && b != c && a != c) ++count;
    }
    return count;
}

void DecimateGroup(std::span<const spatial::Triangle> tris, std::size_t targetTriangles, std::vector<spatial::Triangle>& out) {
    out.clear();
    if (tris.empty()) return;
    if (targetTriangles >= tris.size()) {
        out.assign(tris.begin(), tris.end());
        return;
    }
    if (targetTriangles == 0) targetTriangles = 1;

    // The group's box in double.
    double lo[3] = { 1.0e300, 1.0e300, 1.0e300 };
    double hi[3] = { -1.0e300, -1.0e300, -1.0e300 };
    for (const spatial::Triangle& t : tris) {
        const Vector3 p[3] = { t.v0, t.v1, t.v2 };
        for (const Vector3& v : p) {
            const double c[3] = { v.x, v.y, v.z };
            for (int k = 0; k < 3; ++k) {
                lo[k] = std::min(lo[k], c[k]);
                hi[k] = std::max(hi[k], c[k]);
            }
        }
    }
    double extent = 0.0;
    for (int k = 0; k < 3; ++k) extent = std::max(extent, hi[k] - lo[k]);
    if (!(extent > 0.0)) {
        out.assign(tris.begin(), tris.end()); // a zero-size group cannot be clustered
        return;
    }
    const Vector3 origin{ static_cast<float>(lo[0]), static_cast<float>(lo[1]), static_cast<float>(lo[2]) };

    // Bisection in log space: a larger cell gives fewer triangles. Keep the cell size whose count is nearest the target.
    double a = std::log(extent / static_cast<double>(kMaxCell));
    double b = std::log(2.0 * extent);
    double bestCell = std::exp(b);
    std::size_t bestDiff = tris.size();
    for (int step = 0; step < kSearchSteps; ++step) {
        const double mid = 0.5 * (a + b);
        const double cell = std::exp(mid);
        const std::size_t count = ClusteredTriangleCount(tris, origin, cell);
        const std::size_t diff = count > targetTriangles ? count - targetTriangles : targetTriangles - count;
        if (diff < bestDiff) {
            bestDiff = diff;
            bestCell = cell;
        }
        if (count > targetTriangles) {
            a = mid;
        } else {
            b = mid;
        }
    }

    // Representatives: the average of the vertices of each occupied cell.
    const double inv = 1.0 / bestCell;
    std::vector<std::uint64_t> keys;
    keys.reserve(tris.size() * 3);
    for (const spatial::Triangle& t : tris) {
        keys.push_back(CellKey(t.v0, origin, inv));
        keys.push_back(CellKey(t.v1, origin, inv));
        keys.push_back(CellKey(t.v2, origin, inv));
    }
    std::vector<std::uint64_t> unique = keys;
    std::sort(unique.begin(), unique.end());
    unique.erase(std::unique(unique.begin(), unique.end()), unique.end());

    std::vector<double> sum(unique.size() * 3, 0.0);
    std::vector<double> count(unique.size(), 0.0);
    std::vector<std::uint32_t> index(keys.size(), 0);
    for (std::size_t i = 0; i < keys.size(); ++i) {
        const auto u = static_cast<std::size_t>(std::lower_bound(unique.begin(), unique.end(), keys[i]) - unique.begin());
        index[i] = static_cast<std::uint32_t>(u);
        const Vector3 p = i % 3 == 0 ? tris[i / 3].v0 : (i % 3 == 1 ? tris[i / 3].v1 : tris[i / 3].v2);
        sum[3 * u + 0] += p.x;
        sum[3 * u + 1] += p.y;
        sum[3 * u + 2] += p.z;
        count[u] += 1.0;
    }
    const auto rep = [&](std::uint32_t u) {
        return Vector3{ static_cast<float>(sum[3 * u + 0] / count[u]), static_cast<float>(sum[3 * u + 1] / count[u]),
                        static_cast<float>(sum[3 * u + 2] / count[u]) };
    };

    for (std::size_t t = 0; t < tris.size(); ++t) {
        const std::uint32_t i0 = index[3 * t + 0];
        const std::uint32_t i1 = index[3 * t + 1];
        const std::uint32_t i2 = index[3 * t + 2];
        if (i0 == i1 || i1 == i2 || i0 == i2) continue; // collapsed
        out.push_back(spatial::Triangle{ rep(i0), rep(i1), rep(i2) });
    }
    if (out.empty()) out.assign(tris.begin(), tris.end()); // never hand back an empty level
}

} // namespace nosp::x102
