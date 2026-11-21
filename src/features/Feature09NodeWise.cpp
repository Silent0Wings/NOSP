// Winner 09 as a runnable feature (batch 2, unit U1): the node-wise predictor of idea 09, with idea 59's network as a
// setting (NOSP_NODEWISE_MODEL=59). The work is in NodeWiseCore09.cpp; this file only creates it.
#include "nosp/features/NodeWiseCore09.hpp"

namespace nosp::features {

std::unique_ptr<SceneFeature> MakeNodeWisePredictor09() { return MakeNodeWiseCore(NodeWiseMode::Node09); }

} // namespace nosp::features
