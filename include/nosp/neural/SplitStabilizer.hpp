#pragma once

#include "nosp/Core.hpp"
#include <cstdint>

namespace nosp::neural {

/// Configuration for split temporal stabilization.
struct SplitStabilizerConfig {
    std::uint32_t consecutiveFrameThreshold = 3; ///< Consecutive frames new axis must lead before switching
    float minConfidenceMargin = 0.15f;          ///< Minimum confidence required to consider axis switch
    float offsetEmaAlpha = 0.25f;               ///< Smoothing factor for offset [0, 1]
    float offsetDeadband = 0.02f;               ///< Threshold below which offset changes are suppressed
    std::uint32_t maxRebuildsPerSec = 15;       ///< Hard rate-limit on rebuild frequency
};

/// Stabilizer telemetry counters.
struct StabilizerTelemetry {
    std::uint64_t totalFrames = 0;
    std::uint64_t rebuildCount = 0;
    std::uint64_t suppressedRebuildCount = 0;
    std::uint64_t axisSwitches = 0;
};

/// Temporal stabilizer for spatial split predictions.
/// Eliminates high-frequency partition flickering, damps camera jitter,
/// and enforces a hard rebuild rate budget with zero heap allocations.
class SplitStabilizer {
public:
    explicit SplitStabilizer(SplitStabilizerConfig config = {});

    /// Reset internal state machine and filter history.
    void Reset() noexcept;

    /// Update configuration.
    void SetConfig(const SplitStabilizerConfig& config) noexcept { config_ = config; }
    [[nodiscard]] const SplitStabilizerConfig& GetConfig() const noexcept { return config_; }

    /// Filter a newly predicted split.
    /// Returns true if a spatial structure rebuild should be triggered, false otherwise.
    /// outStabilizedSplit is always populated with the stable current split.
    bool Filter(const SpatialSplit& rawSplit,
                float confidence,
                double currentTimeSec,
                SpatialSplit& outStabilizedSplit) noexcept;

    /// Get runtime telemetry counters.
    [[nodiscard]] const StabilizerTelemetry& GetTelemetry() const noexcept { return telemetry_; }

private:
    SplitStabilizerConfig config_;
    StabilizerTelemetry telemetry_;

    SpatialSplit activeSplit_{};
    int candidateAxis_ = 0;
    std::uint32_t candidateAxisFrames_ = 0;

    double lastRebuildTimeSec_ = -1.0;
    bool isInitialized_ = false;
    // A rate-limited change is owed to the caller: activeSplit_ already moved,
    // so the rebuild fires as soon as the interval allows, even without a new
    // change (heuristic-cache-validity-audit).
    bool pendingRebuild_ = false;
};

} // namespace nosp::neural
