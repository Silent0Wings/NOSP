// Counted 3-D DDA over a uniform grid: the definitions behind
// include/nosp/spatial/GridDdaTraversal.hpp (plan_per_view_structure_selection.md
// Stage 1 Item 2, Stage 2 Item 3). The header is the contract; its counting
// rules are implemented in TraverseCountedGrid below.
//
// Fairness: the bounds test and every triangle test call the SAME
// detail::SlabTestInv / detail::TriIntersect the tree kernel uses.
//
// Cell-size parity: DefaultGridCellSize transcribes the cell-size arithmetic of
// UniformGridIndex::Build (src/spatial/UniformGridIndex.cpp, the block computing
// extentSum / min0 / max0 / sceneRadius / minCellSize). It differs only in not
// allocating: the SanitizeForPlacement step is replayed inline, so the result
// is bit-equal to BackendGridCellSize (a test gate).

#include "nosp/spatial/GridDdaTraversal.hpp"

#include "nosp/render/ScaleAwareEpsilons.hpp"
#include "nosp/spatial/PlacementBoxes.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <utility>
#include <vector>

namespace nosp::spatial {

namespace {

/// A degenerate (zero-extent) axis is padded to a cell edge of at least this.
constexpr float kMinDegenerateEdge = 1.0e-6f;

[[nodiscard]] float Comp(const Vector3& v, int axis) noexcept {
    return (axis == 0) ? v.x : ((axis == 1) ? v.y : v.z);
}

/// Normalised per-axis interval of a box (inverted boxes are swapped).
[[nodiscard]] float LoOf(const BoundingBox& b, int axis) noexcept {
    return std::min(Comp(b.min, axis), Comp(b.max, axis));
}

[[nodiscard]] float HiOf(const BoundingBox& b, int axis) noexcept {
    return std::max(Comp(b.min, axis), Comp(b.max, axis));
}

/// Cell index of coordinate \p v along one axis, clamped into [0, dims). The
/// membership lists and the DDA start cell both use this function, so they
/// agree on every boundary.
[[nodiscard]] std::uint32_t CellCoord(float v, float origin, float edge,
                                      std::uint32_t dims) noexcept {
    const float f = std::floor((v - origin) / edge);
    if (!(f > 0.0f)) return 0u; // also catches NaN
    if (f >= static_cast<float>(dims - 1u)) return dims - 1u;
    return static_cast<std::uint32_t>(f);
}

/// Relative membership pad (see RangeOf).
constexpr float kMembershipPad = 1.0e-4f;

/// Inclusive cell range a box overlaps, per axis.
struct CellRange {
    std::uint32_t lo[3];
    std::uint32_t hi[3];
};

[[nodiscard]] CellRange RangeOf(const BoundingBox& b, const CountedGrid& grid) noexcept {
    CellRange r{};
    for (int a = 0; a < 3; ++a) {
        const std::size_t ax = static_cast<std::size_t>(a);
        const float origin = Comp(grid.bounds.min, a);
        const float edge = Comp(grid.cell, a);
        const std::uint32_t dims = grid.dims[ax];
        // Membership is padded by kMembershipPad * edge so it is a SUPERSET of
        // every cell the DDA can attribute the box to: membership uses floor()
        // while stepping uses `lowB + k * edge`, and the two can disagree by an
        // ulp at a cell face. A box missing from a cell the ray walks through
        // would be a silent miss; an extra entry only costs one tri test.
        const float pad = kMembershipPad * edge;
        r.lo[a] = CellCoord(LoOf(b, a) - pad, origin, edge, dims);
        r.hi[a] = CellCoord(HiOf(b, a) + pad, origin, edge, dims);
    }
    return r;
}

} // namespace

// ---------------------------------------------------------------------------
// GridScratch
// ---------------------------------------------------------------------------

void GridScratch::Reserve(const CountedGrid& grid) {
    mailbox.assign(static_cast<std::size_t>(grid.primCount), 0u);
    rayStamp = 0u;
}

bool GridScratch::IsReservedFor(const CountedGrid& grid) const noexcept {
    return mailbox.size() >= static_cast<std::size_t>(grid.primCount);
}

// ---------------------------------------------------------------------------
// Cell sizes
// ---------------------------------------------------------------------------

float DefaultGridCellSize(std::span<const BoundingBox> objectBoxes) noexcept {
    if (objectBoxes.empty()) return 0.0f;

    // SanitizeForPlacement (PlacementBoxes.hpp), replayed without allocation:
    // the centre of the placeable boxes' bounds stands in for every unplaceable
    // box (the origin when there are none).
    bool any = false;
    const float big = 3.0e38f;
    BoundingBox bounds{ { big, big, big }, { -big, -big, -big } };
    for (const BoundingBox& b : objectBoxes) {
        if (!detail::IsPlaceable(b)) continue;
        any = true;
        bounds.min.x = std::fmin(bounds.min.x, std::fmin(b.min.x, b.max.x));
        bounds.min.y = std::fmin(bounds.min.y, std::fmin(b.min.y, b.max.y));
        bounds.min.z = std::fmin(bounds.min.z, std::fmin(b.min.z, b.max.z));
        bounds.max.x = std::fmax(bounds.max.x, std::fmax(b.min.x, b.max.x));
        bounds.max.y = std::fmax(bounds.max.y, std::fmax(b.min.y, b.max.y));
        bounds.max.z = std::fmax(bounds.max.z, std::fmax(b.min.z, b.max.z));
    }
    const Vector3 centre = any ? Vector3{ 0.5f * (bounds.min.x + bounds.max.x),
                                          0.5f * (bounds.min.y + bounds.max.y),
                                          0.5f * (bounds.min.z + bounds.max.z) }
                               : Vector3{ 0.0f, 0.0f, 0.0f };

    // UniformGridIndex::Build: mean largest-axis extent over the sanitized
    // boxes (divided by the object count), then the scene-radius minimum.
    double extentSum = 0.0;
    float min0[3] = { 1.0e30f, 1.0e30f, 1.0e30f };
    float max0[3] = { -1.0e30f, -1.0e30f, -1.0e30f };
    for (const BoundingBox& raw : objectBoxes) {
        const BoundingBox b = detail::IsPlaceable(raw) ? raw : BoundingBox{ centre, centre };
        const float e0 = std::fabs(b.max.x - b.min.x);
        const float e1 = std::fabs(b.max.y - b.min.y);
        const float e2 = std::fabs(b.max.z - b.min.z);
        extentSum += static_cast<double>(std::max(e0, std::max(e1, e2)));
        min0[0] = std::min(min0[0], b.min.x); max0[0] = std::max(max0[0], b.max.x);
        min0[1] = std::min(min0[1], b.min.y); max0[1] = std::max(max0[1], b.max.y);
        min0[2] = std::min(min0[2], b.min.z); max0[2] = std::max(max0[2], b.max.z);
    }
    float cellSize = static_cast<float>(extentSum / static_cast<double>(objectBoxes.size()));
    float sceneRadius = 0.0f;
    for (int d = 0; d < 3; ++d) {
        const float half = 0.5f * std::max(max0[d] - min0[d], 0.0f);
        sceneRadius += half * half;
    }
    const float minCellSize =
        nosp::render::MakeScaleAwareEpsilons(std::sqrt(sceneRadius)).degenerateBoxExtent;
    if (!(cellSize > minCellSize)) {
        cellSize = minCellSize;
    }
    return cellSize;
}

float CbrtGridCellSize(std::span<const BoundingBox> objectBoxes) noexcept {
    if (objectBoxes.empty()) return 0.0f;

    const float inf = std::numeric_limits<float>::infinity();
    float lo[3] = { inf, inf, inf };
    float hi[3] = { -inf, -inf, -inf };
    bool any = false;
    for (const BoundingBox& b : objectBoxes) {
        if (!detail::IsPlaceable(b)) continue;
        any = true;
        for (int a = 0; a < 3; ++a) {
            const std::size_t ax = static_cast<std::size_t>(a);
            lo[ax] = std::min(lo[ax], LoOf(b, a));
            hi[ax] = std::max(hi[ax], HiOf(b, a));
        }
    }
    if (!any) return 0.0f;

    // Only non-degenerate axes carry volume: 3 axes -> cbrt(V / n),
    // 2 axes -> sqrt(A / n), 1 axis -> extent / n, none -> 0.
    double product = 1.0;
    double liveExtent = 0.0;
    int live = 0;
    for (std::size_t a = 0; a < 3; ++a) {
        const double e = static_cast<double>(hi[a]) - static_cast<double>(lo[a]);
        if (e > 0.0) {
            product *= e;
            liveExtent = e;
            ++live;
        }
    }
    const double n = static_cast<double>(objectBoxes.size());
    double edge = 0.0;
    switch (live) {
        case 3: edge = std::cbrt(product / n); break;
        case 2: edge = std::sqrt(product / n); break;
        case 1: edge = liveExtent / n; break;
        default: return 0.0f;
    }
    return static_cast<float>(edge);
}

// ---------------------------------------------------------------------------
// Build
// ---------------------------------------------------------------------------

ExportResult BuildCountedGrid(std::span<const BoundingBox> objectBoxes, float cellSize,
                              CountedGrid& out, std::uint32_t maxCellsPerAxis) {
    ExportResult result;
    result.status = ExportStatus::Uncounted;

    if (objectBoxes.empty()) {
        result.reason = "BuildCountedGrid: empty object set";
        return result;
    }
    if (!std::isfinite(cellSize) || !(cellSize > 0.0f)) {
        result.reason = "BuildCountedGrid: cell size must be finite and > 0";
        return result;
    }
    if (objectBoxes.size() > static_cast<std::size_t>(std::numeric_limits<std::uint32_t>::max())) {
        result.reason = "BuildCountedGrid: object count exceeds 32-bit ids";
        return result;
    }

    const float inf = std::numeric_limits<float>::infinity();
    float lo[3] = { inf, inf, inf };
    float hi[3] = { -inf, -inf, -inf };
    for (const BoundingBox& b : objectBoxes) {
        if (!detail::IsPlaceable(b)) {
            result.reason = "BuildCountedGrid: non-finite object box";
            return result;
        }
        for (int a = 0; a < 3; ++a) {
            const std::size_t ax = static_cast<std::size_t>(a);
            lo[ax] = std::min(lo[ax], LoOf(b, a));
            hi[ax] = std::max(hi[ax], HiOf(b, a));
        }
    }

    const std::uint32_t maxCells = std::max(maxCellsPerAxis, 1u);
    CountedGrid grid;
    grid.primCount = static_cast<std::uint32_t>(objectBoxes.size());

    float edge[3] = { 0.0f, 0.0f, 0.0f };
    for (std::size_t ax = 0; ax < 3; ++ax) {
        const float extent = hi[ax] - lo[ax];
        if (extent > 0.0f) {
            // max(1, ceil(extent / cellSize)) clamped to maxCells. Computed in
            // double so a huge extent cannot overflow the integer conversion.
            double q = std::ceil(static_cast<double>(extent) / static_cast<double>(cellSize));
            if (q < 1.0) q = 1.0;
            const bool clamped = q > static_cast<double>(maxCells);
            if (clamped) q = static_cast<double>(maxCells);
            grid.dims[ax] = static_cast<std::uint32_t>(q);
            if (!clamped) {
                // Cubic cells of edge exactly `cellSize`: grow the upper bound to
                // dims * cellSize (never below the true max, against rounding).
                hi[ax] = std::max(hi[ax], lo[ax] + static_cast<float>(grid.dims[ax]) * cellSize);
                edge[ax] = cellSize;
                continue;
            }
        } else {
            // Degenerate axis: one cell, bounds padded so the slab test has a
            // non-empty interval along it.
            const float pad = 0.5f * std::max(cellSize, kMinDegenerateEdge);
            lo[ax] -= pad;
            hi[ax] += pad;
            grid.dims[ax] = 1u;
        }
        edge[ax] = (hi[ax] - lo[ax]) / static_cast<float>(grid.dims[ax]);
        if (!std::isfinite(edge[ax]) || !(edge[ax] > 0.0f)) {
            result.reason = "BuildCountedGrid: grid extent underflows float precision";
            return result;
        }
    }
    grid.bounds.min = Vector3{ lo[0], lo[1], lo[2] };
    grid.bounds.max = Vector3{ hi[0], hi[1], hi[2] };
    grid.cell = Vector3{ edge[0], edge[1], edge[2] };

    const std::uint64_t cellTotal = static_cast<std::uint64_t>(grid.dims[0]) *
                                    static_cast<std::uint64_t>(grid.dims[1]) *
                                    static_cast<std::uint64_t>(grid.dims[2]);
    const std::size_t cellCount = static_cast<std::size_t>(cellTotal);
    const std::uint64_t dx = grid.dims[0];
    const std::uint64_t dy = grid.dims[1];

    // Pass 1: entries per cell (each box goes into every cell it overlaps).
    std::vector<std::uint32_t> counts(cellCount, 0u);
    for (const BoundingBox& b : objectBoxes) {
        const CellRange r = RangeOf(b, grid);
        for (std::uint32_t z = r.lo[2]; z <= r.hi[2]; ++z) {
            for (std::uint32_t y = r.lo[1]; y <= r.hi[1]; ++y) {
                for (std::uint32_t x = r.lo[0]; x <= r.hi[0]; ++x) {
                    const std::uint64_t c = x + dx * (y + dy * z);
                    ++counts[static_cast<std::size_t>(c)];
                }
            }
        }
    }

    // Prefix sums -> cellStart. The counts array is then reused as the cursor.
    grid.cellStart.assign(cellCount + 1u, 0u);
    std::uint64_t running = 0;
    for (std::size_t c = 0; c < cellCount; ++c) {
        if (running > std::numeric_limits<std::uint32_t>::max()) {
            result.reason = "BuildCountedGrid: cell entries exceed 32-bit offsets";
            return result;
        }
        const std::uint64_t n = counts[c];
        grid.cellStart[c] = static_cast<std::uint32_t>(running);
        counts[c] = static_cast<std::uint32_t>(running);
        running += n;
    }
    if (running > std::numeric_limits<std::uint32_t>::max()) {
        result.reason = "BuildCountedGrid: cell entries exceed 32-bit offsets";
        return result;
    }
    grid.cellStart[cellCount] = static_cast<std::uint32_t>(running);

    // Pass 2: fill. Ids are visited ascending, so each cell list is ascending.
    grid.cellPrims.assign(static_cast<std::size_t>(running), 0u);
    for (std::uint32_t i = 0; i < grid.primCount; ++i) {
        const CellRange r = RangeOf(objectBoxes[i], grid);
        for (std::uint32_t z = r.lo[2]; z <= r.hi[2]; ++z) {
            for (std::uint32_t y = r.lo[1]; y <= r.hi[1]; ++y) {
                for (std::uint32_t x = r.lo[0]; x <= r.hi[0]; ++x) {
                    const std::uint64_t c = x + dx * (y + dy * z);
                    grid.cellPrims[counts[static_cast<std::size_t>(c)]++] = i;
                }
            }
        }
    }

    out = std::move(grid);
    result.status = ExportStatus::Ok;
    result.reason.clear();
    return result;
}

// ---------------------------------------------------------------------------
// Counted DDA
// ---------------------------------------------------------------------------

template <bool Count>
RayHit TraverseCountedGrid(const CountedGrid& grid, std::span<const Triangle> tris,
                           const Ray& ray, GridScratch& scratch,
                           TraversalStats* stats) noexcept {
    RayHit hit;

    // Unreserved scratch (or a malformed grid) is a silent miss, not counted:
    // no mailbox means no per-prim dedupe, so walking would over-count.
    if (!scratch.IsReservedFor(grid)) return hit;
    const std::size_t dx = grid.dims[0];
    const std::size_t dy = grid.dims[1];
    const std::size_t dz = grid.dims[2];
    if (dx == 0 || dy == 0 || dz == 0) return hit;
    if (grid.cellStart.size() != dx * dy * dz + 1u) return hit;

    // Per-ray stamp. On wrap, clear the mailbox (no allocation) and restart at 1.
    if (++scratch.rayStamp == 0u) {
        std::fill(scratch.mailbox.begin(), scratch.mailbox.end(), 0u);
        scratch.rayStamp = 1u;
    }
    const std::uint32_t stamp = scratch.rayStamp;

    const Vector3 invDir = { 1.0f / ray.direction.x, 1.0f / ray.direction.y,
                             1.0f / ray.direction.z };

    // Grid-bounds slab test: one node test, hit or miss.
    if constexpr (Count) ++hit.boxTests;
    const float tEnter = detail::SlabTestInv(grid.bounds, ray, invDir, 1.0e30f);

    if (tEnter >= 0.0f) {
        const float origin[3] = { ray.position.x, ray.position.y, ray.position.z };
        const float dir[3] = { ray.direction.x, ray.direction.y, ray.direction.z };
        const float lowB[3] = { grid.bounds.min.x, grid.bounds.min.y, grid.bounds.min.z };
        const float edge[3] = { grid.cell.x, grid.cell.y, grid.cell.z };
        const std::uint32_t dims[3] = { grid.dims[0], grid.dims[1], grid.dims[2] };

        // Start cell: the bounds entry point, clamped against float error.
        const float entry[3] = { origin[0] + dir[0] * tEnter,
                                 origin[1] + dir[1] * tEnter,
                                 origin[2] + dir[2] * tEnter };
        std::uint32_t idx[3] = {};
        for (std::size_t a = 0; a < 3; ++a) {
            idx[a] = CellCoord(entry[a], lowB[a], edge[a], dims[a]);
        }

        // Amanatides-Woo state per axis: t of the next boundary crossing and the
        // cell step direction.
        float tMax[3];
        int step[3];
        for (std::size_t a = 0; a < 3; ++a) {
            if (dir[a] > 0.0f) {
                step[a] = 1;
                const float next = lowB[a] + static_cast<float>(idx[a] + 1u) * edge[a];
                tMax[a] = (next - origin[a]) / dir[a];
            } else if (dir[a] < 0.0f) {
                step[a] = -1;
                const float next = lowB[a] + static_cast<float>(idx[a]) * edge[a];
                tMax[a] = (next - origin[a]) / dir[a];
            } else {
                step[a] = 0;
                tMax[a] = std::numeric_limits<float>::infinity();
            }
        }

        float bestT = -1.0f;
        std::uint32_t bestPrim = 0;
        for (;;) {
            const std::size_t cell = idx[0] + dx * (idx[1] + dy * idx[2]);
            if constexpr (Count) ++hit.boxTests; // one node test per visited cell

            const std::uint32_t begin = grid.cellStart[cell];
            const std::uint32_t end = grid.cellStart[cell + 1u];
            for (std::uint32_t k = begin; k < end; ++k) {
                const std::uint32_t prim = grid.cellPrims[k];
                if (prim >= scratch.mailbox.size() || prim >= tris.size()) continue;
                if (scratch.mailbox[prim] == stamp) continue; // already tested this ray
                scratch.mailbox[prim] = stamp;
                if constexpr (Count) ++hit.triTests;
                const float t = detail::TriIntersect(tris[prim], ray);
                if (t >= 0.0f && (bestT < 0.0f || t < bestT)) {
                    bestT = t;
                    bestPrim = prim;
                }
            }

            // Exit t of the current cell is the nearest pending boundary.
            std::size_t axis = 0;
            if (tMax[1] < tMax[axis]) axis = 1;
            if (tMax[2] < tMax[axis]) axis = 2;
            const float cellExit = tMax[axis];

            // Early exit: the closest hit lies within this cell's span, so no
            // later cell can beat it.
            if (bestT >= 0.0f && bestT <= cellExit) break;
            if (!(cellExit < std::numeric_limits<float>::infinity())) break; // zero direction

            // Step to the neighbour along the nearest boundary; leaving the grid ends the walk.
            const std::int64_t nextIdx = static_cast<std::int64_t>(idx[axis]) + step[axis];
            if (nextIdx < 0 || nextIdx >= static_cast<std::int64_t>(dims[axis])) break;
            idx[axis] = static_cast<std::uint32_t>(nextIdx);
            // Recomputed from the boundary itself rather than accumulated, so no rounding error builds up over a long walk.
            const float boundary = lowB[axis] +
                static_cast<float>(idx[axis] + (step[axis] > 0 ? 1u : 0u)) * edge[axis];
            tMax[axis] = (boundary - origin[axis]) / dir[axis];
        }

        if (bestT >= 0.0f) {
            hit.t = bestT;
            hit.prim = bestPrim;
        }
    }

    // maxDepth is left untouched: a grid walk has no stack.
    if (stats) {
        stats->boxTests += hit.boxTests;
        stats->triTests += hit.triTests;
    }
    return hit;
}

template RayHit TraverseCountedGrid<true>(const CountedGrid&, std::span<const Triangle>,
                                          const Ray&, GridScratch&, TraversalStats*) noexcept;
template RayHit TraverseCountedGrid<false>(const CountedGrid&, std::span<const Triangle>,
                                           const Ray&, GridScratch&, TraversalStats*) noexcept;

} // namespace nosp::spatial
