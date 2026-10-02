#include "nosp/camera/PoseTensorEncoder.hpp"

#include <cmath>

namespace nosp::camera {

namespace {

constexpr double kPi = 3.14159265358979323846;

/// Divide `value` by `scale`, returning 0.0 for a degenerate (near-zero) scale
/// so a missing bound can never produce Inf/NaN in the feature vector.
[[nodiscard]] constexpr double Normalize(double value, double scale) noexcept {
    return (scale > 1e-12 || scale < -1e-12) ? value / scale : 0.0;
}

} // namespace

void PoseTensorEncoder::Encode(const PoseParameters& pose,
                               const PoseNormalization& normalization,
                               std::span<float> outTensor,
                               bool includeFourier) noexcept {
    const std::size_t required =
        includeFourier ? kFourierFeatureDim : kBaseFeatureDim;
    if (outTensor.size() < required) return;

    // 1. Normalize each raw parameter into the canonical band domain.
    const double p[kParamCount] = {
        Normalize(pose.x, normalization.positionScale),
        Normalize(pose.y, normalization.positionScale),
        Normalize(pose.z, normalization.positionScale),
        Normalize(pose.yawDeg, normalization.yawScaleDeg),
        Normalize(pose.pitchDeg, normalization.pitchScaleDeg),
        Normalize(pose.fovDeg, normalization.fovScaleDeg),
    };

    for (std::size_t i = 0; i < kBaseFeatureDim; ++i) {
        outTensor[i] = static_cast<float>(p[i]);
    }

    // 2. Positional Fourier embedding: sin(2^k * pi * p), cos(2^k * pi * p).
    if (includeFourier) {
        for (std::size_t k = 0; k < kFourierBands; ++k) {
            const double freq = static_cast<double>(std::size_t{1} << k); // 2^k
            const std::size_t bandOffset =
                kBaseFeatureDim + k * (kParamCount * 2);
            for (std::size_t i = 0; i < kParamCount; ++i) {
                const double angle = freq * kPi * p[i];
                const std::size_t out = bandOffset + i * 2;
                outTensor[out + 0] = static_cast<float>(std::sin(angle));
                outTensor[out + 1] = static_cast<float>(std::cos(angle));
            }
        }
    }
}

std::array<float, PoseTensorEncoder::kBaseFeatureDim> PoseTensorEncoder::EncodeBase(
    const PoseParameters& pose,
    const PoseNormalization& normalization) noexcept {
    std::array<float, kBaseFeatureDim> arr{};
    Encode(pose, normalization, arr, false);
    return arr;
}

std::array<float, PoseTensorEncoder::kFourierFeatureDim> PoseTensorEncoder::EncodeFourier(
    const PoseParameters& pose,
    const PoseNormalization& normalization) noexcept {
    std::array<float, kFourierFeatureDim> arr{};
    Encode(pose, normalization, arr, true);
    return arr;
}

} // namespace nosp::camera
