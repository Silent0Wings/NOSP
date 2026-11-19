#pragma once

// DepthLadder: per-entrant depth knob and rung ladder
// (plan_partitioner_gradient_algorithm_depth.md section 1.2, Stage 1 Item 1,
// Stage 2 Item 1; backlog `partitioner-gradient-algorithm-depth` sub-task
// `depth-ladders`).
//
// Each entrant gets ONE depth knob and a fixed ladder of rungs. A backend that
// exposes no knob is listed with exactly one rung and the reason; it is never
// given a substitute knob. Ladders here are the SWEEP: the labeler (not this
// header) builds one bucket slot per un-collapsed rung.
//
// Honest-measurement rules carried by this header:
//   * The EFFECTIVE depth is measured on the built CountedTree (max leaf depth
//     recomputed from the nodes), never assumed equal to the requested rung.
//   * Two consecutive rungs that build bit-identical trees collapse into one
//     slot (saturation); the collapse is recorded, not hidden.
//   * Entrants whose exporter is `Uncounted` today (octree, uniform grid,
//     k-d, R-tree, madmann91, tinybvh) keep their planned ladder, but their
//     rungs stay `measured == false`: nothing is claimed about their effective
//     depth.
//   * The default rung is the Phase 1 setting. For the entrants that are
//     exportable today it is bit-equal to the Phase 1 bucket slot (tested).
//   * Boundary rule: when the first/last rung wins on more than 5 % of cells the
//     ladder is extended at that end so a winner is never cut off by an
//     arbitrary range.

#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::spatial {

enum class DepthKnob : std::uint8_t { None = 0, MaxDepth = 1, FanOut = 2, GridLevel = 3 };

[[nodiscard]] std::string_view DepthKnobName(DepthKnob knob) noexcept;

struct DepthRung {
    std::uint16_t requested = 0;        ///< Knob value asked of the builder
    std::uint16_t effectiveDepth = 0;   ///< Measured max leaf depth (valid iff `measured`)
    bool collapsedIntoPrevious = false; ///< Built tree identical to the previous rung's
    bool measured = false;              ///< False when the entrant cannot be exported yet
};

struct EntrantLadder {
    std::uint16_t entrantId = 0;
    DepthKnob knob = DepthKnob::None;
    std::string reason;            ///< Why there is no knob (non-empty iff knob == None)
    std::string exportNote;        ///< Why rungs are unmeasured (empty when measured)
    std::vector<DepthRung> rungs;  ///< Ascending `requested`; one rung when knob == None
    std::uint16_t defaultRung = 0; ///< Index into `rungs` = the Phase 1 setting

    /// Rungs that get a bucket slot (not collapsed into their predecessor).
    [[nodiscard]] std::uint32_t SlotRungCount() const noexcept;
};

/// One ladder per frozen entrant id, in `EntrantId` order (index == entrant id).
/// `cfg.maxDepth` selects the default rung of MaxDepth-knob ladders (the exact
/// rung when present, else the nearest). Fan-out and grid-level defaults are
/// provisional: fan-out 8, grid level 4.
[[nodiscard]] std::vector<EntrantLadder> DefaultLadders(const PartitionConfig& cfg);

/// The config with rung \p rung applied. Only MaxDepth ladders map onto a
/// `PartitionConfig` field; FanOut / GridLevel / None return \p cfg unchanged
/// (those backends are not buildable through `PartitionConfig` today).
/// @throws std::out_of_range when \p rung is outside the ladder.
[[nodiscard]] PartitionConfig ApplyRung(const PartitionConfig& cfg, const EntrantLadder& ladder,
                                        std::uint16_t rung);

/// \p base with rung \p rung applied to `maxDepth` (MaxDepth ladders only).
/// @throws std::out_of_range when \p rung is outside the ladder.
[[nodiscard]] ExportInputs ApplyRung(const ExportInputs& base, const EntrantLadder& ladder,
                                     std::uint16_t rung);

/// Measured effective depth: the longest root-to-leaf path (root = depth 0),
/// recomputed from `nodes`, not read from `CountedTree::maxDepth`.
[[nodiscard]] std::uint32_t MeasuredEffectiveDepth(const CountedTree& tree);

/// Node-for-node, primitive-for-primitive equality (boxes compared bitwise).
[[nodiscard]] bool CountedTreesIdentical(const CountedTree& a, const CountedTree& b) noexcept;

/// Record measurements on \p ladder. \p trees is parallel to `ladder.rungs`; a
/// null pointer marks a rung that could not be built (left unmeasured).
/// Collapse is set when a rung's tree is identical to the previous rung's tree.
void ApplyMeasurements(EntrantLadder& ladder, std::span<const CountedTree* const> trees);

/// Build rung \p rung of \p ladder into \p out (dispatches `BuildCountedEntrant`
/// with the rung applied).
[[nodiscard]] ExportResult BuildRungTree(const EntrantLadder& ladder, std::uint16_t rung,
                                         const ExportInputs& base, CountedTree& out);

/// Build every rung of \p ladder over \p base and call `ApplyMeasurements`.
/// Returns the number of rungs built. Unexportable entrants record the exporter's
/// reason in `exportNote`.
std::uint32_t MeasureLadder(EntrantLadder& ladder, const ExportInputs& base);

struct LadderExtension {
    bool extendedLow = false;
    bool extendedHigh = false;
    [[nodiscard]] bool Any() const noexcept { return extendedLow || extendedHigh; }
};

/// Boundary rule. \p winShare[r] is the fraction of cells (0..1) whose best rung
/// is rung r. When the first (last) rung exceeds \p thresholdFraction the ladder
/// gains one rung below (above): MaxDepth halves / x1.5 (clamped to [1, 64]),
/// FanOut halves / doubles (clamped to [2, 256]), GridLevel -1 / +1 (clamped to
/// [1, 10]). A clamp that would repeat an existing rung extends nothing. Ladders
/// with `knob == None` or fewer than two rungs never extend. Measurements are
/// cleared after an extension (`measured = false`) and `defaultRung` is
/// re-indexed.
LadderExtension ExtendLadderAtBoundary(EntrantLadder& ladder, std::span<const double> winShare,
                                       double thresholdFraction = 0.05);

} // namespace nosp::spatial
