#include "nosp/neural/SplitStabilizer.hpp"

#include <cmath>

namespace nosp::neural {

SplitStabilizer::SplitStabilizer(SplitStabilizerConfig config)
    : config_(config) {
    Reset();
}

void SplitStabilizer::Reset() noexcept {
    telemetry_ = StabilizerTelemetry{};
    activeSplit_ = SpatialSplit{ .axis = 0, .offset = 0.5f };
    candidateAxis_ = 0;
    candidateAxisFrames_ = 0;
    lastRebuildTimeSec_ = -1.0;
    isInitialized_ = false;
    pendingRebuild_ = false;
}

bool SplitStabilizer::Filter(const SpatialSplit& rawSplit,
                             float confidence,
                             double currentTimeSec,
                             SpatialSplit& outStabilizedSplit) noexcept {
    telemetry_.totalFrames++;

    if (!isInitialized_) {
        activeSplit_ = rawSplit;
        isInitialized_ = true;
        lastRebuildTimeSec_ = currentTimeSec;
        telemetry_.rebuildCount++;
        outStabilizedSplit = activeSplit_;
        return true;
    }

    bool axisChanged = false;
    bool offsetChanged = false;

    // 1. Axis Hysteresis Filter
    if (rawSplit.axis != activeSplit_.axis) {
        if (confidence >= config_.minConfidenceMargin) {
            if (rawSplit.axis == candidateAxis_) {
                candidateAxisFrames_++;
                if (candidateAxisFrames_ >= config_.consecutiveFrameThreshold) {
                    activeSplit_.axis = candidateAxis_;
                    candidateAxisFrames_ = 0;
                    telemetry_.axisSwitches++;
                    axisChanged = true;
                }
            } else {
                candidateAxis_ = rawSplit.axis;
                candidateAxisFrames_ = 1;
            }
        } else {
            candidateAxisFrames_ = 0;
        }
    } else {
        candidateAxisFrames_ = 0;
    }

    // 2. Continuous Offset Exponential Moving Average (EMA) & Deadband
    float targetOffset = rawSplit.offset;
    float smoothedOffset = config_.offsetEmaAlpha * targetOffset +
                          (1.0f - config_.offsetEmaAlpha) * activeSplit_.offset;

    if (std::fabs(smoothedOffset - activeSplit_.offset) >= config_.offsetDeadband) {
        activeSplit_.offset = smoothedOffset;
        offsetChanged = true;
    }

    // 3. Rebuild Frequency Rate Limiter (a suppressed change stays pending)
    if (axisChanged || offsetChanged || pendingRebuild_) {
        const double minInterval = (config_.maxRebuildsPerSec > 0)
            ? (1.0 / static_cast<double>(config_.maxRebuildsPerSec))
            : 0.0;

        if (currentTimeSec - lastRebuildTimeSec_ >= minInterval || lastRebuildTimeSec_ < 0.0) {
            lastRebuildTimeSec_ = currentTimeSec;
            pendingRebuild_ = false;
            telemetry_.rebuildCount++;
            outStabilizedSplit = activeSplit_;
            return true;
        } else {
            if (axisChanged || offsetChanged) {
                telemetry_.suppressedRebuildCount++;
            }
            pendingRebuild_ = true;
            outStabilizedSplit = activeSplit_;
            return false;
        }
    }

    outStabilizedSplit = activeSplit_;
    return false;
}

} // namespace nosp::neural
