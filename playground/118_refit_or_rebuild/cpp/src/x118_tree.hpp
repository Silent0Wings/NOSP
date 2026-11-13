// x118_tree - idea 118 (a learned refit-or-rebuild decision per tree node): the tree the tool updates. Refit of every box from
// its groups, the SAH sum, the subtree rebuild (median split of the subtree's groups along the longest axis of their centroids,
// the node shape kept), and the choice of rebuild roots from the network's refit-ok probabilities. Plain arrays; no GL.
// Plan: .ignore/implementation/plan_refit_or_rebuild.md, sections 3.3, 3.4 and 3.6.
#pragma once

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x118 {

/// Scratch sized once from the tree (reserved, then cleared without releasing capacity).
struct Scratch {
    std::vector<std::int32_t> ids;      // the groups under a rebuilt root
    std::vector<std::int32_t> stack;    // the walk that collects those groups
    std::vector<std::uint8_t> covered;  // N: a node under a chosen rebuild root
    std::vector<std::int32_t> roots;    // the chosen rebuild roots of one frame
};

/// The tree as the tool updates it. Node arrays are breadth-first: a node's children have larger ids than the node. A leaf
/// has left == right == -1 and one group; an inner node has group == -1. Boxes are 3 floats per node (min xyz, max xyz).
struct Tree {
    std::vector<std::int32_t> left;
    std::vector<std::int32_t> right;
    std::vector<std::int32_t> group;
    std::vector<float> box_min;
    std::vector<float> box_max;
};

/// Reads the tree file of plan 3.6: int32 N, left[N], right[N], group[N], float32 box_min[3N], box_max[3N].
/// Throws std::runtime_error on a short or inconsistent file. `groups` receives the number of leaves.
void LoadTree(const std::string& path, Tree& out, std::size_t& groups);

/// Sizes the scratch for a tree of \p nodes nodes and \p groups groups, so no update allocates.
void ReserveScratch(Scratch& s, std::size_t nodes, std::size_t groups);

/// Refit: every leaf takes its group's box from \p group_boxes (6 floats per group: min xyz, max xyz), every inner node the
/// union of its children. One reverse pass, since children have larger ids than their parent.
void RefitAll(Tree& t, std::span<const float> group_boxes);

/// The SAH sum: the summed surface area of the inner nodes' boxes.
double SahSum(const Tree& t);

/// Rebuilds the subtree under \p root from the groups' current centroids and returns the number of nodes it re-split (the
/// subtree's node count). A leaf root is a no-op (returns 0). The node shape is unchanged; only which group sits in which leaf.
std::size_t RebuildSubtree(Tree& t, std::span<const float> group_boxes, std::int32_t root, Scratch& s);

/// The learned rule's roots of one frame: the top-most inner nodes whose refit-ok probability is below \p tau. A node under a
/// chosen root is skipped; leaves are never roots. Fills s.roots (cleared first).
void ChooseRoots(const Tree& t, std::span<const float> keep_prob, float tau, Scratch& s);

} // namespace nosp::x118
