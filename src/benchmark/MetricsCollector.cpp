#include "nosp/benchmark/MetricsCollector.hpp"

#include <algorithm>
#include <cmath>
#include <numeric>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOGDI
#define NOUSER
#include <windows.h>
#include <psapi.h>
#endif

namespace nosp::benchmark {

void MetricsCollector::Reset() noexcept {
    counters_ = TraversalCounters{};
    queryLatenciesUs_.clear();
    inferenceLatenciesUs_.clear();
}

void MetricsCollector::RecordQueryLatencyUs(double us) {
    if (us >= 0.0) {
        queryLatenciesUs_.push_back(us);
    }
}

void MetricsCollector::RecordInferenceLatencyUs(double us) {
    if (us >= 0.0) {
        inferenceLatenciesUs_.push_back(us);
    }
}

StatisticalSummary MetricsCollector::ComputeQueryStatistics() const {
    return ComputeStatistics(queryLatenciesUs_);
}

StatisticalSummary MetricsCollector::ComputeInferenceStatistics() const {
    return ComputeStatistics(inferenceLatenciesUs_);
}

StatisticalSummary MetricsCollector::ComputeStatistics(std::span<const double> samples) {
    StatisticalSummary summary{};
    if (samples.empty()) {
        return summary;
    }

    summary.sampleCount = samples.size();
    summary.min = samples[0];
    summary.max = samples[0];

    double sum = 0.0;
    for (double val : samples) {
        sum += val;
        if (val < summary.min) summary.min = val;
        if (val > summary.max) summary.max = val;
    }

    summary.mean = sum / static_cast<double>(samples.size());

    double sumSqDiff = 0.0;
    for (double val : samples) {
        double diff = val - summary.mean;
        sumSqDiff += diff * diff;
    }
    summary.stdDev = std::sqrt(sumSqDiff / static_cast<double>(samples.size()));

    std::vector<double> sorted(samples.begin(), samples.end());
    std::sort(sorted.begin(), sorted.end());

    auto getPercentile = [&](double p) -> double {
        if (sorted.empty()) return 0.0;
        double rank = p * static_cast<double>(sorted.size() - 1);
        auto low = static_cast<std::size_t>(std::floor(rank));
        auto high = static_cast<std::size_t>(std::ceil(rank));
        double weight = rank - static_cast<double>(low);
        return sorted[low] * (1.0 - weight) + sorted[high] * weight;
    };

    summary.p50 = getPercentile(0.50);
    summary.p95 = getPercentile(0.95);
    summary.p99 = getPercentile(0.99);

    return summary;
}

MemoryFootprint MetricsCollector::QueryMemoryFootprint() {
    MemoryFootprint fp{};

#ifdef _WIN32
    PROCESS_MEMORY_COUNTERS_EX pmc{};
    if (GetProcessMemoryInfo(GetCurrentProcess(),
                             reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&pmc),
                             sizeof(pmc))) {
        fp.workingSetBytes = pmc.WorkingSetSize;
        fp.peakWorkingSetBytes = pmc.PeakWorkingSetSize;
        fp.privateBytes = pmc.PrivateUsage;
    }
#endif

    return fp;
}

} // namespace nosp::benchmark
