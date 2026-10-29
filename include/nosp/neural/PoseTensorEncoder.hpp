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

    // FROZEN CONVENTION (runtime-encoder-parity-m3) -- the 7D training feature is
    //   [p_hat(3), q(4)],  p_hat = (position - center) / radius  (float64, then float),
    //   q = the dataset record's unit quaternion (w, x, y, z), qw >= 0, in float64
    //   then float. `center` / `radius` come from norm_stats.json (center = mean
    //   camera position, radius = max |p - center|); p_hat is ONE global linear
    //   scale, so |p_hat| ratios across shells equal the camera-distance ratios.
    //   q follows the dataset's provenance pose_quat_convention (direction_yaw_pitch
    //   for v1/v2 datasets; the basis quaternion for v3+). Pinned against
    //   normalize_poses on 100 multi-distance poses to 1e-6 by
    //   tests/neural/test_pose7_parity.cpp (fixture:
    //   tests/neural/fixtures/pose7_parity_multidist.txt).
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
