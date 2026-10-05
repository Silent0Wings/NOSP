#pragma once

#include "nosp/Core.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace nosp::neural {

/// Quantization parameters for camera pose spatial hashing.
struct QuantizationConfig {
    float positionVoxelSize = 0.05f; ///< Spatial quantization step (default 0.05 * R)
    float angularStepDeg = 2.5f;     ///< Angular quantization step in degrees
    float sceneRadius = 1.0f;        ///< Target scene radius for normalization
};

/// Cache telemetry and hit-rate statistics.
struct CacheTelemetry {
    std::uint64_t lookups = 0;
    std::uint64_t hits = 0;
    std::uint64_t misses = 0;
    std::uint64_t insertions = 0;

    [[nodiscard]] double GetHitRate() const noexcept {
        return (lookups > 0) ? (static_cast<double>(hits) / static_cast<double>(lookups)) : 0.0;
    }
};

/// Zero-allocation quantized viewpoint memoization cache.
/// Caches ONNX predictions across continuous camera orbits to eliminate
/// redundant neural forward passes on stationary or recurring viewpoints.
class PredictionCache {
public:
    static constexpr std::size_t kCapacity = 128;

    explicit PredictionCache(QuantizationConfig config = {});

    /// Reset and invalidate all cached slots.
    void Clear() noexcept;

    /// Lookup a predicted split for the given camera pose.
    /// Returns true if hit (outSplit and outConfidence are populated), false if miss.
    bool Lookup(const Camera3D& camera,
                SpatialSplit& outSplit,
                float& outConfidence) noexcept;

    /// Insert a new prediction into the cache.
    void Insert(const Camera3D& camera,
                const SpatialSplit& split,
                float confidence) noexcept;

    /// Check if the camera has moved beyond threshold relative to the last recorded pose.
    [[nodiscard]] bool IsCameraDirty(const Camera3D& camera,
                                     float posDeltaThreshold = 0.05f,
                                     float angleDeltaDegThreshold = 2.5f) const noexcept;

    /// Update the last recorded camera pose.
    void UpdateLastCamera(const Camera3D& camera) noexcept;

    /// Update quantization configuration.
    void SetConfig(const QuantizationConfig& config) noexcept { config_ = config; }
    [[nodiscard]] const QuantizationConfig& GetConfig() const noexcept { return config_; }

    [[nodiscard]] const CacheTelemetry& GetTelemetry() const noexcept { return telemetry_; }

    /// Quantize a camera pose into a 64-bit spatial hash key.
    [[nodiscard]] std::uint64_t ComputeHashKey(const Camera3D& camera) const noexcept;

private:
    struct Entry {
        std::uint64_t key = 0;
        SpatialSplit split{};
        float confidence = 0.0f;
        bool valid = false;
    };

    QuantizationConfig config_;
    CacheTelemetry telemetry_;
    std::array<Entry, kCapacity> entries_{};

    Camera3D lastCamera_{};
    bool hasLastCamera_ = false;
};

} // namespace nosp::neural
