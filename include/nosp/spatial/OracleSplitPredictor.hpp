#pragma once

// Oracle split predictor (neural-index-real-predictor, sub-task
// `oracle-predictor-and-benchmark`).
//
// The oracle answers a SetView() with the candidate split that the instance
// culling labels (InstanceCullingLabeler.hpp) say is cheapest for the pose. It is
// a ground-truth SplitPredictor: a learned model is judged against it, and it
// bounds the headroom any split chooser can recover on this scene.
//
// HOW A POSE IS LOOKED UP. NOSPNeuralIndex::SetView hands the predictor only the
// 12-float base pose feature vector (PoseTensorEncoder::EncodeBase, normalised
// by the scene sphere). The oracle stores the same feature vector for each
// labelled pose, computed from the label file's sphere, and answers with the
// argmin candidate of the NEAREST labelled pose in squared Euclidean distance
// over those 12 features (ties: lowest labelled index). A camera that is exactly
// a labelled pose therefore gets that pose's argmin; any other camera gets the
// argmin of its nearest labelled neighbour. The answer is only as good as the
// coverage of the label poses: nothing is interpolated between them.
//
// NOSPOracleIndex binds the oracle to a NOSPNeuralIndex it owns, so it can be
// registered as a backend. Its Build() refuses an instance set whose fingerprint
// or count differs from the labels (the labels would describe another scene).

#include "nosp/neural/DynamicPartitionController.hpp" // SplitPredictor, SplitPrediction
#include "nosp/neural/PoseTensorEncoder.hpp"
#include "nosp/spatial/InstanceCullingLabeler.hpp"
#include "nosp/spatial/NOSPNeuralIndex.hpp"

#include <array>
#include <cstddef>
#include <memory>
#include <span>
#include <vector>

namespace nosp::spatial {

class OracleSplitPredictor final : public neural::SplitPredictor {
public:
    /// Shares the labels (no copy of the poses). An empty label set is allowed;
    /// the predictor then reports !Ready() and Predict() refuses.
    explicit OracleSplitPredictor(std::shared_ptr<const InstanceLabelSet> labels);

    /// \p features must be PoseTensorEncoder::kBaseFeatureDim long. Writes the
    /// argmin candidate of the nearest labelled pose; returns false (and writes
    /// nothing) on a size mismatch, an empty label set or non-finite features.
    bool Predict(std::span<const float> features, neural::SplitPrediction& out) override;

    [[nodiscard]] const char* Name() const noexcept override { return "NOSPOracle"; }
    [[nodiscard]] bool Ready() const noexcept override { return !entries_.empty(); }

    [[nodiscard]] std::size_t LabelledPoseCount() const noexcept { return entries_.size(); }
    /// Labelled pose that answered the last successful Predict().
    [[nodiscard]] std::size_t LastNearestPose() const noexcept { return lastNearest_; }
    /// Squared feature distance to that pose.
    [[nodiscard]] float LastNearestDistanceSq() const noexcept { return lastDistanceSq_; }
    /// Argmin candidate index (InstanceCullingLabeler's grid) of labelled pose \p pose.
    [[nodiscard]] std::size_t ArgminCandidateOf(std::size_t pose) const { return entries_.at(pose).bestCandidate; }

private:
    struct Entry {
        std::array<float, neural::PoseTensorEncoder::kBaseFeatureDim> features{};
        std::size_t bestCandidate = 0;
    };

    std::vector<Entry> entries_;
    std::size_t lastNearest_ = 0;
    float lastDistanceSq_ = 0.0f;
};

/// NOSPNeuralIndex driven by an owned OracleSplitPredictor. Name() is "NOSPOracle".
class NOSPOracleIndex final : public NOSPNeuralIndex {
public:
    explicit NOSPOracleIndex(std::shared_ptr<const InstanceLabelSet> labels);
    ~NOSPOracleIndex() override = default;

    // The base holds a pointer to the predictor member: no copies or moves.
    NOSPOracleIndex(const NOSPOracleIndex&) = delete;
    NOSPOracleIndex& operator=(const NOSPOracleIndex&) = delete;

    /// Throws std::invalid_argument when the object set's fingerprint or count is
    /// not the one the labels were made from; otherwise the normal Build().
    void Build(std::span<const BoundingBox> objects) override;

    [[nodiscard]] const char* Name() const noexcept override;

    [[nodiscard]] const OracleSplitPredictor& Predictor() const noexcept { return predictor_; }

private:
    std::shared_ptr<const InstanceLabelSet> labels_; // declared first: predictor_ reads it
    OracleSplitPredictor predictor_;
};

} // namespace nosp::spatial
