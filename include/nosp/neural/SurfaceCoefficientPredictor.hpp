#pragma once

// SurfaceCoefficientPredictor — deployed path of the SVM curved occlusion split
// (plan_svm_curved_occlusion_split.md Stage 1 Item 5, §4.5).
//
// ONNX contract `nosp_svm_surface.onnx`:
//   in  "pose"           [N, 7] float32, dynamic N: [p_x, p_y, p_z, q_w, q_x, q_y, q_z]
//   out "surface_coeffs" [N, 2D + 2] float32: theta(p) = [a, b0, alpha, beta]
// The quaternion is ignored by construction: the graph slices pose[:, :3].
//
// Runs through OnnxRuntimeBridge::RunInferenceZeroAllocation with an input
// staging buffer and shape vectors sized at Initialize for `maxBatch`, so a
// steady-state Predict / PredictBatch at a fixed batch size makes no heap
// allocation. Without ONNX Runtime (NOSP_ENABLE_ONNXRUNTIME undefined),
// Initialize returns false.

#include "nosp/Core.hpp"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <string>

namespace nosp::neural {

class SurfaceCoefficientPredictor {
public:
    SurfaceCoefficientPredictor();
    ~SurfaceCoefficientPredictor();
    SurfaceCoefficientPredictor(const SurfaceCoefficientPredictor&) = delete;
    SurfaceCoefficientPredictor& operator=(const SurfaceCoefficientPredictor&) = delete;
    SurfaceCoefficientPredictor(SurfaceCoefficientPredictor&&) noexcept;
    SurfaceCoefficientPredictor& operator=(SurfaceCoefficientPredictor&&) noexcept;

    /// Loads the model and checks the signature: input "pose" and output
    /// "surface_coeffs" with last dimension == coeffCount (when it is static).
    /// `err` receives the reason on failure.
    [[nodiscard]] bool Initialize(const std::string& onnxPath, std::size_t coeffCount,
                                  std::size_t maxBatch = 1, std::string* err = nullptr);
    [[nodiscard]] bool IsReady() const noexcept;
    [[nodiscard]] std::size_t CoeffCount() const noexcept;

    /// theta for one pose; theta.size() >= CoeffCount().
    [[nodiscard]] bool Predict(const CameraPoseRecord& pose, std::span<float> theta);

    /// N poses (N <= maxBatch) -> N x CoeffCount() floats, row-major.
    [[nodiscard]] bool PredictBatch(std::span<const CameraPoseRecord> poses,
                                    std::span<float> thetaOut);

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

} // namespace nosp::neural
