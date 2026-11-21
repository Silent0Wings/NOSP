// Winner 09 as a runnable feature (batch 2, owner 2026-11-21). NOT BUILT YET: its worker replaces this file
// (and adds only files of its own).
#include "nosp/features/SceneFeature.hpp"

namespace nosp::features {

std::unique_ptr<SceneFeature> MakeNodeWisePredictor09() { return MakeNotBuiltFeature("09", "09 + 59 recursive node-wise split predictor", "batch 2"); }

} // namespace nosp::features
