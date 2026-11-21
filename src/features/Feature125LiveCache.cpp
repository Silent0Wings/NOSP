// Winner 125 as a runnable feature (batch 2, owner 2026-11-21). NOT BUILT YET: its worker replaces this file
// (and adds only files of its own).
#include "nosp/features/SceneFeature.hpp"

namespace nosp::features {

std::unique_ptr<SceneFeature> MakeLiveCache125() { return MakeNotBuiltFeature("125", "125 occlusion cache with a cheap miss", "batch 2"); }

} // namespace nosp::features
