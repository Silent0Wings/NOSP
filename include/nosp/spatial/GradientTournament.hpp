#pragma once

// GradientTournament — Gate 1, computed rather than judged
// (plan_partitioner_gradient.md Stage 2, Item 5; variant A's "Done When").
//
// Gate 1 runs BEFORE any training and its job is to answer two questions with
// numbers: is there anything to learn, and which variant loses.
//
// The rules are mechanical on purpose:
//   1. a (variant, workload) pair is NOTHING TO LEARN when its net oracle gain
//      is under the threshold on EVERY depth level;
//   2. per workload, the variant with the lowest pooled net gain is dropped
//      (ties -> the one with the higher memory is dropped);
//   3. a variant dropped under both workloads is closed with its numbers kept;
//   4. the workload whose best surviving variant has the higher pooled net gain
//      is written as the recommendation;
//   5. if every pair is NOTHING TO LEARN, the report says so plainly: per-view
//      structure switching has no value on this mesh under either workload, and
//      that is a valid closing result, not a failure to produce one.
//
// Rule 2 needs at least two variants to compare. With one variant present it has
// nothing to drop, so it does not fire; a lone variant is kept or dropped by
// rule 1 alone. That is stated here because "the worst variant is dropped" read
// literally would drop the only variant and report an empty tournament.
//
// The GLOBAL BEST is the single structure with the lowest total cost over the
// whole dataset, per workload: that is the status quo (one cached structure for
// every view, no layout overhead) that any variant must beat. The gain is
// `1 - C_oracle(variant) / C_globalBest`, where `C_oracle` includes the
// variant's own dispatch overhead. Gross (overhead excluded) is reported beside
// net so the price of a decomposition is visible instead of implied.

#include "nosp/spatial/PartitionerGradientLabeler.hpp"

#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

/// `-1` marks the pooled row.
inline constexpr std::int32_t kPooledDepthLevel = -1;

struct TournamentRow {
    std::string variant;
    GradientWorkload workload = GradientWorkload::RayTraversal;
    std::int32_t depthLevel = kPooledDepthLevel;

    double oracleCost = 0.0;
    double globalBestCost = 0.0;
    double netGainPct = 0.0;
    double grossGainPct = 0.0;
    double viewDependenceIndex = 0.0;
    double flatShare = 0.0;
    std::uint16_t globalBestSlot = 0;
    std::uint64_t poses = 0;
    std::uint64_t cells = 0;
    std::size_t memoryBytes = 0;
};

/// One variant's collected dataset, as the tournament consumes it.
struct TournamentVariant {
    std::string name;
    std::uint32_t cellCount = 0;
    std::uint32_t slotCount = 0;
    std::size_t memoryBytes = 0;
    std::span<const std::string> slotLabels;
    std::span<const GradientPoseRecord> records;
    GradientConfig config{};

    /// Optional whole-view baseline: variant A's records over the SAME poses (same
    /// order) and the SAME bucket. When set, the global best is taken from it — one
    /// structure on the whole mesh with no layout overhead, which is the plan's
    /// definition (§1.3). Without it, the global best is summed over this
    /// variant's own cells, which for a decomposition that repeats work (variant C)
    /// would carry the decomposition's own overhead into the baseline and hide it.
    /// Ignored when its size differs from `records` (the caller validates poses).
    std::span<const GradientPoseRecord> baseline;
    std::uint32_t baselineCellCount = 1;
};

/// One (variant, workload) pair's outcome.
struct PairOutcome {
    std::string variant;
    GradientWorkload workload = GradientWorkload::RayTraversal;
    bool nothingToLearn = false;
    bool dropped = false;
    double pooledNetGainPct = 0.0;
};

struct Gate1Result {
    std::vector<TournamentRow> rows;
    std::vector<PairOutcome> outcomes;
    std::string recommendation;  ///< Workload name, or "none"
    bool allNothingToLearn = false;
};

[[nodiscard]] std::string_view WorkloadName(GradientWorkload workload) noexcept;

/// Run Gate 1 over one or more variants.
///
/// \param nothingToLearnPct net gain below this on EVERY depth level means the
///        pair has nothing to learn (plan default 1%).
/// \param flatPct a cell counts as "flat" when the oracle beats the global best
///        by less than this (plan default 0.5%).
[[nodiscard]] Gate1Result RunGate1(std::span<const TournamentVariant> variants,
                                   double nothingToLearnPct = 1.0,
                                   double flatPct = 0.5);

/// Render the rows as a Markdown table (the Gate 1 artifact).
[[nodiscard]] std::string Gate1Markdown(std::span<const TournamentVariant> variants,
                                        const Gate1Result& result);

/// Render the rows + outcomes as JSON (the machine-readable Gate 1 artifact).
[[nodiscard]] std::string Gate1Json(std::span<const TournamentVariant> variants,
                                    const Gate1Result& result);

} // namespace nosp::spatial
