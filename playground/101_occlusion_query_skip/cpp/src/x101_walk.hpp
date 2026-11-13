#pragma once

// Idea 101 (learned skipping of GPU occlusion queries): the walk over the node tree for one view (plan section 3, step 2).
// Header only and pure: the visibility test of a level is the caller's callback, so the GPU path (occlusion queries) and
// the self-check (a software oracle) run the same walk. Plan: .ignore/implementation/plan_occlusion_query_skip.md.
//
// Per node the walk takes one of three actions:
//   allquery (no network): every node the walk reaches is tested.
//   learned: a node with keep probability above tauHi is kept with its whole subtree and not tested; one below tauLo is
//            dropped and not tested; any other node (and a NaN probability) is tested.
// The tested nodes of one level are handed to the callback together, which must set one visibility byte per node. A
// visible inner node passes its children to the next level; a visible leaf keeps its group. Nothing is allocated while
// walking: WalkBuffers is reserved once, to the node count and the group count.

#include "x101_tree.hpp"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <span>
#include <stdexcept>
#include <utility>
#include <vector>

namespace nosp::x101 {

enum class NodeAction { Keep, Drop, Query };

/// The action for one node. Above tauHi keeps and below tauLo drops, both strictly (a probability equal to a threshold is
/// tested); a NaN probability fails both comparisons and is tested. An allquery walk (learned == false) tests every node.
[[nodiscard]] inline NodeAction Classify(bool learned, float keepProb, float tauLo, float tauHi) noexcept {
    if (!learned) return NodeAction::Query;
    if (keepProb > tauHi) return NodeAction::Keep;
    if (keepProb < tauLo) return NodeAction::Drop;
    return NodeAction::Query;
}

/// Caller-owned scratch and output of one walk, reserved once (Reserve) and reused for every pass.
struct WalkBuffers {
    std::vector<std::int32_t> frontier; ///< nodes of the current level
    std::vector<std::int32_t> next;     ///< nodes of the next level
    std::vector<std::int32_t> queried;  ///< nodes tested in the current level
    std::vector<std::uint8_t> visible;  ///< per queried node, set by the callback
    std::vector<std::int32_t> stack;    ///< the subtree walk of a kept node
    std::vector<std::uint8_t> keptFlag; ///< per group, 1 = kept in the last walk
    std::vector<std::uint32_t> keptList; ///< the kept groups of the last walk, in the order they were kept

    void Reserve(std::size_t nodes, std::size_t groups) {
        frontier.reserve(nodes);
        next.reserve(nodes);
        queried.reserve(nodes);
        visible.reserve(nodes);
        stack.reserve(nodes);
        keptFlag.assign(groups, 0);
        keptList.reserve(groups);
    }

    /// Clears the output without releasing capacity.
    void Reset() noexcept {
        std::fill(keptFlag.begin(), keptFlag.end(), std::uint8_t{ 0 });
        keptList.clear();
    }
};

/// Keeps one group once.
inline void MarkGroup(std::int32_t group, WalkBuffers& buf) {
    const auto g = static_cast<std::size_t>(group);
    if (buf.keptFlag[g] != 0) return;
    buf.keptFlag[g] = 1;
    buf.keptList.push_back(static_cast<std::uint32_t>(g));
}

/// Keeps every group under \p root without testing any node below it.
inline void KeepSubtree(const NodeTree& tree, std::int32_t root, WalkBuffers& buf) {
    buf.stack.clear();
    buf.stack.push_back(root);
    while (!buf.stack.empty()) {
        const std::int32_t k = buf.stack.back();
        buf.stack.pop_back();
        const auto ku = static_cast<std::size_t>(k);
        if (tree.IsLeaf(ku)) {
            MarkGroup(tree.group[ku], buf);
        } else {
            buf.stack.push_back(tree.left[ku]);
            buf.stack.push_back(tree.right[ku]);
        }
    }
}

/// The walk of one view. \p keepProb is the view's N keep probabilities (read only when \p learned; it must then hold N
/// values). \p queryLevel(nodes, visible) is called once per level that tests any node, with the tested nodes and a
/// span of the same size, and must set visible[i] to 1 when node nodes[i] is visible and 0 otherwise. Returns the number
/// of nodes tested. Afterwards buf.keptList and buf.keptFlag hold the kept groups.
template <class QueryLevel>
std::uint32_t WalkTree(const NodeTree& tree, std::span<const float> keepProb, bool learned, float tauLo, float tauHi,
                       WalkBuffers& buf, QueryLevel&& queryLevel) {
    if (learned && keepProb.size() < tree.Nodes()) {
        throw std::invalid_argument("walk: the keep probabilities do not cover every node");
    }
    buf.Reset();
    std::uint32_t tested = 0;
    buf.frontier.clear();
    buf.frontier.push_back(0);
    while (!buf.frontier.empty()) {
        buf.next.clear();
        buf.queried.clear();
        for (const std::int32_t k : buf.frontier) {
            const auto ku = static_cast<std::size_t>(k);
            const float p = learned ? keepProb[ku] : 0.0f;
            switch (Classify(learned, p, tauLo, tauHi)) {
            case NodeAction::Keep:
                KeepSubtree(tree, k, buf);
                break;
            case NodeAction::Drop:
                break;
            case NodeAction::Query:
                buf.queried.push_back(k);
                break;
            }
        }
        if (!buf.queried.empty()) {
            const std::size_t count = buf.queried.size();
            tested += static_cast<std::uint32_t>(count);
            buf.visible.resize(count);
            queryLevel(std::span<const std::int32_t>(buf.queried.data(), count),
                       std::span<std::uint8_t>(buf.visible.data(), count));
            for (std::size_t i = 0; i < count; ++i) {
                if (buf.visible[i] == 0) continue;
                const std::int32_t k = buf.queried[i];
                const auto ku = static_cast<std::size_t>(k);
                if (tree.IsLeaf(ku)) {
                    MarkGroup(tree.group[ku], buf);
                } else {
                    buf.next.push_back(tree.left[ku]);
                    buf.next.push_back(tree.right[ku]);
                }
            }
        }
        std::swap(buf.frontier, buf.next);
    }
    return tested;
}

} // namespace nosp::x101
