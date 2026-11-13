#pragma once

// Idea 102 (level of detail per tree node): a deterministic vertex-clustering decimator for one triangle group.
// Plan: .ignore/implementation/plan_occlusion_node_lod.md, section 3 (levels 1 and 2 are made once, in C++).
//
// The vertices of the group are snapped to a grid of cells over the group's box. Each cell with at least one vertex
// becomes one vertex at the average position of its vertices. A triangle whose three vertices fall in three different
// cells survives; the others collapse and are dropped. The cell size is searched (bisection in log space, fixed
// iteration count) so the surviving count lands as near as it can to the target. Pure CPU, no GL, no window.

#include "x79_contract.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::x102 {

/// Triangles that survive vertex clustering with the cell size chosen so the count is nearest \p targetTriangles.
/// Winding is kept. \p out is cleared and filled. A group that would collapse to nothing keeps its own triangles, so
/// every level of a group draws at least one triangle. Deterministic: the same input gives the same output.
void DecimateGroup(std::span<const spatial::Triangle> tris, std::size_t targetTriangles, std::vector<spatial::Triangle>& out);

/// The number of triangles that survive clustering at cell size \p cellSize over the box starting at \p origin (the
/// group's minimum corner). Exposed for the self-check; DecimateGroup calls it repeatedly.
[[nodiscard]] std::size_t ClusteredTriangleCount(std::span<const spatial::Triangle> tris, Vector3 origin, double cellSize);

} // namespace nosp::x102
