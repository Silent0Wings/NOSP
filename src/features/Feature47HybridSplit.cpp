// Winner 47 as a runnable feature (batch 2, owner 2026-11-21). NOT BUILT YET: its worker replaces this file
// (and adds only files of its own).
#include "nosp/features/SceneFeature.hpp"

namespace nosp::features {

std::unique_ptr<SceneFeature> MakeHybridSplit47() { return MakeNotBuiltFeature("47", "47 + 61 hybrid global-local split", "batch 2"); }

} // namespace nosp::features
