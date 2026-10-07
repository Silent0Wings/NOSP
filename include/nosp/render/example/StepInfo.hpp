#pragma once

// StepInfo -- the one-line description of the step the player is showing.
//
// Every example names the pipeline stage it lives in and the real function it is
// exercising, so the pipeline strip ("where am I?") and the narration panel
// ("what is running?") are generated from the model instead of being written by
// hand. See plan_example_step_player_framework.md section 1.2 items 2 and 4.
//
// The two string_views are NOT owned: a model must point them at storage that
// outlives the call (a string literal or a member of the model itself).

#include <cstdint>
#include <string_view>

namespace nosp::render::example {

struct StepInfo {
    std::string_view stage{};    ///< pipeline stage label, e.g. "candidate scoring"
    std::string_view function{}; ///< the real function being exercised this step
    std::uint32_t level = 0;     ///< step-granularity level this describes
};

} // namespace nosp::render::example
