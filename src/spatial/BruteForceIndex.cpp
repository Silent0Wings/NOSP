// BruteForceIndex — ground-truth oracle backend of the baseline static
// partitioner suite (.ignore/implementation/plan_baseline_static_partitioner.md
// §3-§4; acceptance: tests/spatial/test_baseline_static_partitioner.cpp T1-T7).
//
// Algorithm (plan §4.1): for every stored box run the shared p-vertex
// Frustum::Intersects and collect the hits; ids are scanned in ascending
// order and the result is sorted before returning (todo L415), so raw output
// is already ascending and set-equal to the oracle by construction.
//
// Contract details honored here:
//   * Query clear()s the caller's vector, allocates NOTHING itself (no
//     reserve — output capacity belongs to the caller; T4 pre-reserves
//     kFrusta and measures zero operator-new hits after one warm-up), and
//     never throws.
//   * Update(id) with id >= N is silently ignored (T7); otherwise the box
//     is replaced in place — the "direct" semantics documented in Name().
//   * Build({}) yields an empty index whose MemoryUsage() is 0; otherwise
//     MemoryUsage() reports the reserved capacity of boxes_ (the one buffer
//     this backend owns). Queries never change capacity (T5).
//
// Repo rule R6: plain POD math only — zero raylib function calls in this
// file (types via nosp/Core.hpp only).

#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <cstddef>
#include <span>
#include <vector>

namespace nosp::spatial {

BruteForceIndex::BruteForceIndex(const PartitionConfig& /*cfg*/) {
    // Plan §3: the ctor signature is uniform across the four backends; the
    // oracle itself has no tunables (a flat box array), so cfg is accepted
    // and intentionally unused. Cell/depth/bin knobs belong to the other
    // adapters.
}

void BruteForceIndex::Build(std::span<const BoundingBox> objects) {
    // Build replaces the index wholesale; heap use here is Build-time only,
    // which the zero-alloc Query contract (T4) explicitly allows.
    boxes_.assign(objects.begin(), objects.end());
    if (objects.empty()) {
        // Degenerate Build({}): release reserved memory so a rebuilt-empty
        // instance reports MemoryUsage() == 0 exactly like a fresh one (T5).
        std::vector<BoundingBox>().swap(boxes_);
    }
}

void BruteForceIndex::Update(std::size_t id, const BoundingBox& bounds) {
    if (id >= boxes_.size()) return; // id >= N ignored (plan §3 / T7)
    boxes_[id] = bounds;             // "direct": replace in the array
}

void BruteForceIndex::Query(const Frustum& frustum,
                            std::vector<std::size_t>& visibleOutput) const {
    // Replace semantics: the caller reuses one output vector across queries
    // and backends, and clear() keeps its capacity (suite contract, T4).
    visibleOutput.clear();
    if (boxes_.empty()) return;

    // Linear p-vertex test over every box — the oracle itself (plan §4.1).
    const std::size_t count = boxes_.size();
    for (std::size_t id = 0; id < count; ++id) {
        if (frustum.Intersects(boxes_[id])) {
            visibleOutput.push_back(id);
        }
    }
    // Ascending by construction (ids scanned in order); sorted explicitly so
    // the contract survives any future change of scan order. std::sort is
    // in-place — zero heap allocations (T4).
    std::sort(visibleOutput.begin(), visibleOutput.end());
}

std::size_t BruteForceIndex::MemoryUsage() const {
    // Reserved capacity of the only buffer this backend owns (header: boxes_
    // capacity is sized in Build and never grows afterwards). Fresh and
    // Build({}) instances report 0; queries never change it (plan §3 / T5).
    return boxes_.capacity() * sizeof(BoundingBox);
}

const char* BruteForceIndex::Name() const noexcept {
    // Update semantics tag (plan §3 table, T6): "direct" = Update replaces
    // the box in place; no re-bucketing exists because there are no buckets.
    return "brute-force(direct)";
}

} // namespace nosp::spatial
