// Winner 149 as a runnable feature (batch 2, owner 2026-11-21). NOT BUILT YET: its worker replaces this file
// (and adds only files of its own).
#include "nosp/features/SceneFeature.hpp"

namespace nosp::features {

std::unique_ptr<SceneFeature> MakeGpuVisibility149() { return MakeNotBuiltFeature("149", "149 + 160 + 165 GPU visibility cache, one mesh", "batch 2"); }

} // namespace nosp::features
