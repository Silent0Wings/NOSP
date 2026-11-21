// Winner 146 as a runnable feature (batch 2, owner 2026-11-21). NOT BUILT YET: its worker replaces this file
// (and adds only files of its own).
#include "nosp/features/SceneFeature.hpp"

namespace nosp::features {

std::unique_ptr<SceneFeature> MakeCasterTable146() { return MakeNotBuiltFeature("146", "146 + 162 shadow-caster table, one light", "batch 2"); }

} // namespace nosp::features
