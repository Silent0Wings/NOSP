#pragma once

#include <array>
#include <cstddef>
#include <span>

namespace nosp::camera {

/// Six raw camera pose scalars: world-space position, Euler orientation, and
/// vertical field of view. Angles are in degrees, matching `OrbitRig`.
struct PoseParameters {
    float x = 0.0f;        ///< World-space X coordinate
    float y = 0.0f;        ///< World-space Y coordinate
    float z = 0.0f;        ///< World-space Z coordinate
    float yawDeg = 0.0f;   ///< Azimuth / yaw in degrees
    float pitchDeg = 0.0f; ///< Elevation / pitch in degrees
    float fovDeg = 45.0f;  ///< Vertical field of view in degrees
};

/// Divisor-based normalization mapping raw pose scalars into the canonical
/// [-1, 1] (or [0, 1] for fov) domain consumed by the Fourier bands. Each raw
/// value is divided by its scale before embedding, so the normalized value is
/// dimensionless and bounded for positions within a bounding sphere of radius
/// `positionScale` and angles within their full nominal ranges.
struct PoseNormalization {
    float positionScale = 1.0f;  ///< Divisor for x, y, z (e.g. bounding radius)
    float yawScaleDeg = 180.0f;  ///< Divisor for yaw;   yaw   / 180 in [-1, 1]
    float pitchScaleDeg = 90.0f; ///< Divisor for pitch; pitch / 90  in [-1, 1]
    float fovScaleDeg = 180.0f;  ///< Divisor for fov;   fov   / 180 in [ 0, 1]
};

/// Zero-allocation C++20 camera pose tensor encoder.
///
/// Converts the six raw pose parameters (x, y, z, yaw, pitch, fov) into a
/// normalized float vector and appends positional Fourier feature bands
/// `sin(2^k * pi * p)` and `cos(2^k * pi * p)` for each normalized parameter
/// `p` and band `k`, producing neural-network-ready input.
///
/// Feature layout (band-major, matching the codebase's existing encoders):
///   [0 .. kBaseFeatureDim)     normalized base scalars
///                              (nx, ny, nz, nyaw, npitch, nfov)
///   for k in [0, kFourierBands):
///       for i in [0, kParamCount):
///           sin(2^k * pi * p_i), cos(2^k * pi * p_i)
///
/// Performance guarantee: `Encode` writes only into caller-owned memory and
/// performs no dynamic heap allocations, so it is safe on any hot path.
class PoseTensorEncoder {
public:
    static constexpr std::size_t kParamCount = 6;      ///< x, y, z, yaw, pitch, fov
    static constexpr std::size_t kFourierBands = 4;    ///< Number of frequency bands
    static constexpr std::size_t kBaseFeatureDim = kParamCount;              ///< 6
    static constexpr std::size_t kFourierFeatureDim =                        ///< 54
        kParamCount * (1 + 2 * kFourierBands);

    /// Encode pose state into a caller-owned span.
    /// \p outTensor must have size >= kBaseFeatureDim (when !includeFourier) or
    /// >= kFourierFeatureDim (when includeFourier). An undersized span is a
    /// no-op (no partial writes).
    static void Encode(const PoseParameters& pose,
                       const PoseNormalization& normalization,
                       std::span<float> outTensor,
                       bool includeFourier = true) noexcept;

    /// Zero-allocation stack encoder for the 6D normalized base vector.
    [[nodiscard]] static std::array<float, kBaseFeatureDim> EncodeBase(
        const PoseParameters& pose,
        const PoseNormalization& normalization) noexcept;

    /// Zero-allocation stack encoder for the 54D Fourier feature vector.
    [[nodiscard]] static std::array<float, kFourierFeatureDim> EncodeFourier(
        const PoseParameters& pose,
        const PoseNormalization& normalization) noexcept;
};

} // namespace nosp::camera
