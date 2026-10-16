#pragma once

// CullQueryStats: the one counter record of the conservative cull queries.
// Filled by U2 `SurfacePrunedQuery::Query` / `QueryMasked` (SurfacePrunedQuery.hpp)
// and by U4 `DirectionalVisibilityEnvelope::Query` (DirectionalVisibilityEnvelope.hpp),
// so the two queries compare field by field (G-U4: query time against U2, node
// and resolution counts). Every field has the same name and unit in both; a field
// one query cannot produce stays 0, and its comment says which.
//
// Counts are per query. "Eval" is one dot product of the query's own bound: a U2
// row value (SurfacePrunedQuery::RowValue) or a U4 envelope value (EnvelopeUpper).
// Callers sum queries with operator+=. Trivially copyable, no heap members.

#include <cstdint>
#include <type_traits>

namespace nosp::spatial {

struct CullQueryStats {
    /// Nodes popped from the traversal stack (the frustum test included).
    std::uint32_t nodesVisited = 0;
    /// Node-level bound evaluations: one per frustum-passing node whose test ran.
    /// U2 skips nodes under an accepted ancestor; U4 has no accept and tests all.
    std::uint32_t nodeEvals = 0;
    /// Leaf-unit evaluations: one per frustum-passing unit whose own test ran.
    std::uint32_t unitEvals = 0;
    /// Extra node-bound dot products of the U2 NodeDeviation bound. 0 for the U2
    /// Lipschitz bound and for U4 (its node envelope is the bound itself).
    std::uint32_t boundEvals = 0;
    /// Nodes, internal or leaf, whose whole subtree the node test dropped.
    std::uint32_t subtreesPruned = 0;
    /// Nodes whose whole subtree skipped unit tests (U2 only; 0 for U4).
    std::uint32_t subtreesAccepted = 0;
    /// Units under pruned INTERNAL nodes.
    std::uint32_t unitsPrunedInternal = 0;
    /// Units under accepted INTERNAL nodes (U2 only; 0 for U4).
    std::uint32_t unitsAcceptedInternal = 0;
    /// Units under pruned LEAF nodes.
    std::uint32_t unitsPrunedLeaf = 0;
    /// Frustum-passing leaf units rejected by their own test.
    std::uint32_t unitsPrunedAtUnit = 0;
    /// Units written to the output span.
    std::uint32_t unitsOut = 0;
    /// Subtrees dropped by the depth cap of the fixed traversal stack. Must stay 0.
    std::uint32_t stackOverflows = 0;
    /// Output span too small, so units were lost (U4 only; U2 sizes its output
    /// to the unit count and never truncates).
    bool truncated = false;

    void Reset() noexcept { *this = CullQueryStats{}; }

    /// Units decided by an INTERNAL node's bound: pruned or accepted.
    [[nodiscard]] std::uint32_t UnitsResolvedAbove() const noexcept {
        return unitsPrunedInternal + unitsAcceptedInternal;
    }

    CullQueryStats& operator+=(const CullQueryStats& o) noexcept {
        nodesVisited += o.nodesVisited;
        nodeEvals += o.nodeEvals;
        unitEvals += o.unitEvals;
        boundEvals += o.boundEvals;
        subtreesPruned += o.subtreesPruned;
        subtreesAccepted += o.subtreesAccepted;
        unitsPrunedInternal += o.unitsPrunedInternal;
        unitsAcceptedInternal += o.unitsAcceptedInternal;
        unitsPrunedLeaf += o.unitsPrunedLeaf;
        unitsPrunedAtUnit += o.unitsPrunedAtUnit;
        unitsOut += o.unitsOut;
        stackOverflows += o.stackOverflows;
        truncated = truncated || o.truncated;
        return *this;
    }
};

static_assert(std::is_trivially_copyable_v<CullQueryStats>);

/// Cross-query sums of CullQueryStats, in 64 bits so a large run cannot wrap the
/// 32-bit per-query fields. Per-query counts stay CullQueryStats.
struct CullQueryTotals {
    std::uint64_t nodesVisited = 0;
    std::uint64_t nodeEvals = 0;
    std::uint64_t unitEvals = 0;
    std::uint64_t boundEvals = 0;
    std::uint64_t subtreesPruned = 0;
    std::uint64_t subtreesAccepted = 0;
    std::uint64_t unitsPrunedInternal = 0;
    std::uint64_t unitsAcceptedInternal = 0;
    std::uint64_t unitsPrunedLeaf = 0;
    std::uint64_t unitsPrunedAtUnit = 0;
    std::uint64_t unitsOut = 0;
    std::uint64_t stackOverflows = 0;

    /// Adds one query's counters. The truncated flag is not summed (see CullQueryStats).
    void Add(const CullQueryStats& s) noexcept {
        nodesVisited += s.nodesVisited;
        nodeEvals += s.nodeEvals;
        unitEvals += s.unitEvals;
        boundEvals += s.boundEvals;
        subtreesPruned += s.subtreesPruned;
        subtreesAccepted += s.subtreesAccepted;
        unitsPrunedInternal += s.unitsPrunedInternal;
        unitsAcceptedInternal += s.unitsAcceptedInternal;
        unitsPrunedLeaf += s.unitsPrunedLeaf;
        unitsPrunedAtUnit += s.unitsPrunedAtUnit;
        unitsOut += s.unitsOut;
        stackOverflows += s.stackOverflows;
    }

    /// Units decided by an INTERNAL node's bound: pruned or accepted.
    [[nodiscard]] std::uint64_t UnitsResolvedAbove() const noexcept {
        return unitsPrunedInternal + unitsAcceptedInternal;
    }
};

} // namespace nosp::spatial
