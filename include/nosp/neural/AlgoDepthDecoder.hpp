#pragma once

// AlgoDepthDecoder -- runtime pair decode for Model 5 (algorithm + split depth),
// backlog `partitioner-gradient-algorithm-depth` sub-task `model5-train-export-runtime`
// (plan_partitioner_gradient_algorithm_depth.md Stage 1 Item 4 / Stage 2 Item 6).
//
// Input per cell: `algorithm_logits[E]` and `rung_logits[E][R]` (the two heads of
// nosp_model5_algo_depth_*.onnx). Decode: entrant v = argmax algorithm_logits,
// rung r = argmax rung_logits[v]; the pair (v, r) maps to a pair slot through the
// ladder table. If that pair has no slot (a collapsed / masked rung) or its slot
// is not in the cached (pruned) subset, the decoder falls back to the CACHED pair
// with the highest joint probability p(v) * p(r | v) (log-softmax domain, so the
// masked -1e9 rungs of the graph carry ~0 mass) and counts the event.
//
// Rules: non-finite logits are treated as -inf; ties go to the lowest entrant /
// rung / slot; the decode never allocates and never throws after construction;
// a cell with no finite cached candidate reports `valid == false` (the caller
// holds its current slot). The graph already masks rungs beyond a ladder, the
// decoder only re-checks through the table.
//
// Not the Model 5 of idea 26 (SwapScheduler / model5_swap_scheduler): that is a
// different model; this file is only the algorithm-depth pair decoder.

#include <cstdint>
#include <span>
#include <vector>

namespace nosp::neural {

/// Ladder table: which pair slot a (entrant index, rung) is. `slotOf` is
/// `[entrantCount * rungMax]` row-major by entrant, -1 where the pair has no slot.
struct AlgoDepthLayout {
    std::uint32_t cellCount = 0;
    std::uint32_t entrantCount = 0;
    std::uint32_t rungMax = 0;
    std::vector<std::int32_t> slotOf;
};

struct AlgoDepthDecoded {
    bool valid = false;           ///< False: no usable cached candidate (hold)
    std::uint32_t entrant = 0;    ///< Entrant INDEX (not id) of the chosen pair
    std::uint32_t rung = 0;
    std::uint16_t slot = 0;       ///< Pair slot of (entrant, rung)
    bool uncached = false;        ///< The argmax pair was absent or not cached
};

class AlgoDepthDecoder {
public:
    /// \p cachedSlots: the pruned subset of pair slots held in memory; empty means
    /// every slot of the table is cached.
    /// \throws std::invalid_argument for zero dimensions, a `slotOf` of the wrong
    ///         size, a slot listed twice in the table, or a cached slot that is
    ///         not in the table.
    explicit AlgoDepthDecoder(AlgoDepthLayout layout, std::span<const std::uint16_t> cachedSlots = {});

    [[nodiscard]] std::uint32_t CellCount() const noexcept { return layout_.cellCount; }
    [[nodiscard]] std::uint32_t EntrantCount() const noexcept { return layout_.entrantCount; }
    [[nodiscard]] std::uint32_t RungMax() const noexcept { return layout_.rungMax; }

    /// One cell. \p algorithmLogits has `EntrantCount()` values, \p rungLogits
    /// `EntrantCount() * RungMax()` (entrant-major). A wrongly sized span gives an
    /// invalid result.
    [[nodiscard]] AlgoDepthDecoded DecodeCell(std::span<const float> algorithmLogits,
                                              std::span<const float> rungLogits) const noexcept;

    /// All cells: \p algorithmLogits `[C*E]`, \p rungLogits `[C*E*R]` (the ONNX
    /// outputs of one batch row), \p slotsOut `[C]`. Writes `slotsOut[c]` only for
    /// cells that decode validly (others keep their value) and returns the number
    /// of uncached decodes. A wrongly sized span decodes nothing and returns 0.
    [[nodiscard]] std::uint32_t DecodeAll(std::span<const float> algorithmLogits,
                                          std::span<const float> rungLogits,
                                          std::span<std::uint16_t> slotsOut) const noexcept;

private:
    AlgoDepthLayout layout_;
    std::vector<std::uint8_t> cachedPair_; ///< [E*R] 1 when the pair has a cached slot
};

} // namespace nosp::neural
