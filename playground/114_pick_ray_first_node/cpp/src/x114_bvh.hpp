#pragma once

// Idea 114 (mouse picking, the child the network keeps is entered first): the closest-hit ray walk over idea 100's tree of
// idea 79's groups, and the child-order rules that the arms use. Plan: .ignore/implementation/plan_pick_ray_first_node.md,
// sections 3.2 to 3.4. Every arm returns the exact closest hit: the order only decides which child is entered first, and the
// pruning by the best hit found so far is the same for every order.

#include "x79_contract.hpp" // nosp::x79::Triangle: v0, v1, v2
#include "raylib.h"         // Vector3 and the raymath helpers

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x114 {

/// Fixed walk stack depth. A tree deeper than this is refused at load, so the ray loop never allocates.
inline constexpr std::size_t kStackDepth = 128;

/// The tree of idea 100 over idea 79's groups (tree file layout, plan 3.2). Node boxes bound the triangles under each node;
/// they are recomputed from the triangles at load (idea 100's centroid boxes are not used).
struct Tree {
    std::vector<std::int32_t> left;        ///< per node, -1 for a leaf
    std::vector<std::int32_t> right;       ///< per node, -1 for a leaf
    std::vector<std::int32_t> group;       ///< per node: the leaf's group id, -1 for an inner node
    std::vector<std::int32_t> groupCounts; ///< per group, the triangle count the tree file names (checked against the mesh)
    std::vector<Vector3> boxMin;           ///< per node: bounds of its triangles
    std::vector<Vector3> boxMax;
    std::vector<Vector3> boxCentre;        ///< per node: centre of its box (the distance rule of arm camdist)
    std::vector<std::int32_t> offsets;     ///< per group, G + 1 entries into tris (set by AttachGroups)
    std::vector<std::int32_t> tris;        ///< triangle indices, group by group (set by AttachGroups)
    std::vector<std::uint32_t> depth;      ///< per node, from the root (set by FinishTree)
};

/// Counts of the rays of one round: box tests, triangle tests, inner nodes with both children hit (bothHit) and child-order
/// flips (reported, and the flip share is gated). A flip is a both-hit node where the arm enters first the child the ray-entry
/// rule would not.
struct RayStats {
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    std::uint64_t bothHit = 0;
    std::uint64_t orderFlips = 0;
};

/// The child-order rule of an arm (plan 3.4). Bvh: the child whose box the ray enters first. Const: always the left child.
/// CamDist: the child whose box centre is nearer the camera position. Order: the child with the higher keep probability of
/// the view (keep points at the view's row, one float per node); ties go to the ray-entry rule.
struct Policy {
    enum class Kind { Bvh, Const, CamDist, Order };
    Kind kind = Kind::Bvh;
    Vector3 camera{};
    const float* keep = nullptr; ///< Order only: N floats for this view
};

/// Reads the tree file (little-endian int32: N; left; right; group; G; counts[G]), then the arrays are checked by
/// AttachGroups and FinishTree. False with \p err.
[[nodiscard]] bool LoadTree(const std::string& path, Tree& out, std::string& err);

/// Sets the group membership of \p tree from the triangle-to-group map of this mesh (groupOf, one entry per triangle, group
/// ids 0..groupCount-1), checks it against the tree: every leaf group id once, and every group's triangle count equal to
/// groupCounts. Builds offsets and tris, then FinishTree. False with \p err.
[[nodiscard]] bool AttachGroups(std::span<const nosp::x79::Triangle> tris, const std::vector<std::uint32_t>& groupOf,
                                std::size_t groupCount, Tree& tree, std::string& err);

/// Checks the arrays of \p tree against \p tris, computes every node's box bottom-up, the box centres and the node depths.
/// Children have larger ids than their parent (breadth-first). False with \p err on an inconsistent tree or a stack that is
/// too deep.
[[nodiscard]] bool FinishTree(std::span<const nosp::x79::Triangle> tris, Tree& tree, std::string& err);

/// Reads a keep-probability file: little-endian float32, (views, N) row-major, N = the tree's node count. False with \p err
/// when the size is not views * N values or a value is not finite.
[[nodiscard]] bool ReadKeep(const std::string& path, std::size_t views, std::size_t nodes, std::vector<float>& out,
                            std::string& err);

/// The closest hit of the ray (origin \p o, direction \p d, not necessarily unit length; \p tHit is in units of d).
/// Returns the triangle index, or -1 for a miss. The standard near-first walk runs with the child order of \p policy: a pending
/// node whose entry is beyond the best hit found so far is dropped, which is exact for every order.
std::int32_t ClosestHit(std::span<const nosp::x79::Triangle> tris, const Tree& tree, Vector3 o, Vector3 d, const Policy& policy,
                        RayStats& stats, float& tHit);

} // namespace nosp::x114
