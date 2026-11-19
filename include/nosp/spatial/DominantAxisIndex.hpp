#pragma once

#include "nosp/neural/DynamicPartitionController.hpp" // SplitPredictor, SplitPrediction
#include "nosp/spatial/NOSPNeuralIndex.hpp"

#include <span>

namespace nosp::spatial {

/// The dominant-axis heuristic as a SplitPredictor: the split axis is the
/// largest absolute component of the view direction (target - position), with
/// offset 0.5. Closed form, no model. It reads the camera handed to SetCamera()
/// and ignores the feature vector, so it always answers with valid == true.
class DominantAxisPredictor final : public neural::SplitPredictor {
public:
    void SetCamera(const Camera3D& camera) noexcept { camera_ = camera; }

    bool Predict(std::span<const float> features, neural::SplitPrediction& out) override;
    [[nodiscard]] const char* Name() const noexcept override { return "DominantAxis"; }

private:
    Camera3D camera_{};
};

/// Named baseline for NOSPNeuralIndex: the same sub-volume partitioning, group
/// repartition, view-depth mode and telemetry, with the split chosen by
/// DominantAxisPredictor. Its split and query results are exactly what
/// NOSPNeuralIndex::SetView produced before the predictor was made mandatory
/// (the heuristic it replaces). Works in the harness and the demos as a
/// drop-in SpatialIndex and IViewDependent.
class DominantAxisIndex final : public NOSPNeuralIndex {
public:
    DominantAxisIndex();
    ~DominantAxisIndex() override = default;

    // The injected predictor is a member and the base holds a pointer to it, so
    // a copy or move would leave the pointer aimed at the source object.
    DominantAxisIndex(const DominantAxisIndex&) = delete;
    DominantAxisIndex& operator=(const DominantAxisIndex&) = delete;

    /// Hands the camera to the predictor, then runs the shared SetView path.
    void SetView(const Camera3D& camera) override;

    [[nodiscard]] const char* Name() const noexcept override;

private:
    DominantAxisPredictor predictor_{};
};

} // namespace nosp::spatial
