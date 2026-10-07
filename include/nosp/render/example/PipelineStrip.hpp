#pragma once

// PipelineStrip -- the architectural snapshot: the whole pipeline with the stage
// the example is executing highlighted.
//
// plan_example_step_player_framework.md section 1.2 item 4. Every example shows
// where it sits in the pipeline, so a reader can place one stage against the
// whole. The stage list is fixed here (one definition, shared by every example);
// a model names its own stage through `IStepModel::Describe()` and the strip
// highlights the match.

#include "raylib.h"

#include <cstddef>
#include <span>
#include <string_view>

namespace nosp::render::example {

/// The full pipeline, in order:
/// mesh -> orbit -> rays -> candidates -> forced build -> record -> audit ->
/// train -> export -> infer -> rebuild -> render / cull -> compare
[[nodiscard]] std::span<const std::string_view> PipelineStages() noexcept;

[[nodiscard]] std::size_t PipelineStageCount() noexcept;

/// Index of `stage` in `PipelineStages()`, or `kNoStage` when the label is not
/// part of the pipeline.
inline constexpr std::size_t kNoStage = static_cast<std::size_t>(-1);
[[nodiscard]] std::size_t PipelineStageIndex(std::string_view stage) noexcept;

/// One laid-out cell of the strip.
struct PipelineStageCell {
    Rectangle rect{};
    bool current = false; ///< this cell holds the stage being executed
    bool passed = false;  ///< a stage earlier in the pipeline than `current`
};

/// Pure layout for the pipeline strip: no Raylib call, no allocation, no window.
class PipelineStrip {
public:
    static constexpr std::size_t kMaxStages = 32;

    /// Lay `stages` out left to right inside `area`, filling `out[0..count)`.
    /// `currentStage` is highlighted and everything before it is marked passed.
    /// Returns the number of cells written (0 for an empty `out` or `stages`).
    [[nodiscard]] static std::size_t BuildLayout(
        std::span<const std::string_view> stages, std::string_view currentStage,
        Rectangle area, std::span<PipelineStageCell> out) noexcept;

    /// Draw the strip: every cell labelled, the current stage highlighted, plus
    /// `detail` (the example's live stage inputs/outputs) underneath. No-op
    /// without a window.
    static void Draw(std::string_view currentStage, std::string_view detail, Rectangle area);
};

} // namespace nosp::render::example
