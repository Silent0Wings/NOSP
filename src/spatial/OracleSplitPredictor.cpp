#include "nosp/spatial/OracleSplitPredictor.hpp"

#include "nosp/neural/PoseTensorEncoder.hpp"

#include <cmath>
#include <limits>
#include <stdexcept>
#include <utility>

namespace nosp::spatial {

OracleSplitPredictor::OracleSplitPredictor(std::shared_ptr<const InstanceLabelSet> labels) {
    if (!labels) {
        return;
    }
    entries_.reserve(labels->poses.size());
    for (const PoseLabel& label : labels->poses) {
        Entry entry;
        // The same encoder and the same sphere NOSPNeuralIndex::SetView uses, so a
        // labelled camera gives back bit-identical features at lookup time.
        entry.features = neural::PoseTensorEncoder::EncodeBase(label.pose, labels->sphere);
        entry.bestCandidate = ArgminCandidate(label);
        entries_.push_back(entry);
    }
}

bool OracleSplitPredictor::Predict(std::span<const float> features, neural::SplitPrediction& out) {
    if (entries_.empty() || features.size() != neural::PoseTensorEncoder::kBaseFeatureDim) {
        return false;
    }

    std::size_t nearest = 0;
    float bestDistanceSq = std::numeric_limits<float>::infinity();
    for (std::size_t i = 0; i < entries_.size(); ++i) {
        const auto& stored = entries_[i].features;
        float distanceSq = 0.0f;
        for (std::size_t k = 0; k < stored.size(); ++k) {
            const float d = features[k] - stored[k];
            distanceSq += d * d;
        }
        if (distanceSq < bestDistanceSq) { // strict: ties keep the lowest labelled index
            bestDistanceSq = distanceSq;
            nearest = i;
        }
    }
    if (!std::isfinite(bestDistanceSq)) {
        return false; // no finite comparison: the features were not usable
    }

    lastNearest_ = nearest;
    lastDistanceSq_ = bestDistanceSq;

    const std::size_t candidate = entries_[nearest].bestCandidate;
    out.axis = CandidateAxis(candidate);
    out.offset = CandidateOffset(CandidateOffsetIndex(candidate));
    out.valid = true;
    return true;
}

NOSPOracleIndex::NOSPOracleIndex(std::shared_ptr<const InstanceLabelSet> labels)
    : labels_(std::move(labels))
    , predictor_(labels_)
{
    SetPredictor(&predictor_);
}

void NOSPOracleIndex::Build(std::span<const BoundingBox> objects) {
    if (!labels_ || SceneFingerprint(objects) != labels_->sceneFingerprint ||
        objects.size() != labels_->instanceCount) {
        throw std::invalid_argument(
            "NOSPOracleIndex: no labels, or the labels describe another instance set "
            "(fingerprint or count differs)");
    }
    NOSPNeuralIndex::Build(objects);
}

const char* NOSPOracleIndex::Name() const noexcept {
    return "NOSPOracle";
}

} // namespace nosp::spatial
