#include "nosp/benchmark/MetricsCollector.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <thread>
#include <vector>

using nosp::benchmark::BackendMemoryRecord;
using nosp::benchmark::kMaxOffTrajectoryRatio;
using nosp::benchmark::MemoryFootprint;
using nosp::benchmark::MetricsCollector;
using nosp::benchmark::ScopedStopwatch;
using nosp::benchmark::StatisticalSummary;
using nosp::benchmark::TraversalCounters;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

#define CHECK_NEAR(a, b, eps)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (std::fabs((a) - (b)) > (eps)) {                                          \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: |%f - %f| > %f\n",                      \
                         __FILE__, __LINE__, static_cast<double>(a),                 \
                         static_cast<double>(b), static_cast<double>(eps));          \
        }                                                                            \
    } while (0)

void TestResetAndRecording() {
    MetricsCollector collector;
    collector.RecordQueryLatencyUs(10.5);
    collector.RecordQueryLatencyUs(20.5);
    collector.RecordQueryLatencyUs(-5.0); // should be ignored
    collector.RecordInferenceLatencyUs(1.2);

    TraversalCounters tc{
        .nodeTests = 100,
        .primitiveTests = 50,
        .visibleInstances = 25,
        .totalInstances = 1000
    };
    collector.SetCounters(tc);

    CHECK(collector.GetCounters().nodeTests == 100);
    CHECK(collector.GetCounters().visibleInstances == 25);

    auto queryStats = collector.ComputeQueryStatistics();
    CHECK(queryStats.sampleCount == 2);
    CHECK_NEAR(queryStats.mean, 15.5, 1e-6);

    auto inferStats = collector.ComputeInferenceStatistics();
    CHECK(inferStats.sampleCount == 1);
    CHECK_NEAR(inferStats.mean, 1.2, 1e-6);

    collector.Reset();
    CHECK(collector.GetCounters().nodeTests == 0);
    CHECK(collector.ComputeQueryStatistics().sampleCount == 0);
    CHECK(collector.ComputeInferenceStatistics().sampleCount == 0);
}

void TestStatisticalCalculations() {
    // Array: [10, 20, 30, 40, 50]
    // Mean = 30
    // Variance = ((400 + 100 + 0 + 100 + 400)/5) = 200 -> StdDev = sqrt(200) ≈ 14.1421356
    // Min = 10, Max = 50
    // p50 = 30
    std::vector<double> samples = { 10.0, 20.0, 30.0, 40.0, 50.0 };

    auto stats = MetricsCollector::ComputeStatistics(samples);
    CHECK(stats.sampleCount == 5);
    CHECK_NEAR(stats.min, 10.0, 1e-6);
    CHECK_NEAR(stats.max, 50.0, 1e-6);
    CHECK_NEAR(stats.mean, 30.0, 1e-6);
    CHECK_NEAR(stats.stdDev, 14.1421356, 1e-5);
    CHECK_NEAR(stats.p50, 30.0, 1e-6);
    CHECK(stats.p95 >= stats.p50);
    CHECK(stats.p99 >= stats.p95);

    // Empty samples check
    auto emptyStats = MetricsCollector::ComputeStatistics({});
    CHECK(emptyStats.sampleCount == 0);
    CHECK_NEAR(emptyStats.mean, 0.0, 1e-6);
}

void TestMemoryFootprintQuery() {
    MemoryFootprint fp = MetricsCollector::QueryMemoryFootprint();
#ifdef _WIN32
    CHECK(fp.workingSetBytes > 0);
    CHECK(fp.peakWorkingSetBytes >= fp.workingSetBytes);
#else
    CHECK(fp.workingSetBytes >= 0);
#endif
}

void TestScopedStopwatch() {
    double elapsedUs = 0.0;
    {
        ScopedStopwatch sw(&elapsedUs);
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    // Should be at least ~4000 microseconds
    CHECK(elapsedUs > 1000.0);
}

void TestBackendMemoryRecords() {
    MetricsCollector collector;
    CHECK(collector.BackendMemoryRecords().empty());

    collector.RecordBackendMemory(BackendMemoryRecord{
        .backendName = "cpu",
        .memoryUsageBytes = 1024,
        .peakWorkingSetBytes = 2048,
        .nodeAllocationCount = 7
    });
    collector.RecordBackendMemory(BackendMemoryRecord{
        .backendName = "vulkan",
        .memoryUsageBytes = 4096,
        .peakWorkingSetBytes = 8192,
        .nodeAllocationCount = 13
    });

    // Records accumulate in recording order and round-trip all fields.
    auto records = collector.BackendMemoryRecords();
    CHECK(records.size() == 2);
    CHECK(records[0].backendName == "cpu");
    CHECK(records[0].memoryUsageBytes == 1024);
    CHECK(records[0].peakWorkingSetBytes == 2048);
    CHECK(records[0].nodeAllocationCount == 7);
    CHECK(records[1].backendName == "vulkan");
    CHECK(records[1].memoryUsageBytes == 4096);
    CHECK(records[1].peakWorkingSetBytes == 8192);
    CHECK(records[1].nodeAllocationCount == 13);

    // Reset clears the per-backend records.
    collector.Reset();
    CHECK(collector.BackendMemoryRecords().empty());
}

void TestEfficiencyRatioMath() {
    CHECK_NEAR(kMaxOffTrajectoryRatio, 1.20, 1e-12);

    MetricsCollector collector;
    // No sample yet: last ratio is 0.0 and the threshold is considered met.
    CHECK_NEAR(collector.LastEfficiencyRatio(), 0.0, 1e-9);
    CHECK(collector.IsWithinEfficiencyThreshold());
    CHECK(collector.EfficiencyThresholdViolationCount() == 0);

    // Exact C_pred / C_best math, unit and non-unit C_best.
    collector.RecordEfficiencyRatio(1.1, 1.0);
    CHECK_NEAR(collector.LastEfficiencyRatio(), 1.1, 1e-9);
    CHECK(collector.IsWithinEfficiencyThreshold());

    collector.RecordEfficiencyRatio(3.0, 2.0);
    CHECK_NEAR(collector.LastEfficiencyRatio(), 1.5, 1e-9);
    CHECK(!collector.IsWithinEfficiencyThreshold());
    CHECK(collector.EfficiencyThresholdViolationCount() == 1);

    // A ratio of exactly 1.20 is acceptable (<= 1.20).
    collector.RecordEfficiencyRatio(1.20, 1.0);
    CHECK_NEAR(collector.LastEfficiencyRatio(), 1.20, 1e-9);
    CHECK(collector.IsWithinEfficiencyThreshold());
    CHECK(collector.EfficiencyThresholdViolationCount() == 1);

    // 1.21 exceeds the threshold and counts as a violation.
    collector.RecordEfficiencyRatio(1.21, 1.0);
    CHECK_NEAR(collector.LastEfficiencyRatio(), 1.21, 1e-9);
    CHECK(!collector.IsWithinEfficiencyThreshold());
    CHECK(collector.EfficiencyThresholdViolationCount() == 2);
}

void TestEfficiencyRatioRejectsInvalidInput() {
    const double nan = std::nan("");
    const double inf = std::numeric_limits<double>::infinity();

    MetricsCollector collector;
    collector.RecordEfficiencyRatio(1.5, 1.0);
    const double baseline = collector.LastEfficiencyRatio();
    CHECK_NEAR(baseline, 1.5, 1e-9);

    // Non-finite inputs and a non-positive C_best record no sample.
    collector.RecordEfficiencyRatio(nan, 1.0);
    collector.RecordEfficiencyRatio(inf, 1.0);
    collector.RecordEfficiencyRatio(-inf, 1.0);
    collector.RecordEfficiencyRatio(1.0, nan);
    collector.RecordEfficiencyRatio(1.0, inf);
    collector.RecordEfficiencyRatio(1.0, 0.0);
    collector.RecordEfficiencyRatio(1.0, -2.0);

    // Last ratio and statistics are unchanged from the single valid sample.
    CHECK_NEAR(collector.LastEfficiencyRatio(), baseline, 1e-9);
    CHECK(collector.ComputeEfficiencyStatistics().sampleCount == 1);
    CHECK(collector.EfficiencyThresholdViolationCount() == 1);

    // A collector with only rejected inputs keeps the documented defaults.
    MetricsCollector empty;
    empty.RecordEfficiencyRatio(nan, nan);
    empty.RecordEfficiencyRatio(1.0, 0.0);
    CHECK_NEAR(empty.LastEfficiencyRatio(), 0.0, 1e-9);
    CHECK(empty.IsWithinEfficiencyThreshold());
    CHECK(empty.EfficiencyThresholdViolationCount() == 0);
    CHECK(empty.ComputeEfficiencyStatistics().sampleCount == 0);
}

void TestEfficiencyStatistics() {
    MetricsCollector collector;
    collector.RecordEfficiencyRatio(1.0, 1.0); // 1.00
    collector.RecordEfficiencyRatio(1.1, 1.0); // 1.10
    collector.RecordEfficiencyRatio(1.2, 1.0); // 1.20 (at threshold)
    collector.RecordEfficiencyRatio(1.3, 1.0); // 1.30 (violation)
    collector.RecordEfficiencyRatio(1.5, 1.0); // 1.50 (violation)

    auto stats = collector.ComputeEfficiencyStatistics();
    CHECK(stats.sampleCount == 5);
    CHECK_NEAR(stats.mean, 1.22, 1e-9);
    CHECK_NEAR(stats.min, 1.0, 1e-9);
    CHECK_NEAR(stats.max, 1.5, 1e-9);
    CHECK(stats.p50 >= stats.min);
    CHECK(stats.p99 <= stats.max);
    CHECK(collector.EfficiencyThresholdViolationCount() == 2);
    CHECK(!collector.IsWithinEfficiencyThreshold());

    // Reset clears the ratio samples too.
    collector.Reset();
    CHECK_NEAR(collector.LastEfficiencyRatio(), 0.0, 1e-9);
    CHECK(collector.IsWithinEfficiencyThreshold());
    CHECK(collector.EfficiencyThresholdViolationCount() == 0);
    CHECK(collector.ComputeEfficiencyStatistics().sampleCount == 0);
}

} // namespace

int main() {
    std::printf("=== MetricsCollector Unit Tests ===\n");
    TestResetAndRecording();
    TestStatisticalCalculations();
    TestMemoryFootprintQuery();
    TestScopedStopwatch();
    TestBackendMemoryRecords();
    TestEfficiencyRatioMath();
    TestEfficiencyRatioRejectsInvalidInput();
    TestEfficiencyStatistics();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
