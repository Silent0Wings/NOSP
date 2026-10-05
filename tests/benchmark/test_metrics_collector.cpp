#include "nosp/benchmark/MetricsCollector.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <vector>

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

} // namespace

int main() {
    std::printf("=== MetricsCollector Unit Tests ===\n");
    TestResetAndRecording();
    TestStatisticalCalculations();
    TestMemoryFootprintQuery();
    TestScopedStopwatch();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
