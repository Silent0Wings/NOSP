#include "nosp/benchmark/AcceptanceGate.hpp"

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>

using nosp::benchmark::AcceptanceGate;
using nosp::benchmark::AcceptanceThresholds;
using nosp::benchmark::GateInputMetrics;
using nosp::benchmark::GateVerdict;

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

void TestNominalPass() {
    GateInputMetrics metrics{
        .backendName = "NOSP Model 1",
        .inferenceLatencyP99Us = 48.0,
        .traversalReductionPct = 24.5,
        .oracleParityPct = 100.0,
        .steadyStateAllocations = 0
    };

    GateVerdict verdict = AcceptanceGate::Evaluate(metrics);
    CHECK(verdict.passed);
    CHECK(verdict.ruleVerdicts.size() == 4);

    for (const auto& r : verdict.ruleVerdicts) {
        CHECK(r.passed);
    }

    std::string md = verdict.GenerateMarkdownSummary();
    CHECK(!md.empty());
    CHECK(md.find("PASS") != std::string::npos);
}

void TestRegressionViolations() {
    AcceptanceThresholds thresholds{
        .maxInferenceLatencyUs = 100.0,
        .minHeadroomPct = 20.0,
        .minOracleParityPct = 100.0,
        .maxAllowedAllocations = 0
    };

    // Case 1: Latency violation
    {
        GateInputMetrics m{ .backendName = "Test", .inferenceLatencyP99Us = 150.0, .traversalReductionPct = 25.0, .oracleParityPct = 100.0, .steadyStateAllocations = 0 };
        auto v = AcceptanceGate::Evaluate(m, thresholds);
        CHECK(!v.passed);
        CHECK(!v.ruleVerdicts[0].passed);
    }

    // Case 2: Traversal shortfall
    {
        GateInputMetrics m{ .backendName = "Test", .inferenceLatencyP99Us = 50.0, .traversalReductionPct = 15.0, .oracleParityPct = 100.0, .steadyStateAllocations = 0 };
        auto v = AcceptanceGate::Evaluate(m, thresholds);
        CHECK(!v.passed);
        CHECK(!v.ruleVerdicts[1].passed);
    }

    // Case 3: Oracle parity shortfall
    {
        GateInputMetrics m{ .backendName = "Test", .inferenceLatencyP99Us = 50.0, .traversalReductionPct = 25.0, .oracleParityPct = 99.8, .steadyStateAllocations = 0 };
        auto v = AcceptanceGate::Evaluate(m, thresholds);
        CHECK(!v.passed);
        CHECK(!v.ruleVerdicts[2].passed);
    }

    // Case 4: Allocation violation
    {
        GateInputMetrics m{ .backendName = "Test", .inferenceLatencyP99Us = 50.0, .traversalReductionPct = 25.0, .oracleParityPct = 100.0, .steadyStateAllocations = 4 };
        auto v = AcceptanceGate::Evaluate(m, thresholds);
        CHECK(!v.passed);
        CHECK(!v.ruleVerdicts[3].passed);
    }
}

void TestMarkdownExport() {
    std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_acceptance";
    std::filesystem::path reportPath = tempDir / "acceptance_verdict.md";

    GateInputMetrics metrics{
        .backendName = "NOSP Model 2 LUT",
        .inferenceLatencyP99Us = 28.0,
        .traversalReductionPct = 21.0,
        .oracleParityPct = 100.0,
        .steadyStateAllocations = 0
    };

    GateVerdict verdict = AcceptanceGate::Evaluate(metrics);
    CHECK(AcceptanceGate::ExportVerdictMarkdown(reportPath, verdict));
    CHECK(std::filesystem::exists(reportPath));
    CHECK(std::filesystem::file_size(reportPath) > 50);

    std::filesystem::remove_all(tempDir);
}

} // namespace

int main() {
    std::printf("=== AcceptanceGate Unit Tests ===\n");
    TestNominalPass();
    TestRegressionViolations();
    TestMarkdownExport();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
