#pragma once

// DepthAudit: Gate D, computed rather than judged
// (plan_partitioner_gradient_algorithm_depth.md Stage 2, Item 3; backlog
// `partitioner-gradient-algorithm-depth` sub-task `gate-d-depth-audit`).
//
// Pure computation over per-(cell, pair-slot) costs. A pair slot is one
// (entrant, rung); slots are ordered by entrant id then rung. Per workload, per
// depth level and pooled, the audit reports:
//   (a) pair oracle              per cell, best (entrant, rung)
//   (b) algorithm oracle at each entrant's best FIXED rung (one rung per entrant
//       over the whole input, then the per-cell entrant argmin)
//   (c) Phase 1 algorithm oracle at the default rungs
//   (d) best fixed pair          one (entrant, rung) for everything
//   (e) per-entrant depth spread share of cells whose best rung != the entrant's
//       best fixed rung
//
// Verdict (plan rule 1): depth is worth learning only if
// `1 - C(a)/C(b) >= 1 %` on at least 2 depth levels (the pooled row never
// counts as a level). Otherwise "fixed per-algorithm best rungs suffice", and the
// best fixed rungs of (b) are handed back to Phase 1. The Phase 1 -> Phase 2 gain
// `1 - C(a)/C(c)` is reported either way. Costs are summed per row; ties go to the
// lower slot / lower rung so output is deterministic.

#include "nosp/spatial/GradientTournament.hpp"

#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

/// One pair slot of the audit input.
struct DepthAuditSlot {
    std::uint16_t entrantId = 0;
    std::uint16_t rung = 0;       ///< Rung index within the entrant's ladder
    bool isDefaultRung = false;   ///< The Phase 1 setting of this entrant
    std::size_t memoryBytes = 0;  ///< Optional, reported in the Markdown only
};

/// One cell's costs: `cost[slot]`, `slot` indexing `DepthAuditInput::slots`.
/// A non-finite cost never wins (a rejected pair).
struct DepthAuditCell {
    std::int32_t depthLevel = 0;  ///< Camera-distance level
    std::uint32_t poseId = 0;
    std::vector<double> cost;
};

struct DepthAuditInput {
    std::string name;             ///< Variant / dataset label
    GradientWorkload workload = GradientWorkload::RayTraversal;
    std::vector<DepthAuditSlot> slots;
    std::vector<DepthAuditCell> cells;
};

struct DepthAuditConfig {
    double worthLearningPct = 1.0;   ///< Gain needed on a level for it to count
    std::uint32_t minLevels = 2;     ///< Levels that must reach it
};

struct DepthAuditRow {
    std::int32_t depthLevel = kPooledDepthLevel;
    std::uint64_t cells = 0;
    /// Cells left out of every cost sum because (a), (b), (c) or (d) was not
    /// finite there (every slot of that row rejected): summing the finite ones
    /// only would compare A and B over different cells.
    std::uint64_t cellsSkippedNonFinite = 0;
    double costA = 0.0;              ///< (a) pair oracle
    double costB = 0.0;              ///< (b) oracle at per-entrant best fixed rungs
    double costC = 0.0;              ///< (c) Phase 1 oracle at default rungs
    double costD = 0.0;              ///< (d) best fixed pair
    double gainDepthPct = 0.0;       ///< 100 * (1 - A/B)
    double gainPhase1Pct = 0.0;      ///< 100 * (1 - A/C)
    bool reachesThreshold = false;   ///< gainDepthPct >= worthLearningPct (levels only)
    /// (e): share of cells whose best rung of entrant v != v's best fixed rung;
    /// parallel to `DepthAuditResult::entrants`.
    std::vector<double> spread;
};

struct DepthAuditResult {
    std::vector<std::uint16_t> entrants;       ///< Distinct entrant ids, slot order
    std::vector<std::uint16_t> bestFixedRung;  ///< (b) rung per entrant, parallel to `entrants`
    std::uint16_t bestFixedPairSlot = 0;       ///< (d) slot
    std::vector<DepthAuditRow> rows;           ///< One per level (ascending), pooled row last
    std::uint32_t levelsReachingThreshold = 0;
    bool depthWorthLearning = false;
    std::string verdict;                       ///< "depth worth learning" / "fixed rungs suffice"
    bool valid = false;                        ///< False when the input had no usable cell
};

/// Run Gate D. Cells with a size-mismatched cost vector or with no finite cost are
/// skipped.
[[nodiscard]] DepthAuditResult RunDepthAudit(const DepthAuditInput& input,
                                             const DepthAuditConfig& config = {});

[[nodiscard]] std::string DepthAuditMarkdown(const DepthAuditInput& input,
                                             const DepthAuditResult& result);

[[nodiscard]] std::string DepthAuditJson(const DepthAuditInput& input,
                                         const DepthAuditResult& result);

} // namespace nosp::spatial
