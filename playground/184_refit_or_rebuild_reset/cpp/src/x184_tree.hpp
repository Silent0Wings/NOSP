// x184_tree - idea 184 (refit or rebuild with features that reset on rebuild; retry of loser 118): the tree the tool updates.
// Refit of every box from its groups, the SAH sum, the triangle sums, the subtree rebuild (median split of the subtree's
// groups along the longest axis of their centroids, the node shape kept), the static shape (depth, the candidate rebuild
// roots with their parents), the choice of rebuild roots from a score per candidate (top-most candidate above tau), and the
// small MLP that gives the score (7 inputs, 8 hidden ReLU units, 1 output), read from a flat weights file and evaluated in
// scalar C++. Plain arrays; no GL. Plan: .ignore/implementation/plan_184_refit_or_rebuild_reset.md, sections 3, 4 and 9.
#pragma once

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x184 {

/// Scratch sized once from the tree (reserved, then cleared without releasing capacity).
struct Scratch {
    std::vector<std::int32_t> ids;      // the groups under a rebuilt root
    std::vector<std::int32_t> stack;    // the walk that collects those groups or nodes
    std::vector<std::int32_t> nodes;    // the nodes under a root (preorder), for the triangle refresh
    std::vector<std::uint8_t> covered;  // C: a candidate under a chosen rebuild root
    std::vector<std::int32_t> roots;    // the chosen rebuild roots (node ids) of one frame
};

/// The tree as the tool updates it. Node arrays are breadth-first: a node's children have larger ids than the node. A leaf
/// has left == right == -1 and one group; an inner node has group == -1. Each node has 3 floats of box_min (x, y, z) and 3 of
/// box_max. group_tri holds the triangles of each group (the leaves' index); tri is the per-node sum over the groups below,
/// kept current by SumTriangles at reset and RefreshTriangles under each rebuilt root.
struct Tree {
    std::vector<std::int32_t> left;
    std::vector<std::int32_t> right;
    std::vector<std::int32_t> group;
    std::vector<float> box_min;
    std::vector<float> box_max;
    std::vector<std::int32_t> group_tri;
    std::vector<std::int32_t> tri;
};

/// The static shape of the tree for one run. Candidates are the inner nodes at depth at most the cap, the root included;
/// they are listed in ascending node id, so a candidate's parent candidate comes earlier in the list. `parent` is the index
/// of the parent candidate (-1 for the root). depth_norm is depth / max depth (at least 1), mean_group_tri the mean triangles
/// per group (at least 1).
struct Shape {
    std::vector<std::int32_t> cand;
    std::vector<std::int32_t> parent;
    std::vector<double> depth_norm;
    std::int32_t max_depth = 0;
    double mean_group_tri = 1.0;
};

/// The learned rule's network: 7 inputs, 8 hidden ReLU units, 1 output (plan 184 section 4). Row-major: w1[j * 7 + i] is the
/// weight of input i into hidden unit j; w2[j] is hidden unit j into the output. The output is the score of a candidate (the
/// predicted log(refit SAH / fresh-split SAH)); a candidate is a rebuild root when its score is above tau.
struct Mlp {
    static constexpr std::size_t kIn = 7;
    static constexpr std::size_t kHidden = 8;
    float w1[kHidden * kIn] = {};
    float b1[kHidden] = {};
    float w2[kHidden] = {};
    float b2 = 0.0f;
};

/// Reads the weights file of plan 184 section 4: int32 header (7, 8, 1), then float32 w1[8 * 7], b1[8], w2[8], b2[1].
/// Throws std::runtime_error on a short file or a header that is not (7, 8, 1).
void LoadMlp(const std::string& path, Mlp& out);

/// The network's output for one candidate's 7 features (scalar C++, no allocation).
float MlpForward(const Mlp& m, const float* x);

/// Reads the tree file of plan 3.6: int32 N, left[N], right[N], group[N], float32 box_min[3N], box_max[3N], int32 triangles[G]
/// of each group. Throws std::runtime_error on a short or inconsistent file. `groups` receives the number of leaves.
void LoadTree(const std::string& path, Tree& out, std::size_t& groups);

/// The static shape of \p t for a candidate depth cap. Throws std::invalid_argument for a negative cap.
Shape MakeShape(const Tree& t, std::int32_t max_root_depth);

/// Sizes the scratch for a tree of \p nodes nodes and \p groups groups, so no update allocates.
void ReserveScratch(Scratch& s, std::size_t nodes, std::size_t groups);

/// Refit: every leaf takes its group's box from \p group_boxes (6 floats per group: min xyz, max xyz), every inner node the
/// union of its children. One reverse pass, since children have larger ids than their parent.
void RefitAll(Tree& t, std::span<const float> group_boxes);

/// The triangle sum of every node from its groups (one reverse pass). Used at reset.
void SumTriangles(Tree& t);

/// Recomputes the triangle sums of the nodes under \p root only (the subtree whose groups a rebuild moved; ancestors keep the
/// same groups, so their sums do not change).
void RefreshTriangles(Tree& t, std::int32_t root, Scratch& s);

/// The SAH sum: the summed surface area of the inner nodes' boxes.
double SahSum(const Tree& t);

/// Rebuilds the subtree under \p root from the groups' current centroids and returns the number of nodes it re-split (the
/// subtree's node count). A leaf root is a no-op (returns 0). The node shape is unchanged; only which group sits in which leaf.
std::size_t RebuildSubtree(Tree& t, std::span<const float> group_boxes, std::int32_t root, Scratch& s);

/// The rebuild roots of one frame: the top-most candidates whose score is below \p tau in the sense of \p keep (a candidate is
/// a root when keep[c] < tau; the callers pass keep = -score and tau = -tau_learned for the learned rule, keep = 1 or 0 for
/// the growth rule). A candidate under a chosen root is skipped. Fills s.roots with node ids (cleared first).
void ChooseRoots(const Shape& shape, std::span<const float> keep, float tau, Scratch& s);

} // namespace nosp::x184
