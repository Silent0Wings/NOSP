#pragma once

// Shared FlatBVH layout-contract validator (backlog
// `flatbvh-layout-contract-validator`).
//
// The contract lives on BvhNode in TraversalKernel.hpp:
//   count > 0  -> leaf: primitives [leftOrFirst, leftOrFirst + count)
//   count == 0 -> internal: left child at leftOrFirst, right at leftOrFirst + 1
//
// TraverseRay reads the right child at leftOrFirst + 1 unconditionally, so a
// builder that stores it anywhere else (e.g. after the whole left subtree, at
// leftOrFirst + subtreeSize(left)) does not crash: traversal silently skips
// whole subtrees and undercounts box/triangle tests. This header turns that
// silent undercount into a loud test failure.
//
// Test/validation helper only: it allocates its visited/seen arrays, so it
// must NOT be called inside NOSP_EXPECT_NO_ALLOC-gated regions or any
// production hot path.

#include "nosp/spatial/TraversalKernel.hpp"

#include <cstdint>
#include <initializer_list>
#include <vector>

namespace nosp::spatial {

/// First contract violation found by CheckFlatBVHLayout (None = valid).
enum class FlatBvhLayoutError : std::uint8_t {
    None = 0,
    EmptyTreeWithPrimitives, ///< nodes empty but triCount or primIndices non-zero
    PrimIndexCountMismatch,  ///< primIndices.size() != triCount
    ChildOutOfBounds,        ///< internal node: leftOrFirst + 1 >= nodes.size()
    NodeReachedTwice,        ///< a node is reachable along two root paths (DAG / cycle)
    NodeUnreachable,         ///< a node is never reached from the root
    LeafRangeOutOfBounds,    ///< leaf: leftOrFirst + count > primIndices.size()
    PrimSlotCoveredTwice,    ///< two reachable leaves overlap in primIndices
    PrimSlotUncovered,       ///< a primIndices slot belongs to no reachable leaf
    PrimIndexOutOfRange,     ///< primIndices value >= triCount
    PrimIndexDuplicated,     ///< a triangle index appears in more than one slot
};

/// Stable short name for diagnostics.
[[nodiscard]] inline const char* FlatBvhLayoutErrorName(FlatBvhLayoutError e) noexcept {
    switch (e) {
        case FlatBvhLayoutError::None:                    return "None";
        case FlatBvhLayoutError::EmptyTreeWithPrimitives: return "EmptyTreeWithPrimitives";
        case FlatBvhLayoutError::PrimIndexCountMismatch:  return "PrimIndexCountMismatch";
        case FlatBvhLayoutError::ChildOutOfBounds:        return "ChildOutOfBounds";
        case FlatBvhLayoutError::NodeReachedTwice:        return "NodeReachedTwice";
        case FlatBvhLayoutError::NodeUnreachable:         return "NodeUnreachable";
        case FlatBvhLayoutError::LeafRangeOutOfBounds:    return "LeafRangeOutOfBounds";
        case FlatBvhLayoutError::PrimSlotCoveredTwice:    return "PrimSlotCoveredTwice";
        case FlatBvhLayoutError::PrimSlotUncovered:       return "PrimSlotUncovered";
        case FlatBvhLayoutError::PrimIndexOutOfRange:     return "PrimIndexOutOfRange";
        case FlatBvhLayoutError::PrimIndexDuplicated:     return "PrimIndexDuplicated";
    }
    return "Unknown";
}

/// Checks \p bvh against the kernel layout contract for \p triCount input
/// triangles and returns the first violation (None = valid):
///   (a) a DFS from node 0 reaches every node exactly once (no node shared by
///       two parents, no cycle, no orphan);
///   (b) every internal node's children are leftOrFirst and leftOrFirst + 1
///       (the ONLY indices TraverseRay ever reads), both < nodes.size();
///   (c) the reachable leaves' ranges partition primIndices exactly, and
///       primIndices is a permutation of [0, triCount).
///
/// Empty-tree rule: an empty node array is valid only when triCount == 0 and
/// primIndices is empty (SplitConstrainedBuilder's empty-input output; the
/// kernel short-circuits on it). Any non-empty tree must have nodes[0] as root.
///
/// Allocates (visited/seen arrays): call it outside allocation-gated regions.
[[nodiscard]] inline FlatBvhLayoutError CheckFlatBVHLayout(const FlatBVH& bvh,
                                                           std::uint32_t triCount) {
    if (bvh.nodes.empty()) {
        return (triCount == 0 && bvh.primIndices.empty())
                   ? FlatBvhLayoutError::None
                   : FlatBvhLayoutError::EmptyTreeWithPrimitives;
    }
    if (bvh.primIndices.size() != triCount) return FlatBvhLayoutError::PrimIndexCountMismatch;

    const std::size_t nodeCount = bvh.nodes.size();
    std::vector<std::uint8_t> nodeSeen(nodeCount, 0);
    std::vector<std::uint8_t> slotSeen(bvh.primIndices.size(), 0);
    std::vector<std::uint32_t> stack;
    stack.reserve(64);
    stack.push_back(0);
    nodeSeen[0] = 1;
    std::size_t visited = 0;

    // (a) + (b) + leaf-range half of (c): every node is marked when it is
    // first referenced, so a second reference (shared child, back edge to an
    // ancestor or to the root) is caught before it is walked again.
    while (!stack.empty()) {
        const std::uint32_t idx = stack.back();
        stack.pop_back();
        ++visited;
        const BvhNode& node = bvh.nodes[idx];

        if (node.count == 0) {
            const std::uint64_t left = node.leftOrFirst;
            const std::uint64_t right = left + 1u;
            if (right >= nodeCount) return FlatBvhLayoutError::ChildOutOfBounds;
            for (const std::uint64_t child : { left, right }) {
                if (nodeSeen[static_cast<std::size_t>(child)] != 0) {
                    return FlatBvhLayoutError::NodeReachedTwice;
                }
                nodeSeen[static_cast<std::size_t>(child)] = 1;
                stack.push_back(static_cast<std::uint32_t>(child));
            }
        } else {
            const std::uint64_t end = static_cast<std::uint64_t>(node.leftOrFirst) + node.count;
            if (end > bvh.primIndices.size()) return FlatBvhLayoutError::LeafRangeOutOfBounds;
            for (std::uint64_t p = node.leftOrFirst; p < end; ++p) {
                std::uint8_t& slot = slotSeen[static_cast<std::size_t>(p)];
                if (slot != 0) return FlatBvhLayoutError::PrimSlotCoveredTwice;
                slot = 1;
            }
        }
    }
    if (visited != nodeCount) return FlatBvhLayoutError::NodeUnreachable;

    // (c) remainder: every slot is owned by some reachable leaf ...
    for (const std::uint8_t s : slotSeen) {
        if (s == 0) return FlatBvhLayoutError::PrimSlotUncovered;
    }
    // ... and the slot contents are a permutation of [0, triCount).
    std::vector<std::uint8_t> primSeen(triCount, 0);
    for (const std::uint32_t prim : bvh.primIndices) {
        if (prim >= triCount) return FlatBvhLayoutError::PrimIndexOutOfRange;
        if (primSeen[prim] != 0) return FlatBvhLayoutError::PrimIndexDuplicated;
        primSeen[prim] = 1;
    }
    return FlatBvhLayoutError::None;
}

/// Boolean form for test gates: true when \p bvh honours the full layout
/// contract for \p triCount triangles (see CheckFlatBVHLayout). Callers that
/// need diagnostics use CheckFlatBVHLayout + FlatBvhLayoutErrorName and print
/// their own suite-side tag.
[[nodiscard]] inline bool ValidateFlatBVH(const FlatBVH& bvh, std::uint32_t triCount) {
    return CheckFlatBVHLayout(bvh, triCount) == FlatBvhLayoutError::None;
}

} // namespace nosp::spatial
