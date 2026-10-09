// CullScratch sizing (plan_partitioner_gradient.md Stage 1 Item 2).
//
// The only allocating entry point of the counted culling path. Everything
// `QueryCountedTree` does afterwards writes into the reservation, so a query is
// allocation-free once `Reserve` has run at build time.

#include "nosp/spatial/CountedFrustumQuery.hpp"

namespace nosp::spatial {

void CullScratch::Reserve(const CountedTree& tree, std::size_t objectCount) {
    // Same upper bound as the ray-side scratch: this module owns the culling
    // kernel, so it may not assume the ray-side reservation exists.
    stack.assign(tree.nodes.size() + 2, 0u);

    // Mailbox stamps, one per object id. Epoch 0 is "never tested"; the kernel
    // starts at 1 so a freshly reserved buffer tests every object once.
    stamp.assign(objectCount, 0u);
    epoch = 1;
}

bool CullScratch::IsReservedFor(const CountedTree& tree, std::size_t objectCount) const noexcept {
    // An undersized stack makes the kernel visit the first child only (a silent
    // undercount); an undersized `stamp` makes it refuse the query outright
    // (empty result). Both are caller bugs, so both are checked here.
    return stack.size() >= tree.nodes.size() + 2 && stamp.size() >= objectCount;
}

} // namespace nosp::spatial
