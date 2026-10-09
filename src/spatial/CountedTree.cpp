// CountedTree scratch sizing (plan_per_view_structure_selection.md Stage 1
// Item 1).
//
// This is the ONLY allocating entry point of the counted ray path. It runs at
// build time, once per worker; `TraverseCountedTree` afterwards only writes
// into the reserved storage, which is what makes the per-pose trace provably
// allocation-free (`NOSP_EXPECT_NO_ALLOC` in the tests).

#include "nosp/spatial/CountedTree.hpp"

#include <algorithm>

namespace nosp::spatial {

void CountedScratch::Reserve(const CountedTree& tree) {
    // Upper bound on the traversal stack: a malformed tree cannot push more
    // than every node once, plus the two slots a binary node adds before its
    // children are popped. Sizing to the bound (never to the measured depth)
    // means no legal tree can exceed the reservation.
    const std::size_t stackSlots = tree.nodes.size() + 2;
    stack.assign(stackSlots, 0u);

    // Child ordering buffer: the widest node in the tree, at least 2 so the
    // binary path never falls back. Measured from the tree rather than taken
    // from `maxChildren`, because a mis-declared `maxChildren` would otherwise
    // silently degrade ordering instead of being caught by the tree validator.
    std::size_t widest = 2;
    for (const CountedNode& node : tree.nodes) {
        if (node.childCount > widest) widest = node.childCount;
    }
    childOrder.assign(widest, std::pair<float, std::uint32_t>{ 0.0f, 0u });
}

bool CountedScratch::IsReservedFor(const CountedTree& tree) const noexcept {
    if (stack.size() < tree.nodes.size() + 2) return false;
    std::size_t widest = 2;
    for (const CountedNode& node : tree.nodes) {
        if (node.childCount > widest) widest = node.childCount;
    }
    return childOrder.size() >= widest;
}

} // namespace nosp::spatial
