// View-independent triangle groups of a mesh: the engine port of idea 79's group builder
// (playground/79_view_culled_imposter_buckets/cpp/src/x79_topology.cpp AnalyseTopology and
// x79_groups.cpp BuildGroups), which every scene winner (168, 169, 171, 174, 175) calls with
// max group 64 to cut each mesh into the parts it draws or culls. The result is identical to
// idea 79's: tests/scene/test_winner_scene.cpp builds both on the same mesh and compares the
// group of every triangle. plan_app_runnable_winners.md, step 2.
//
// Plus BuildGroupedMesh: the winners' BuildMesh ordering (triangles sorted by group, vertices
// welded by exact float bits in first-use order), the layout every winner's draw lists index.
#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/TraversalKernel.hpp" // Triangle

#include <cstdint>
#include <span>
#include <vector>

namespace nosp::scene {

using spatial::Triangle;

/// Closure audit of a triangle soup (idea 79's Topology). Vertices weld by exact float bits
/// (-0 welds with +0). A triangle with a repeated welded vertex is degenerate: no edges, its own
/// open component. A component is closed when every undirected edge has exactly two triangles
/// traversing it in opposite directions and its signed volume is positive.
struct Topology {
    std::vector<std::uint32_t> componentOf;    ///< per triangle
    std::vector<std::uint8_t> closedTriangle;  ///< per triangle, 1 when its component is closed
    std::vector<std::uint8_t> closedComponent; ///< per component
    std::vector<BoundingBox> componentBox;     ///< per component
    std::uint64_t closedTriangles = 0;
    std::uint64_t boundaryEdges = 0;
    std::uint64_t nonManifoldEdges = 0;
    std::uint64_t misorientedEdges = 0;
    std::uint64_t degenerateTriangles = 0;
    std::uint64_t negativeVolumeComponents = 0;
};

[[nodiscard]] Topology AnalyseTopology(std::span<const Triangle> tris);

/// One group (idea 79's GroupDesc).
struct GroupDesc {
    Vector3 centroid{};      ///< area-weighted centroid
    Vector3 meanNormal{};    ///< unit area-weighted mean normal; (0,0,1) without area
    float coneHalfAngle = 0; ///< radians
    float area = 0;
    std::uint32_t triangles = 0;
    std::uint8_t removable = 0; ///< 1 when all its triangles are in closed components
};

struct Groups {
    std::vector<std::uint32_t> groupOf; ///< per triangle
    std::vector<GroupDesc> desc;        ///< per group
};

/// Sort triangles by (closed first, icosahedron-face bin of the normal, 30-bit Morton code of
/// the centroid in the mesh bounds, triangle id); cut each run of equal (closed, bin) into
/// groups of at most \p maxGroupSize. Deterministic. Throws std::invalid_argument when \p topo
/// does not match \p tris.
[[nodiscard]] Groups BuildGroups(std::span<const Triangle> tris, const Topology& topo, std::uint32_t maxGroupSize);

/// A mesh laid out for group draws: welded positions, indices in group order, one index range per group.
struct GroupedMesh {
    std::vector<float> positions;          ///< xyz per welded vertex, first-use order
    std::vector<std::uint32_t> indices;    ///< 3 per triangle, triangles in group order
    std::vector<std::uint32_t> groupFirst; ///< per group, first index (a multiple of 3)
    std::vector<std::uint32_t> groupCount; ///< per group, index count (3 per triangle)
    BoundingBox bounds{};                  ///< of the welded vertices
    [[nodiscard]] std::size_t TriangleCount() const noexcept { return indices.size() / 3; }
    [[nodiscard]] std::size_t VertexCount() const noexcept { return positions.size() / 3; }
};

/// The winners' BuildMesh layout (171 / 168 nosp_x1xx_*.cpp BuildMesh): triangles in group order
/// (stable inside a group), vertices welded by their raw float bits in first-use order.
[[nodiscard]] GroupedMesh BuildGroupedMesh(std::span<const Triangle> tris, std::span<const std::uint32_t> groupOf,
                                           std::size_t groupCount);

/// Max group size the scene winners pass (configs/*.json "max_group").
inline constexpr std::uint32_t kWinnerMaxGroup = 64;

} // namespace nosp::scene
