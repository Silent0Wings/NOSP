#include "nosp/benchmark/AcceptanceGate.hpp"

#include <fstream>
#include <sstream>

namespace nosp::benchmark {

GateVerdict AcceptanceGate::Evaluate(const GateInputMetrics& metrics,
                                     const AcceptanceThresholds& thresholds) {
    GateVerdict verdict;
    verdict.backendName = metrics.backendName;
    verdict.passed = true;

    // 1. Latency Target Check
    RuleVerdict rLatency;
    rLatency.ruleName = "Neural Inference Latency (P99)";
    rLatency.actualValue = metrics.inferenceLatencyP99Us;
    rLatency.thresholdValue = thresholds.maxInferenceLatencyUs;
    rLatency.passed = (metrics.inferenceLatencyP99Us <= thresholds.maxInferenceLatencyUs);
    rLatency.message = rLatency.passed ? "Meets latency budget" : "Exceeds max allowable latency budget";
    if (!rLatency.passed) verdict.passed = false;
    verdict.ruleVerdicts.push_back(std::move(rLatency));

    // 2. Traversal Reduction Check
    RuleVerdict rTraversal;
    rTraversal.ruleName = "Ray Traversal Reduction vs Static SAH";
    rTraversal.actualValue = metrics.traversalReductionPct;
    rTraversal.thresholdValue = thresholds.minHeadroomPct;
    rTraversal.passed = (metrics.traversalReductionPct >= thresholds.minHeadroomPct);
    rTraversal.message = rTraversal.passed ? "Sufficient traversal reduction" : "Insufficient headroom recovery";
    if (!rTraversal.passed) verdict.passed = false;
    verdict.ruleVerdicts.push_back(std::move(rTraversal));

    // 3. Oracle Parity Check
    RuleVerdict rParity;
    rParity.ruleName = "Oracle Visibility Parity";
    rParity.actualValue = metrics.oracleParityPct;
    rParity.thresholdValue = thresholds.minOracleParityPct;
    rParity.passed = (metrics.oracleParityPct >= thresholds.minOracleParityPct);
    rParity.message = rParity.passed ? "100% parity verified" : "Parity mismatch against BruteForceIndex oracle";
    if (!rParity.passed) verdict.passed = false;
    verdict.ruleVerdicts.push_back(std::move(rParity));

    // 4. Zero Heap Allocations Check
    RuleVerdict rAlloc;
    rAlloc.ruleName = "Query Loop Dynamic Heap Allocations";
    rAlloc.actualValue = static_cast<double>(metrics.steadyStateAllocations);
    rAlloc.thresholdValue = static_cast<double>(thresholds.maxAllowedAllocations);
    rAlloc.passed = (metrics.steadyStateAllocations <= thresholds.maxAllowedAllocations);
    rAlloc.message = rAlloc.passed ? "Zero allocations verified" : "Detected memory allocation in steady-state loop";
    if (!rAlloc.passed) verdict.passed = false;
    verdict.ruleVerdicts.push_back(std::move(rAlloc));

    return verdict;
}

std::string GateVerdict::GenerateMarkdownSummary() const {
    std::ostringstream ss;
    ss << "# NOSP Performance Acceptance Gate Verdict\n\n";
    ss << "**Backend:** " << backendName << "  \n";
    ss << "**Overall Status:** " << (passed ? "🟢 **PASS**" : "🔴 **FAIL**") << "\n\n";

    ss << "| Criterion | Actual Value | Target Threshold | Status | Details |\n";
    ss << "|---|:---:|:---:|:---:|---|\n";

    for (const auto& r : ruleVerdicts) {
        ss << "| " << r.ruleName << " | "
           << r.actualValue << " | "
           << r.thresholdValue << " | "
           << (r.passed ? "✅ PASS" : "❌ FAIL") << " | "
           << r.message << " |\n";
    }

    return ss.str();
}

bool AcceptanceGate::ExportVerdictMarkdown(const std::filesystem::path& path,
                                           const GateVerdict& verdict) {
    if (path.has_parent_path()) {
        std::error_code ec;
        std::filesystem::create_directories(path.parent_path(), ec);
    }

    std::ofstream out(path);
    if (!out) return false;
    out << verdict.GenerateMarkdownSummary();
    return out.good();
}

} // namespace nosp::benchmark
