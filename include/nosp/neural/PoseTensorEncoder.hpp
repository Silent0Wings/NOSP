#pragma once

#include "nosp/Core.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace nosp::neural {

/// Bounding sphere parameterizing target scene center and scale.
struct BoundingSphere {
    Vector3 center{ 0.0f, 0.0f, 0.0f };
    float radius = 1.0f;
};

/// High-performance C++ camera pose tensor encoder.
///
/// Distinct from nosp::camera::PoseSerializer (which handles on-disk binary/JSON
/// storage of CameraPoseRecord PODs): this class converts runtime Raylib Camera3D
/// parameters into contiguous normalized float feature arrays matching
/// tools/training/feature_encoder.py layout for sub-millisecond ONNX Runtime inference.
///
/// Performance Guarantee: Zero dynamic heap allocations, executes in < 1 us.
class PoseTensorEncoder {
public:
    static constexpr std::size_t kBaseFeatureDim = 12;
    static constexpr std::size_t kFourierBands = 4;
    static constexpr std::size_t kFourierFeatureDim = 28; // 12 + 4 * 4

    /// Encode Camera3D state into a caller-owned span.
    /// \p outTensor must have size >= kBaseFeatureDim (if !includeFourier) or >= kFourierFeatureDim (if includeFourier).
    static void Encode(const Camera3D& camera,
                       const BoundingSphere& bounds,
                       std::span<float> outTensor,
                       bool includeFourier = true);

    /// Convenience zero-allocation stack encoder for 12D base feature vector.
    [[nodiscard]] static std::array<float, kBaseFeatureDim> EncodeBase(
        const Camera3D& camera,
        const BoundingSphere& bounds);

    /// Convenience zero-allocation stack encoder for 28D Fourier feature vector.
    [[nodiscard]] static std::array<float, kFourierFeatureDim> EncodeFourier(
        const Camera3D& camera,
        const BoundingSphere& bounds);

    /// The TRAINING-side 7D pose (runtime-encoder-parity, owner decision
    /// 2026-10-15): exactly `dataset_preprocessor.normalize_poses` --
    /// p_hat = (position - center) / radius, then the dataset's
    /// direction-yaw-pitch quaternion (the collector's record, float) made unit
    /// length and qw >= 0 in double, cast to float. `center` / `radius` are the
    /// training normalization (stamped into the ONNX as nosp.pose_norm_*).
    static constexpr std::size_t kPose7FeatureDim = 7;
    static void EncodePose7(const Camera3D& camera, const std::array<double, 3>& center, double radius,
                            std::span<float> outTensor) noexcept;
};

} // namespace nosp::neural
