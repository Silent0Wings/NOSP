#pragma once

// PairPruner: choose which (entrant, rung) pair structures to keep cached at
// runtime (plan_partitioner_gradient_algorithm_depth.md section 1.3 item 4,
// Stage 1 Item 5, Stage 2 Item 4; backlog sub-task `pair-pruner`).
//
// A pair covers a cell when its cost <= cell oracle cost * (1 + tolerance). The
// pruner runs greedy max coverage, reports the coverage curve against cumulative
// cached memory, and suggests the Kneedle knee (`KneedleKnee` from
// RetentionMatrix.hpp, the same rule `cached-partition-buckets` uses for planes).
//
// Fit on a training split only: the API takes the training cell indices and
// never reads any other cell, so held-out cells cannot influence the selection.
// Held-out quality of a chosen subset is measured separately with
// `EvaluatePairSubset`.
//
// Input is a plain cost table (not the not-yet-existing `.nospgrad` v2 view):
// the caller flattens `cost(cell, slot)` row-major. Non-finite costs never cover.

#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>
#include <vector>

namespace nosp::spatial {

struct PairCostTable {
    std::span<const double> costs;                 ///< [cellCount x slotCount], row-major
    std::uint32_t cellCount = 0;
    std::uint32_t slotCount = 0;
    std::span<const std::size_t> slotMemoryBytes;  ///< [slotCount]; empty = all zero

    [[nodiscard]] double Cost(std::uint32_t cell, std::uint32_t slot) const noexcept {
        return costs[static_cast<std::size_t>(cell) * slotCount + slot];
    }
};

struct PrunePoint {
    std::uint32_t k = 0;            ///< Pairs kept (greedy prefix length)
    float coverage = 0.0f;          ///< Share of evaluated cells covered within tolerance
    float meanRegret = 0.0f;        ///< Mean (best kept / oracle - 1) over evaluated cells
    std::size_t memoryBytes = 0;    ///< Cumulative cached memory of the k kept pairs
};

struct PruneResult {
    std::vector<std::uint16_t> keptSlots;  ///< Greedy pick order; the subset at k is the prefix
    std::vector<PrunePoint> curve;         ///< curve[i].k == i + 1; coverage is non-decreasing
    std::uint32_t kneeK = 0;               ///< Kneedle knee (1-based k); 0 when the curve is empty
    std::optional<std::uint32_t> fullCoverageK; ///< Smallest k covering every fit cell
    std::uint32_t fitCells = 0;            ///< Training cells with a finite oracle
};

/// Greedy fit over \p trainCells only. Gain ties go to the lower slot.
/// Stops at \p kMax pairs, at the slot count, or once every fit cell is covered.
/// @throws std::invalid_argument for an empty \p trainCells, an index outside the
///         table, a mismatched table size, or a cell set with no finite oracle.
[[nodiscard]] PruneResult PrunePairs(const PairCostTable& table,
                                     std::span<const std::uint32_t> trainCells,
                                     float tolerance = 0.01f, std::uint32_t kMax = 64);

struct SubsetEvaluation {
    std::uint32_t cells = 0;       ///< Cells with a finite oracle
    float coverage = 0.0f;
    float meanRegret = 0.0f;
    double oracleCost = 0.0;       ///< Sum of per-cell oracle over all pairs
    double subsetCost = 0.0;       ///< Sum of per-cell best over the subset (the realistic ceiling)
    std::size_t memoryBytes = 0;
};

/// Quality of a fixed subset over \p cells (e.g. the held-out split).
[[nodiscard]] SubsetEvaluation EvaluatePairSubset(const PairCostTable& table,
                                                  std::span<const std::uint16_t> subset,
                                                  std::span<const std::uint32_t> cells,
                                                  float tolerance = 0.01f);

} // namespace nosp::spatial
