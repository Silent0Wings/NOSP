#pragma once

// Idea 124 (level of detail per visible part): a deterministic vertex-clustering decimator, on the WHOLE mesh.
// Plan: .ignore/implementation/plan_occlusion_visible_part_lod.md, section 3 (levels 1 and 2 are made once, in C++).
//
// One grid per level covers the whole mesh: its origin is the mesh's minimum corner and its cell size is one number for
// every group (audit S1-3). Each cell that holds a mesh vertex has one representative, the average of ALL the mesh's
// vertices in that cell, so two groups that share a vertex position snap it to the same point. A triangle whose three
// vertices fall in three different cells survives; the others collapse and are dropped. The cell size is searched
// (bisection in log space, fixed iteration count) so the surviving count of the whole mesh lands as near as it can to the
// target. Pure CPU, no GL, no window.

#include "x79_contract.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::x124 {

/// One clustering of the whole mesh at one cell size.
struct ClusterGrid {
    Vector3 origin{};                ///< the mesh's minimum corner: the grid origin
    double cellSize = 0.0;           ///< one cell size for every group; 0 when the mesh has no extent (no clustering)
    std::vector<std::uint64_t> keys; ///< sorted keys of the occupied cells
    std::vector<Vector3> reps;       ///< reps[i]: the mean of every mesh vertex in the cell keys[i]
};

/// The minimum corner of the box of \p all (the origin of a grid over the mesh). {0, 0, 0} for an empty mesh.
[[nodiscard]] Vector3 MeshOrigin(std::span<const spatial::Triangle> all);

/// The number of triangles of \p tris that survive clustering at cell size \p cellSize over the grid at \p origin.
[[nodiscard]] std::size_t ClusteredTriangleCount(std::span<const spatial::Triangle> tris, Vector3 origin, double cellSize);

/// Builds the grid of the whole mesh \p all at \p origin and \p cellSize (0 gives an empty grid that clusters nothing).
void BuildClusterGrid(std::span<const spatial::Triangle> all, Vector3 origin, double cellSize, ClusterGrid& grid);

/// Chooses the cell size whose whole-mesh surviving count is nearest \p targetTriangles, and builds that grid.
/// A mesh with no extent gets an empty grid (cellSize 0). Deterministic.
void ChooseClusterGrid(std::span<const spatial::Triangle> all, std::size_t targetTriangles, ClusterGrid& grid);

/// The representative of the cell that holds \p p. \p p must be a vertex of the mesh the grid was built from.
[[nodiscard]] Vector3 ClusterVertex(const ClusterGrid& grid, Vector3 p);

/// The triangles of one group after clustering with \p grid. Winding and input order are kept; collapsed triangles are
/// dropped (a group may come back empty). \p out is cleared and filled. Groups that share a vertex get the same point.
void ClusterGroup(std::span<const spatial::Triangle> tris, const ClusterGrid& grid, std::vector<spatial::Triangle>& out);

} // namespace nosp::x124
