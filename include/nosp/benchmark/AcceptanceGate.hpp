#pragma once

#include <cstddef>
#include <filesystem>
#include <string>
#include <vector>

namespace nosp::benchmark {

/// Criteria thresholds for performance and correctness gate.
struct AcceptanceThresholds {
    double maxInferenceLatencyUs = 500.0;  ///< P99 latency target (< 0.5 ms CPU)
    double minHeadroomPct = 20.0;          ///< >= 20% ray-box traversal reduction
    double minOracleParityPct = 100.0;     ///< 100% parity with Brute Force oracle
    std::size_t maxAllowedAllocations = 0; ///< Zero dynamic heap allocations
};

/// Observed metrics evaluated by the gate.
struct GateInputMetrics {
    std::string backendName;
    double inferenceLatencyP99Us = 0.0;
    double traversalReductionPct = 0.0;
    double oracleParityPct = 100.0;
    std::size_t steadyStateAllocations = 0;
};

/// Individual rule verdict.
struct RuleVerdict {
    std::string ruleName;
    bool passed = false;
    double actualValue = 0.0;
    double thresholdValue = 0.0;
    std::string message;
};

/// Comprehensive acceptance evaluation verdict.
struct GateVerdict {
    bool passed = false;
    std::string backendName;
    std::vector<RuleVerdict> ruleVerdicts;

    [[nodiscard]] std::string GenerateMarkdownSummary() const;
};

/// Automated pass/fail acceptance gate for CI and release validation.
class AcceptanceGate {
public:
    /// Evaluate metrics against acceptance thresholds.
    [[nodiscard]] static GateVerdict Evaluate(const GateInputMetrics& metrics,
                                              const AcceptanceThresholds& thresholds = {});

    /// Export verdict report to a Markdown file.
    [[nodiscard]] static bool ExportVerdictMarkdown(const std::filesystem::path& path,
                                                    const GateVerdict& verdict);
};

} // namespace nosp::benchmark
