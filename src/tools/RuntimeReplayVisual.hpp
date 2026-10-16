#pragma once

// RuntimeReplayVisual -- `nosp_runtime_replay --visual` (runtime-inference-replay-runner
// `visual-mode`). A raylib player for rows RunReplay already MEASURED: it draws
// the bunny, the replay camera, its path trail and the live split, and a HUD with
// this frame's chain flags (gate, cache, inference, stabilizer, rebuild) and the
// cumulative counters and cost ratio. It computes nothing new: every number on
// screen is a field of a ReplayRow written to PREFIX_<path>.csv.

#include "nosp/Core.hpp"
#include "nosp/neural/RuntimeReplay.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <span>
#include <string>
#include <vector>

namespace nosp::tools {

struct ReplayTrack {
    nosp::neural::ReplayConfig config;           ///< the config the rows were measured with
    std::vector<nosp::neural::ReplayRow> rows;
};

struct ReplayVisualOptions {
    int smokeFrames = -1;     ///< > 0: draw exactly this many frames, then exit 0
    std::string screenshot;   ///< with smokeFrames: PNG written after the last frame
    std::string modelLabel;   ///< shown in the HUD
};

/// Opens a window and plays `tracks` (N switches track, SPACE pauses, LEFT/RIGHT
/// step, ESC quits). Returns 0, or 2 when no window could be created.
[[nodiscard]] int PlayReplayVisual(std::span<const nosp::spatial::Triangle> tris,
                                   std::span<const ReplayTrack> tracks, const ReplayVisualOptions& options);

} // namespace nosp::tools
