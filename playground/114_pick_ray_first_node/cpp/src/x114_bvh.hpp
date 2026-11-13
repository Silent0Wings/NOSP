#pragma once

// Idea 114 (mouse picking that tests the likely-hit tree node first): the closest-hit ray walk over idea 100's tree of idea
// 79's groups, and the hinted pass that runs before it. Plan: .ignore/implementation/plan_pick_ray_first_node.md, sections 3.2
// to 3.4. Both arms return the exact closest hit: the hinted leaves only tighten the distance bound before the walk.
//
// TODO(main session): confirm that Triangle lives in nosp::x79 (idea 97 uses it through `using namespace nosp::x79`).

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
    std::vector<std::int32_t> left;    ///< per node, -1 for a leaf
    std::vector<std::int32_t> right;   ///< per node, -1 for a leaf
    std::vector<std::int32_t> group;   ///< per node: the leaf's group id, -1 for an inner node
    std::vector<Vector3> boxMin;       ///< per node: bounds of its triangles
    std::vector<Vector3> boxMax;
    std::vector<std::int32_t> offsets; ///< per group, G + 1 entries into tris
    std::vector<std::int32_t> tris;    ///< triangle indices, group by group
    std::vector<std::uint32_t> depth;  ///< per node, from the root (set by FinishTree)
};

/// Counts of the rays of one round: box tests and triangle tests (reported, not gated).
struct RayStats {
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
};

/// Reads the tree file (little-endian int32: N; left; right; group; G; offsets; tris), then FinishTree. False with \p err.
[[nodiscard]] bool LoadTree(const std::string& path, std::span<const nosp::x79::Triangle> tris, Tree& out, std::string& err);

/// Checks the arrays of \p tree against \p tris, computes every node's box bottom-up and the node depths. Children have larger
/// ids than their parent (breadth-first). False with \p err on an inconsistent tree or a stack that is too deep.
[[nodiscard]] bool FinishTree(std::span<const nosp::x79::Triangle> tris, Tree& tree, std::string& err);

/// Reads a hint file (int32, row-major, -1 padded). The row length k is inferred: the file holds `views` rows of k entries.
/// False with \p err when the size is not a positive multiple of \p views.
[[nodiscard]] bool ReadHints(const std::string& path, std::size_t views, std::vector<std::int32_t>& out, std::size_t& k,
                             std::string& err);

/// The closest hit of the ray (origin \p o, direction \p d, not necessarily unit length; \p tHit is in units of d).
/// Returns the triangle index, or -1 for a miss. The groups in \p hinted are tested first (negative entries are skipped);
/// then the standard near-first walk runs with the bound they set. An empty span is the standard walk alone.
std::int32_t ClosestHit(std::span<const nosp::x79::Triangle> tris, const Tree& tree, Vector3 o, Vector3 d,
                        std::span<const std::int32_t> hinted, RayStats& stats, float& tHit);

} // namespace nosp::x114
