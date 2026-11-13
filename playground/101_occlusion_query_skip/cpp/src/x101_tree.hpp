#pragma once

// Idea 101 (learned skipping of GPU occlusion queries): the node tree of idea 100 and the keep-probability file, read as
// plain arrays. Pure: no GL, no window and no file reads (the caller reads the bytes). Plan:
// .ignore/implementation/plan_occlusion_query_skip.md, sections 3 and 4.
//
// Tree bytes (written by the flow, little-endian, 4 + 36 N bytes for N nodes): int32 N; then int32 left[N], int32 right[N]
// and int32 group[N] (a leaf has left = right = -1 and its group index; an inner node has group -1); then float32
// box_min[3 N] and box_max[3 N], idea 100's centroid boxes. Those boxes are read and checked but not used by the test:
// ComputeNodeBoxes bounds the triangles instead (a centroid box can miss a triangle that sticks out of it). Node 0 is the
// root, and a child id is larger than its parent's (breadth-first), as idea 100's build_tree writes it.
// Probability bytes: float32 keep_prob[views][N], row-major; row k is the k-th row of --view-rows.

#include "raylib.h"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x101 {

struct NodeTree {
    std::vector<std::int32_t> left;  ///< per node, -1 for a leaf
    std::vector<std::int32_t> right; ///< per node, -1 for a leaf
    std::vector<std::int32_t> group; ///< per node: the group index of a leaf, -1 for an inner node

    [[nodiscard]] std::size_t Nodes() const noexcept { return left.size(); }
    [[nodiscard]] bool IsLeaf(std::size_t node) const noexcept { return left[node] < 0; }
};

/// Parses the tree bytes. False with \p err when the size, a child id, a leaf, a parent or a box is wrong.
[[nodiscard]] bool ParseTreeBytes(const std::string& bytes, NodeTree& out, std::string& err);

/// Every group 0..groupCount-1 is the group of exactly one leaf. False with \p err otherwise.
[[nodiscard]] bool ValidateTreeGroups(const NodeTree& tree, std::size_t groupCount, std::string& err);

/// Probability bytes for \p views rows of \p nodes values. False with \p err on the size or a non-finite value.
[[nodiscard]] bool ParseProbsBytes(const std::string& bytes, std::size_t views, std::size_t nodes, std::vector<float>& out,
                                   std::string& err);

/// The box of every node: a leaf's group box, an inner node's union of its two children (bottom-up, children have larger
/// ids). \p groupBox holds the bounds of each group's triangles, so a node's box bounds every triangle under it.
void ComputeNodeBoxes(const NodeTree& tree, std::span<const BoundingBox> groupBox, std::vector<BoundingBox>& out);

/// The smallest box that contains both \p a and \p b.
[[nodiscard]] inline BoundingBox UnionBox(const BoundingBox& a, const BoundingBox& b) noexcept {
    BoundingBox u{};
    u.min = Vector3{ a.min.x < b.min.x ? a.min.x : b.min.x, a.min.y < b.min.y ? a.min.y : b.min.y,
                     a.min.z < b.min.z ? a.min.z : b.min.z };
    u.max = Vector3{ a.max.x > b.max.x ? a.max.x : b.max.x, a.max.y > b.max.y ? a.max.y : b.max.y,
                     a.max.z > b.max.z ? a.max.z : b.max.z };
    return u;
}

} // namespace nosp::x101
