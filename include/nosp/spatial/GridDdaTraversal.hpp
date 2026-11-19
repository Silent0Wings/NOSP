#pragma once

// Counted 3-D DDA over a uniform grid (plan_per_view_structure_selection.md
// Stage 1 Item 2, Stage 2 Item 3) — the uniform-grid entrant's counted form.
//
// Why a grid has its own kernel: a grid is not a tree, so `CountedTree` cannot
// express it (StructureExporters.hpp, kNoCellBoxReason). The grid is rebuilt
// from the SAME per-triangle AABB list with the SAME cell size the backend
// (`UniformGridIndex`) derives, proven equal by `BackendGridCellSize`, and each
// triangle is listed in every cell its AABB overlaps (a ray-tracing grid;
// membership is padded by 1e-4 of a cell edge so float rounding at a cell face
// can never drop a triangle from a cell the DDA walks through). This is NOT the
// backend's own sparse-hash layout (one cell per object centre): it is a uniform
// grid at the backend's cell size, traversed by the counted DDA.
//
// Counting rules (the only increment sites for the grid, besides
// `TraverseCountedTree` for trees):
//   * The grid-bounds slab test counts as 1 node test (the analogue of the
//     root box test of a tree). A miss of the bounds ends the ray there.
//   * Every visited cell counts as 1 node test, empty or not.
//   * A triangle is tested at most once per ray (per-ray mailbox stamp); each
//     test counts 1 tri test.
//   * Early exit: once the closest hit `t` is <= the current cell's exit `t`,
//     the walk stops. A hit beyond the current cell's exit never ends the walk
//     early (it may be beaten in a later cell).
//
// Zero allocation per ray: `GridScratch::Reserve` sizes the mailbox once.

#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/StructureExporters.hpp" // ExportResult
#include "nosp/spatial/TraversalKernel.hpp"    // Triangle, RayHit, TraversalStats

#include <array>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Uniform ray-tracing grid in compressed-row form. Cell (x, y, z) has linear
/// index `x + dims[0] * (y + dims[1] * z)`; its primitives are
/// `cellPrims[cellStart[c] .. cellStart[c + 1])`, ascending ids.
struct CountedGrid {
    BoundingBox bounds{};                  ///< Union of the object boxes
    std::array<std::uint32_t, 3> dims{};   ///< Cells per axis, each >= 1
    Vector3 cell{};                        ///< Cell extent per axis (> 0)
    std::vector<std::uint32_t> cellStart;  ///< dims product + 1 entries
    std::vector<std::uint32_t> cellPrims;  ///< Caller-space triangle ids
    std::uint32_t primCount = 0;           ///< Object count (sizes the mailbox)
};

/// Per-worker mailbox. Reserve once; every later ray is allocation-free.
struct GridScratch {
    std::vector<std::uint32_t> mailbox;    ///< Per-prim stamp of the last ray that tested it
    std::uint32_t rayStamp = 0;            ///< Wraps by clearing the mailbox (no allocation)

    void Reserve(const CountedGrid& grid);
    [[nodiscard]] bool IsReservedFor(const CountedGrid& grid) const noexcept;
};

/// Build a grid over \p objectBoxes with cubic cells of edge exactly \p cellSize.
/// Cells per axis are `max(1, ceil(extent / cellSize))` and the upper bound grows
/// to `dims * cellSize`. Only an axis clamped to \p maxCellsPerAxis gets a larger
/// edge `extent / maxCellsPerAxis` (so `cell` may then differ per axis).
/// `Uncounted` with a reason for empty input or a non-finite / non-positive
/// cell size.
[[nodiscard]] ExportResult BuildCountedGrid(std::span<const BoundingBox> objectBoxes,
                                            float cellSize,
                                            CountedGrid& out,
                                            std::uint32_t maxCellsPerAxis = 256);

/// The cell size `UniformGridIndex::Build` derives for \p objectBoxes (same
/// formula, same clamp). Equality with `BackendGridCellSize` is a CTest gate.
[[nodiscard]] float DefaultGridCellSize(std::span<const BoundingBox> objectBoxes) noexcept;

/// Cube-root rule: cells ~= object count, i.e. edge = cbrt(volume / n) over the
/// union box (degenerate axes ignored). 0 for empty input.
[[nodiscard]] float CbrtGridCellSize(std::span<const BoundingBox> objectBoxes) noexcept;

/// The cell size a built `UniformGridIndex` actually uses (defined in
/// UniformGridIndex.cpp; friend of the adapter). 0 before the first Build().
[[nodiscard]] float BackendGridCellSize(const UniformGridIndex& index) noexcept;

/// The counted DDA. `Count == false` skips every counter (same hit).
/// Returns a miss (`t < 0`) when the scratch is not reserved for \p grid.
template <bool Count>
[[nodiscard]] RayHit TraverseCountedGrid(const CountedGrid& grid,
                                         std::span<const Triangle> tris,
                                         const Ray& ray,
                                         GridScratch& scratch,
                                         TraversalStats* stats = nullptr) noexcept;

extern template RayHit TraverseCountedGrid<true>(const CountedGrid&, std::span<const Triangle>,
                                                 const Ray&, GridScratch&, TraversalStats*) noexcept;
extern template RayHit TraverseCountedGrid<false>(const CountedGrid&, std::span<const Triangle>,
                                                  const Ray&, GridScratch&, TraversalStats*) noexcept;

} // namespace nosp::spatial
