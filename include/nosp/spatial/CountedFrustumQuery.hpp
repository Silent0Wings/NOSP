#pragma once

// Counted frustum query — the ONE culling kernel (plan_partitioner_gradient.md
// Stage 1 Item 2, Stage 2 Item 1).
//
// Rules this header exists to enforce:
//   * ONE counter per workload. Ray costs come from `TraverseCountedTree`;
//     culling costs come from `QueryCountedTree`. A layout never increments a
//     counter — it only splits frusta into sub-frusta and is charged for the
//     extra work through this same kernel.
//   * Shared intersection math. Every node box and every object box is tested
//     with `Frustum::Intersects` (`SpatialIndex.hpp`). No second AABB-frustum
//     test exists anywhere in the engine.
//   * Oracle parity. For every structure the visible object set equals
//     `BruteForceIndex::Query` on the same frustum. A structure choice changes
//     cost, never correctness.
//   * No "fully inside" shortcut in v1: a node whose box is entirely inside the
//     frustum still descends, so every backend is charged by one rule. A
//     shortcut variant would be a separately named rule, never a silent
//     optimisation of this one.
//   * Zero allocation per query: stack and mailbox are sized by
//     `CullScratch::Reserve` at build time.

#include "nosp/Core.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Deterministic culling counters. `visible` is the size of the returned set.
struct CullStats {
    std::uint64_t nodeTests = 0;
    std::uint64_t objectTests = 0;
    std::uint64_t visible = 0;
};

/// Composite culling cost C = Cn*nodeTests + Co*objectTests. Defaults match the
/// ray side's neutral weights; the labeler stores the weights it used so the
/// ratio can be swept at train time without recollecting.
[[nodiscard]] inline double CompositeCullCost(const CullStats& stats,
                                              double cn = 1.0,
                                              double co = 1.0) noexcept {
    return cn * static_cast<double>(stats.nodeTests) +
           co * static_cast<double>(stats.objectTests);
}

/// Per-worker culling scratch, sized once and never resized inside a query.
///
/// `stamp` is the per-query mailbox: an object id carries the `epoch` of the
/// query that last tested it, so overlapping leaves (spatial splits) test a
/// given object at most once per query. Without it a structure would be charged
/// twice for one object and a tree with duplicated leaves would look worse than
/// the same tree with unique leaves, which would be a measurement artefact.
struct CullScratch {
    std::vector<std::uint32_t> stack;   ///< Traversal stack
    std::vector<std::uint32_t> stamp;   ///< Per object id, mailbox epoch
    std::uint32_t epoch = 0;            ///< Current query epoch; 0 is reserved

    /// Allocate for \p tree over \p objectCount objects. Call once at build.
    void Reserve(const CountedTree& tree, std::size_t objectCount);

    /// True when this scratch can query \p tree over \p objectCount objects
    /// without hitting the reservation guard. See
    /// `CountedScratch::IsReservedFor` for why an under-reserved scratch is
    /// worse than a crash: it silently undercounts.
    [[nodiscard]] bool IsReservedFor(const CountedTree& tree, std::size_t objectCount) const noexcept;
};

/// Counted frustum query over an exported `CountedTree`.
///
/// Visits exactly the nodes whose boxes the frustum intersects, then exact-tests
/// each leaf object box once per query (mailbox). Every object that appears in
/// at least one leaf is considered, so the returned set equals
/// `BruteForceIndex::Query` for any tree that covers all objects.
///
/// The visible ids are written to `visibleOut[0 .. visibleCount)` in ASCENDING
/// order (in-place sort of the collected prefix, no allocation), matching the
/// oracle's ordering so callers can compare sets directly.
///
/// \tparam Count  true = count node/object tests; false = counters
///                `if constexpr`-eliminated.
/// \param  scratch must have been `Reserve`d for this tree and object count.
/// \param  visibleOut capacity bounds the result: overflow is reported by
///         `visibleCount` staying at the capacity, never by writing past it.
///         `visibleOut.size() == objectBoxes.size()` is the intended sizing (every
///         object is visible at most once per query). A SMALLER buffer is memory
///         safe — it silently TRUNCATES and reports the capacity instead, which is
///         a wrong answer with no diagnostic, so size it to the object count.
/// \param  stats optional; `stats->visible` is set to the returned count.
///
/// MAILBOX CONTRACT (the one thing a caller can get wrong silently): `scratch.stamp`
/// must cover every object id in `objectBoxes`. `CullScratch::Reserve` sizes it
/// from `objectCount`, so this only fails when a scratch is reused over a LARGER
/// object span than it was reserved for. Such a query is REFUSED: it returns
/// `visibleCount == 0` and all-zero stats, exactly like a never-reserved stack.
/// Degrading instead (running without the mailbox) was measured to be wrong, not
/// merely expensive: an object reachable from two leaves is tested twice AND
/// reported twice, and with `visibleOut` sized to the object count the duplicate
/// pushes a real visible object out of the buffer (3 objects, object 0 in both
/// leaves: `0 0 2` instead of `0 1 2`). Assert `IsReservedFor(tree, objectCount)`
/// when a scratch is shared across object spans; the `tree_mailbox` test pins
/// both the reserved and the under-reserved case.
template <bool Count>
void QueryCountedTree(const CountedTree& tree,
                      std::span<const BoundingBox> objectBoxes,
                      const Frustum& frustum,
                      CullScratch& scratch,
                      std::span<std::uint32_t> visibleOut,
                      std::uint32_t& visibleCount,
                      CullStats* stats = nullptr) noexcept {
    visibleCount = 0;
    if (stats) *stats = CullStats{};
    if (tree.nodes.empty()) return;

    auto& stack = scratch.stack;
    const std::size_t stackCap = stack.size();
    if (stackCap == 0) return; // Reserve() was never called: caller bug
    // Under-reserved mailbox: refuse rather than return duplicated / truncated
    // ids (see MAILBOX CONTRACT above). Memory safety does not depend on this.
    if (scratch.stamp.size() < objectBoxes.size()) return;

    // Mailbox epoch: 0 is reserved so a fresh buffer of zeros tests every
    // object once. Wrapping is handled by clearing the stamps lazily.
    if (scratch.epoch == 0) scratch.epoch = 1;
    std::uint32_t epoch = scratch.epoch;
    ++epoch;
    if (epoch == 0) { // wrapped: reset every stamp, then restart
        for (auto& s : scratch.stamp) s = 0;
        epoch = 1;
    }
    scratch.epoch = epoch;

    std::uint32_t sp = 0;
    stack[sp++] = 0;

    std::uint32_t outCount = 0;
    const std::uint32_t outCap = static_cast<std::uint32_t>(visibleOut.size());

    while (sp > 0) {
        const std::uint32_t idx = stack[--sp];
        if (idx >= tree.nodes.size()) continue; // malformed tree guard
        const CountedNode& node = tree.nodes[idx];

        if constexpr (Count) {
            if (stats) ++stats->nodeTests;
        }

        if (!frustum.Intersects(node.box)) continue;

        if (node.childCount == 0) {
            for (std::uint32_t k = 0; k < node.primCount; ++k) {
                const std::uint32_t primIdx = node.firstPrim + k;
                if (primIdx >= tree.primIndices.size()) break; // caller bug guard
                const std::uint32_t prim = tree.primIndices[primIdx];
                if (prim >= objectBoxes.size()) continue;
                if (scratch.stamp[prim] == epoch) continue; // already tested
                scratch.stamp[prim] = epoch;
                if constexpr (Count) {
                    if (stats) ++stats->objectTests;
                }
                if (!frustum.Intersects(objectBoxes[prim])) continue;
                if (outCount < outCap) {
                    visibleOut[outCount] = prim;
                    ++outCount;
                }
            }
            continue;
        }

        const std::uint32_t first = node.firstChild;
        if (first >= tree.nodes.size()) continue; // malformed tree guard
        const std::uint32_t avail = static_cast<std::uint32_t>(tree.nodes.size() - first);
        const std::uint32_t n = (node.childCount < avail) ? node.childCount : avail;
        if (sp + n > stackCap) {
            // Reserved stack too small: visit the first child only rather than
            // write past the buffer (mirrors the ray kernel's policy).
            stack[sp++] = first;
            continue;
        }
        for (std::uint32_t k = 0; k < n; ++k) stack[sp++] = first + k;
    }

    // Ascending order, in place: the oracle's set ordering.
    std::span<std::uint32_t> got(visibleOut.data(), outCount);
    std::sort(got.begin(), got.end());
    visibleCount = outCount;
    if (stats) stats->visible = outCount;
}

} // namespace nosp::spatial
