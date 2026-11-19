#include "nosp/spatial/DominantAxisIndex.hpp"

#include <cmath>

namespace nosp::spatial {

bool DominantAxisPredictor::Predict(std::span<const float> /*features*/, neural::SplitPrediction& out) {
    // Automatically orient split plane perpendicular to dominant camera viewing axis
    const Vector3 fwd = {
        camera_.target.x - camera_.position.x,
        camera_.target.y - camera_.position.y,
        camera_.target.z - camera_.position.z
    };

    const float ax = std::fabs(fwd.x);
    const float ay = std::fabs(fwd.y);
    const float az = std::fabs(fwd.z);

    int dominantAxis = 0;
    if (ay >= ax && ay >= az) {
        dominantAxis = 1;
    } else if (az >= ax && az >= ay) {
        dominantAxis = 2;
    }

    out.axis = dominantAxis;
    out.offset = 0.5f;
    out.valid = true;
    return true;
}

DominantAxisIndex::DominantAxisIndex() {
    // Set in the body rather than the mem-initialiser list: the member is
    // constructed after the base, and only its address is taken here.
    SetPredictor(&predictor_);
}

void DominantAxisIndex::SetView(const Camera3D& camera) {
    predictor_.SetCamera(camera);
    NOSPNeuralIndex::SetView(camera);
}

const char* DominantAxisIndex::Name() const noexcept {
    return "DominantAxisIndex";
}

} // namespace nosp::spatial
