#pragma once

#include "nosp/Core.hpp"

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::benchmark {

/// Maximum acceptable off-trajectory traversal efficiency ratio.
///
/// The off-trajectory efficiency ratio is defined as C_pred / C_best, where
/// C_pred is the cost of the predicted (chosen) partition and C_best is the
/// cost of the best available partition. The model-2 LUT generalization
/// design triggers its conservative fallback only when the ratio EXCEEDS this
/// threshold, so a ratio of exactly 1.20 is still acceptable (20% overhead
/// over the ground-truth optimal partition).
inline constexpr double kMaxOffTrajectoryRatio = 1.20;

/// Per-backend memory and node-allocation telemetry record.
struct BackendMemoryRecord {
    std::string backendName;
    std::size_t memoryUsageBytes = 0;
    std::size_t peakWorkingSetBytes = 0;
    std::size_t nodeAllocationCount = 0;
};

/// Traversal and query statistics collected during benchmark passes.
struct TraversalCounters {
    std::uint64_t nodeTests = 0;
    std::uint64_t primitiveTests = 0;
    std::uint64_t visibleInstances = 0;
    std::uint64_t totalInstances = 0;
};

/// High-resolution CPU timing breakdown.
struct TimingBreakdown {
    double queryTimeUs = 0.0;
    double updateTimeUs = 0.0;
    double buildTimeMs = 0.0;
    double neuralInferenceTimeUs = 0.0;
    double instanceSubmissionTimeUs = 0.0;
};

/// Aggregated statistical summary.
struct StatisticalSummary {
    double mean = 0.0;
    double min = 0.0;
    double max = 0.0;
    double stdDev = 0.0;
    double p50 = 0.0;
    double p95 = 0.0;
    double p99 = 0.0;
    std::size_t sampleCount = 0;
};

/// Process memory footprint information.
struct MemoryFootprint {
    std::size_t workingSetBytes = 0;
    std::size_t peakWorkingSetBytes = 0;
    std::size_t privateBytes = 0;
};

/// Metrics and telemetry collector for benchmarking.
class MetricsCollector {
public:
    MetricsCollector() = default;

    /// Reset all tracked metrics.
    void Reset() noexcept;

    /// Record a query latency sample in microseconds.
    void RecordQueryLatencyUs(double us);

    /// Record an inference latency sample in microseconds.
    void RecordInferenceLatencyUs(double us);

    /// Record per-backend memory usage and node-allocation telemetry.
    /// This is a setup/telemetry path; allocation here is expected.
    void RecordBackendMemory(const BackendMemoryRecord& record);

    /// Access the recorded per-backend memory telemetry, in recording order.
    [[nodiscard]] std::span<const BackendMemoryRecord> BackendMemoryRecords() const noexcept {
        return backendMemoryRecords_;
    }

    /// Record one off-trajectory traversal efficiency sample.
    ///
    /// Computes and stores C_pred / C_best. Non-finite inputs and a
    /// non-positive C_best are ignored, leaving the stored samples unchanged.
    void RecordEfficiencyRatio(double cPred, double cBest);

    /// Most recently recorded efficiency ratio, or 0.0 when none was recorded.
    [[nodiscard]] double LastEfficiencyRatio() const noexcept {
        return efficiencyRatios_.empty() ? 0.0 : efficiencyRatios_.back();
    }

    /// True when no sample was recorded, or the last sample is within
    /// kMaxOffTrajectoryRatio (i.e. ratio <= 1.20).
    [[nodiscard]] bool IsWithinEfficiencyThreshold() const noexcept {
        return efficiencyRatios_.empty() || efficiencyRatios_.back() <= kMaxOffTrajectoryRatio;
    }

    /// Number of recorded samples that exceeded kMaxOffTrajectoryRatio.
    [[nodiscard]] std::size_t EfficiencyThresholdViolationCount() const noexcept;

    /// Calculate statistical summary over recorded efficiency ratios.
    [[nodiscard]] StatisticalSummary ComputeEfficiencyStatistics() const;

    /// Set traversal counters for the most recent query pass.
    void SetCounters(const TraversalCounters& counters) noexcept { counters_ = counters; }

    [[nodiscard]] const TraversalCounters& GetCounters() const noexcept { return counters_; }

    /// Calculate statistical summary over recorded query latencies.
    [[nodiscard]] StatisticalSummary ComputeQueryStatistics() const;

    /// Calculate statistical summary over recorded inference latencies.
    [[nodiscard]] StatisticalSummary ComputeInferenceStatistics() const;

    /// Query current process memory usage (cross-platform / Windows K32).
    [[nodiscard]] static MemoryFootprint QueryMemoryFootprint();

    /// Calculate statistical distribution from arbitrary numeric samples.
    [[nodiscard]] static StatisticalSummary ComputeStatistics(std::span<const double> samples);

private:
    TraversalCounters counters_;
    std::vector<double> queryLatenciesUs_;
    std::vector<double> inferenceLatenciesUs_;
    std::vector<BackendMemoryRecord> backendMemoryRecords_;
    std::vector<double> efficiencyRatios_;
};

/// High-precision scoped stopwatch.
class ScopedStopwatch {
public:
    using Clock = std::chrono::steady_clock;

    explicit ScopedStopwatch(double* outElapsedUs)
        : outElapsedUs_(outElapsedUs), start_(Clock::now()) {}

    ~ScopedStopwatch() {
        if (outElapsedUs_) {
            auto end = Clock::now();
            auto diff = std::chrono::duration<double, std::micro>(end - start_).count();
            *outElapsedUs_ = diff;
        }
    }

    ScopedStopwatch(const ScopedStopwatch&) = delete;
    ScopedStopwatch& operator=(const ScopedStopwatch&) = delete;

private:
    double* outElapsedUs_;
    Clock::time_point start_;
};

} // namespace nosp::benchmark
