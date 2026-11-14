// Idea 124: vertex-clustering decimation on the whole mesh. Declarations and the contract: x124_decimate.hpp.
// Plan: .ignore/implementation/plan_occlusion_visible_part_lod.md, section 3.

#include "x124_decimate.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <stdexcept>
#include <vector>

namespace nosp::x124 {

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

/// The box of \p all in double: lo and hi per axis.
void Bounds(std::span<const spatial::Triangle> all, double lo[3], double hi[3]) noexcept {
    for (int k = 0; k < 3; ++k) {
        lo[k] = 1.0e300;
        hi[k] = -1.0e300;
    }
    for (const spatial::Triangle& t : all) {
        const Vector3 p[3] = { t.v0, t.v1, t.v2 };
        for (const Vector3& v : p) {
            const double c[3] = { v.x, v.y, v.z };
            for (int k = 0; k < 3; ++k) {
                lo[k] = std::min(lo[k], c[k]);
                hi[k] = std::max(hi[k], c[k]);
            }
        }
    }
}

/// The representative of the occupied cell \p key of \p grid.
Vector3 RepOfKey(const ClusterGrid& grid, std::uint64_t key) {
    const auto it = std::lower_bound(grid.keys.begin(), grid.keys.end(), key);
    if (it == grid.keys.end() || *it != key) throw std::runtime_error("a vertex cell is not in the cluster grid");
    return grid.reps[static_cast<std::size_t>(it - grid.keys.begin())];
}

} // namespace

Vector3 MeshOrigin(std::span<const spatial::Triangle> all) {
    if (all.empty()) return Vector3{ 0.0f, 0.0f, 0.0f };
    double lo[3];
    double hi[3];
    Bounds(all, lo, hi);
    return Vector3{ static_cast<float>(lo[0]), static_cast<float>(lo[1]), static_cast<float>(lo[2]) };
}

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

void BuildClusterGrid(std::span<const spatial::Triangle> all, Vector3 origin, double cellSize, ClusterGrid& grid) {
    grid = ClusterGrid{};
    grid.origin = origin;
    grid.cellSize = cellSize;
    if (!(cellSize > 0.0)) {
        grid.cellSize = 0.0; // no clustering: ClusterGroup copies its input
        return;
    }
    const double inv = 1.0 / cellSize;

    // The occupied cells of every mesh vertex, sorted and unique.
    std::vector<std::uint64_t> keys;
    keys.reserve(all.size() * 3);
    for (const spatial::Triangle& t : all) {
        keys.push_back(CellKey(t.v0, origin, inv));
        keys.push_back(CellKey(t.v1, origin, inv));
        keys.push_back(CellKey(t.v2, origin, inv));
    }
    std::sort(keys.begin(), keys.end());
    keys.erase(std::unique(keys.begin(), keys.end()), keys.end());
    grid.keys = keys;

    // The representative of each cell: the mean of every mesh vertex in it, over the whole mesh.
    std::vector<double> sum(grid.keys.size() * 3, 0.0);
    std::vector<double> count(grid.keys.size(), 0.0);
    const auto add = [&](Vector3 p) {
        const std::uint64_t key = CellKey(p, origin, inv);
        const auto u = static_cast<std::size_t>(std::lower_bound(grid.keys.begin(), grid.keys.end(), key) - grid.keys.begin());
        sum[3 * u + 0] += p.x;
        sum[3 * u + 1] += p.y;
        sum[3 * u + 2] += p.z;
        count[u] += 1.0;
    };
    for (const spatial::Triangle& t : all) {
        add(t.v0);
        add(t.v1);
        add(t.v2);
    }
    grid.reps.resize(grid.keys.size());
    for (std::size_t u = 0; u < grid.keys.size(); ++u) {
        grid.reps[u] = Vector3{ static_cast<float>(sum[3 * u + 0] / count[u]), static_cast<float>(sum[3 * u + 1] / count[u]),
                                static_cast<float>(sum[3 * u + 2] / count[u]) };
    }
}

void ChooseClusterGrid(std::span<const spatial::Triangle> all, std::size_t targetTriangles, ClusterGrid& grid) {
    if (targetTriangles == 0) targetTriangles = 1;
    double lo[3];
    double hi[3];
    Bounds(all, lo, hi);
    double extent = 0.0;
    for (int k = 0; k < 3; ++k) extent = std::max(extent, hi[k] - lo[k]);
    const Vector3 origin = MeshOrigin(all);
    if (all.empty() || !(extent > 0.0)) {
        BuildClusterGrid(all, origin, 0.0, grid); // a mesh with no extent cannot be clustered
        return;
    }

    // Bisection in log space over the whole mesh: a larger cell gives fewer triangles. Keep the cell size whose count is
    // nearest the target.
    double a = std::log(extent / static_cast<double>(kMaxCell));
    double b = std::log(2.0 * extent);
    double bestCell = std::exp(b);
    std::size_t bestDiff = std::numeric_limits<std::size_t>::max();
    for (int step = 0; step < kSearchSteps; ++step) {
        const double mid = 0.5 * (a + b);
        const double cell = std::exp(mid);
        const std::size_t count = ClusteredTriangleCount(all, origin, cell);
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
    BuildClusterGrid(all, origin, bestCell, grid);
}

Vector3 ClusterVertex(const ClusterGrid& grid, Vector3 p) {
    if (!(grid.cellSize > 0.0)) return p;
    return RepOfKey(grid, CellKey(p, grid.origin, 1.0 / grid.cellSize));
}

void ClusterGroup(std::span<const spatial::Triangle> tris, const ClusterGrid& grid, std::vector<spatial::Triangle>& out) {
    out.clear();
    if (!(grid.cellSize > 0.0)) {
        out.assign(tris.begin(), tris.end());
        return;
    }
    const double inv = 1.0 / grid.cellSize;
    out.reserve(tris.size());
    for (const spatial::Triangle& t : tris) {
        const std::uint64_t k0 = CellKey(t.v0, grid.origin, inv);
        const std::uint64_t k1 = CellKey(t.v1, grid.origin, inv);
        const std::uint64_t k2 = CellKey(t.v2, grid.origin, inv);
        if (k0 == k1 || k1 == k2 || k0 == k2) continue; // collapsed
        out.push_back(spatial::Triangle{ RepOfKey(grid, k0), RepOfKey(grid, k1), RepOfKey(grid, k2) });
    }
}

} // namespace nosp::x124
