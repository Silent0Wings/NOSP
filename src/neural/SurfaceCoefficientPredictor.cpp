#include "nosp/neural/SurfaceCoefficientPredictor.hpp"

#include "nosp/neural/OnnxRuntimeBridge.hpp"

#include <algorithm>
#include <exception>
#include <vector>

namespace nosp::neural {

struct SurfaceCoefficientPredictor::Impl {
    std::unique_ptr<OnnxRuntimeBridge> bridge;
    std::size_t coeffCount = 0;
    std::size_t maxBatch = 1;
    std::string inputName = "pose";
    std::vector<float> input;              ///< maxBatch x 7 staging buffer
    std::vector<std::int64_t> shape{ 1, 7 };
    std::vector<float*> outPtrs{ nullptr };
    std::vector<std::size_t> outSizes{ 0 };
};

SurfaceCoefficientPredictor::SurfaceCoefficientPredictor() : impl_(std::make_unique<Impl>()) {}
SurfaceCoefficientPredictor::~SurfaceCoefficientPredictor() = default;
SurfaceCoefficientPredictor::SurfaceCoefficientPredictor(SurfaceCoefficientPredictor&&) noexcept = default;
SurfaceCoefficientPredictor& SurfaceCoefficientPredictor::operator=(SurfaceCoefficientPredictor&&) noexcept = default;

bool SurfaceCoefficientPredictor::Initialize(const std::string& onnxPath, std::size_t coeffCount,
                                             std::size_t maxBatch, std::string* err) {
    const auto fail = [&](const std::string& m) {
        if (err) *err = m;
        if (impl_) impl_->bridge.reset();
        return false;
    };
    if (!impl_) impl_ = std::make_unique<Impl>();
    if (coeffCount == 0 || maxBatch == 0) return fail("coeffCount and maxBatch must be > 0");
#ifndef NOSP_ENABLE_ONNXRUNTIME
    (void)onnxPath;
    return fail("built without ONNX Runtime");
#else
    OnnxSessionConfig cfg;
    cfg.modelPath = onnxPath;
    // The bridge passes loggingLevel straight to OrtLoggingLevel, where 0 is
    // VERBOSE (not "Warning" as OnnxSessionConfig's comment says); 2 = WARNING.
    cfg.loggingLevel = 2;
    std::unique_ptr<OnnxRuntimeBridge> bridge;
    try {
        bridge = std::make_unique<OnnxRuntimeBridge>(cfg);
    } catch (const std::exception& e) {
        return fail("cannot load ONNX model " + onnxPath + ": " + e.what());
    }
    if (!bridge->ValidateModelSignature({ "pose" }, { "surface_coeffs" }))
        return fail("signature mismatch: expected input 'pose' and output 'surface_coeffs'");
    const auto outShape = bridge->GetOutputShape("surface_coeffs");
    if (outShape.size() != 2) return fail("surface_coeffs must be rank 2");
    if (outShape[1] > 0 && std::size_t(outShape[1]) != coeffCount)
        return fail("surface_coeffs last dimension " + std::to_string(outShape[1]) +
                    " != expected " + std::to_string(coeffCount));
    impl_->bridge = std::move(bridge);
    impl_->coeffCount = coeffCount;
    impl_->maxBatch = maxBatch;
    impl_->input.assign(maxBatch * 7, 0.0f);
    return true;
#endif
}

bool SurfaceCoefficientPredictor::IsReady() const noexcept { return impl_ && impl_->bridge != nullptr; }

std::size_t SurfaceCoefficientPredictor::CoeffCount() const noexcept { return impl_ ? impl_->coeffCount : 0; }

bool SurfaceCoefficientPredictor::Predict(const CameraPoseRecord& pose, std::span<float> theta) {
    return PredictBatch(std::span<const CameraPoseRecord>(&pose, 1), theta);
}

bool SurfaceCoefficientPredictor::PredictBatch(std::span<const CameraPoseRecord> poses,
                                               std::span<float> thetaOut) {
    if (!IsReady()) return false;
    Impl& m = *impl_;
    const std::size_t n = poses.size();
    if (n == 0 || n > m.maxBatch || thetaOut.size() < n * m.coeffCount) return false;
    for (std::size_t i = 0; i < n; ++i) {
        const CameraPoseRecord& p = poses[i];
        float* row = m.input.data() + 7 * i;
        row[0] = p.posX;
        row[1] = p.posY;
        row[2] = p.posZ;
        row[3] = p.rotW;
        row[4] = p.rotX;
        row[5] = p.rotY;
        row[6] = p.rotZ;
    }
    m.shape[0] = static_cast<std::int64_t>(n);
    m.outPtrs[0] = thetaOut.data();
    m.outSizes[0] = n * m.coeffCount;
    return m.bridge->RunInferenceZeroAllocation(m.inputName, m.input.data(), m.shape, m.outPtrs,
                                                m.outSizes);
}

} // namespace nosp::neural
