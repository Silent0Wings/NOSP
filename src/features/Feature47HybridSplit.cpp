// Winner 47 as a runnable feature (batch 2, unit U1): a fixed root split (axis 1, t = 0.44) and idea 09's network
// below it, with idea 61's network as a setting (NOSP_NODEWISE_MODEL=61). The work is in NodeWiseCore09.cpp.
#include "nosp/features/NodeWiseCore09.hpp"

namespace nosp::features {

std::unique_ptr<SceneFeature> MakeHybridSplit47() { return MakeNodeWiseCore(NodeWiseMode::Hybrid47); }

} // namespace nosp::features
