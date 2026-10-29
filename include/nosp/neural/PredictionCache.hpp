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
    /// A pose with a non-finite component (or one too far for the cell index) is
    /// never cacheable: it always misses.
    bool Lookup(const Camera3D& camera,
                SpatialSplit& outSplit,
                float& outConfidence) noexcept;

    /// Insert a new prediction into the cache. Silently skipped for a
    /// non-cacheable pose (see Lookup), so a NaN pose can never be stored and
    /// later answer a finite query.
    void Insert(const Camera3D& camera,
                const SpatialSplit& split,
                float confidence) noexcept;

    /// Check if the camera has moved beyond threshold relative to the last recorded pose.
    /// Thresholds: position in units of QuantizationConfig::sceneRadius, angle in
    /// degrees. A non-finite pose (or a missing last camera) counts as DIRTY:
    /// NaN comparisons are written negated so they can never read as "unchanged".
    /// This includes a camera whose target equals its position (no view direction,
    /// angle NaN), which therefore always reads as dirty.
    [[nodiscard]] bool IsCameraDirty(const Camera3D& camera,
                                     float posDeltaThreshold = 0.05f,
                                     float angleDeltaDegThreshold = 2.5f) const noexcept;

    /// Update the last recorded camera pose.
    void UpdateLastCamera(const Camera3D& camera) noexcept;

    /// Update quantization configuration. Invalidates every cached slot:
    /// entries were keyed under the old quantization, and a different pose can
    /// map to the same key under the new one (heuristic-cache-validity-audit).
    /// Telemetry is kept.
    void SetConfig(const QuantizationConfig& config) noexcept;
    [[nodiscard]] const QuantizationConfig& GetConfig() const noexcept { return config_; }

    [[nodiscard]] const CacheTelemetry& GetTelemetry() const noexcept { return telemetry_; }

    /// Quantize a camera pose into a 64-bit spatial hash key.
    [[nodiscard]] std::uint64_t ComputeHashKey(const Camera3D& camera) const noexcept;

private:
    /// Exact quantized pose (position cell + yaw/pitch bins). The 64-bit key is
    /// only the slot index and a fast reject; a hit also requires the stored
    /// tuple to equal the query's, so a hash collision between two distinct
    /// cells is a miss, never a wrong split.
    struct QuantizedPose {
        std::int64_t qx = 0, qy = 0, qz = 0, qyaw = 0, qpitch = 0;
        bool operator==(const QuantizedPose&) const noexcept = default;
    };
    [[nodiscard]] QuantizedPose Quantize(const Camera3D& camera) const noexcept;
    [[nodiscard]] static std::uint64_t HashQuantized(const QuantizedPose& q) noexcept;
    /// Position cell edge (positionVoxelSize * sceneRadius, guarded against ~0).
    [[nodiscard]] float CellStep() const noexcept;
    /// True when every component is finite and every position cell index fits
    /// the int64 range llround can represent. Quantize() requires this.
    [[nodiscard]] bool Cacheable(const Camera3D& camera) const noexcept;
    void InvalidateEntries() noexcept;

    struct Entry {
        std::uint64_t key = 0;
        QuantizedPose pose{};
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
