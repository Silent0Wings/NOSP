#include "nosp/benchmark/AcceptanceGate.hpp"

#include <algorithm>
#include <fstream>
#include <iomanip>
#include <sstream>

#include <nlohmann/json.hpp>

namespace nosp::benchmark {
namespace {

/// Signed, two-decimal percent for reduction figures — a regression must be
/// visibly negative (e.g. "-2.93 %"), never a bare unsigned magnitude.
[[nodiscard]] std::string FormatSignedPercent(double pct) {
    std::ostringstream ss;
    ss << std::showpos << std::fixed << std::setprecision(2) << pct << " %";
    return ss.str();
}

/// Best-effort detection of a traversal-quality rule in a hand-built verdict.
/// Used ONLY to guarantee the counterpart section is never silently omitted:
/// a traversal claim must always be followed by its triangle-test and
/// composite-cost lines, recorded or explicitly "not recorded".
[[nodiscard]] bool IsTraversalRule(const RuleVerdict& r) {
    return r.ruleName.find("Traversal") != std::string::npos ||
           r.measuredOn.find("composite") != std::string::npos;
}

} // namespace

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
    rLatency.measuredOn = "inference latency P99 (us)";
    if (!rLatency.passed) verdict.passed = false;
    verdict.ruleVerdicts.push_back(std::move(rLatency));

    // 2. Traversal Reduction Check — measured on COMPOSITE COST, never on box
    //    tests alone (`gate-on-composite-cost`). Box tests are minimised by a
    //    tree with NO hierarchy (one box test per ray while every triangle is
    //    tested), so the box figure is reported beside the gating figure but
    //    never decides it.
    RuleVerdict rTraversal;
    rTraversal.ruleName = "Ray Traversal Reduction vs Static SAH (composite cost)";
    rTraversal.actualValue = metrics.compositeReductionPct;
    rTraversal.thresholdValue = thresholds.minCompositeHeadroomPct;
    rTraversal.passed = (metrics.compositeReductionPct >= thresholds.minCompositeHeadroomPct);
    rTraversal.measuredOn =
        "composite cost reduction % (Ct*boxTests + Ci*triTests)";
    {
        std::ostringstream msg;
        msg << (rTraversal.passed ? "Composite cost reduction meets threshold"
                                 : "Composite cost reduction below threshold")
            << "; measured on composite cost (Ct=" << metrics.traversalCostCt
            << "*boxTests=" << metrics.boxTests << " + Ci=" << metrics.intersectionCostCi
            << "*triTests=" << metrics.triTests << " = " << metrics.CompositeCost() << ")"
            << "; box-test reduction (informational, never gating) "
            << FormatSignedPercent(metrics.traversalReductionPct)
            << " vs legacy threshold " << thresholds.minHeadroomPct << "%";
        if (metrics.boxTests == 0 && metrics.triTests == 0) {
            msg << "; WARNING: no boxTests/triTests supplied — the composite "
                   "claim cannot be audited";
        }
        if (!rTraversal.passed &&
            metrics.traversalReductionPct >= thresholds.minHeadroomPct) {
            msg << "; box tests alone would have passed, but a hierarchy-less "
                   "tree minimises them, so they never gate this criterion";
        }
        rTraversal.message = msg.str();
    }
    if (!rTraversal.passed) verdict.passed = false;
    verdict.ruleVerdicts.push_back(std::move(rTraversal));

    // 3. Oracle Parity Check
    RuleVerdict rParity;
    rParity.ruleName = "Oracle Visibility Parity";
    rParity.actualValue = metrics.oracleParityPct;
    rParity.thresholdValue = thresholds.minOracleParityPct;
    rParity.passed = (metrics.oracleParityPct >= thresholds.minOracleParityPct);
    rParity.message = rParity.passed ? "100% parity verified" : "Parity mismatch against BruteForceIndex oracle";
    rParity.measuredOn = "oracle parity vs BruteForceIndex (%)";
    if (!rParity.passed) verdict.passed = false;
    verdict.ruleVerdicts.push_back(std::move(rParity));

    // 4. Zero Heap Allocations Check
    RuleVerdict rAlloc;
    rAlloc.ruleName = "Query Loop Dynamic Heap Allocations";
    rAlloc.actualValue = static_cast<double>(metrics.steadyStateAllocations);
    rAlloc.thresholdValue = static_cast<double>(thresholds.maxAllowedAllocations);
    rAlloc.passed = (metrics.steadyStateAllocations <= thresholds.maxAllowedAllocations);
    rAlloc.message = rAlloc.passed ? "Zero allocations verified" : "Detected memory allocation in steady-state loop";
    rAlloc.measuredOn = "steady-state heap allocations (count)";
    if (!rAlloc.passed) verdict.passed = false;
    verdict.ruleVerdicts.push_back(std::move(rAlloc));

    // Multi-metric traversal record (`multi-metric-verdict`): always attached,
    // so the export can never publish the box figure without triTests and the
    // composite cost beside it.
    verdict.traversal.present = true;
    verdict.traversal.boxTests = metrics.boxTests;
    verdict.traversal.triTests = metrics.triTests;
    verdict.traversal.ct = metrics.traversalCostCt;
    verdict.traversal.ci = metrics.intersectionCostCi;
    verdict.traversal.compositeCost = metrics.CompositeCost();
    verdict.traversal.boxReductionPct = metrics.traversalReductionPct;
    verdict.traversal.compositeReductionPct = metrics.compositeReductionPct;
    verdict.traversal.measuredMetric =
        "composite cost reduction % (Ct*boxTests + Ci*triTests)";

    return verdict;
}

std::string GateVerdict::GenerateMarkdownSummary() const {
    std::ostringstream ss;
    ss << "# NOSP Performance Acceptance Gate Verdict\n\n";
    ss << "**Backend:** " << backendName << "  \n";
    ss << "**Overall Status:** " << (passed ? "🟢 **PASS**" : "🔴 **FAIL**") << "\n\n";

    // Multi-metric traversal section (`report-tri-tests-always`): rendered
    // for every verdict that carries a traversal rule, so a traversal
    // improvement can never appear without its triangle-test count and
    // composite-cost counterpart.
    const bool hasTraversalRule = std::any_of(
        ruleVerdicts.begin(), ruleVerdicts.end(),
        [](const RuleVerdict& r) { return IsTraversalRule(r); });
    if (traversal.present || hasTraversalRule) {
        ss << "## Traversal measurement (multi-metric)\n\n";
        ss << "Traversal quality is never one percentage: a single-leaf tree performs\n"
              "exactly ONE box test per ray (the global minimum) while testing every\n"
              "triangle, so box tests alone reward removing the hierarchy. The verdict\n"
              "is measured on the composite cost; the box-test figure is reported\n"
              "beside it and never gates.\n\n";
        ss << "| Figure | Value |\n";
        ss << "|---|:---|\n";
        if (traversal.present) {
            ss << "| Measured on (gating metric) | " << traversal.measuredMetric << " |\n";
            ss << "| boxTests | " << traversal.boxTests << " |\n";
            ss << "| triTests | " << traversal.triTests << " |\n";
            ss << "| Composite cost = Ct*boxTests + Ci*triTests (Ct=" << traversal.ct
               << ", Ci=" << traversal.ci << ") | " << traversal.compositeCost << " |\n";
            ss << "| Box-test reduction (informational, never gates) | "
               << FormatSignedPercent(traversal.boxReductionPct) << " |\n";
            ss << "| Composite-cost reduction (gating) | "
               << FormatSignedPercent(traversal.compositeReductionPct) << " |\n";
        } else {
            // Hand-built verdict without a measurement record: the
            // counterparts are still reported, explicitly marked missing.
            ss << "| Measured on (gating metric) | ⚠ unknown — build verdicts via AcceptanceGate::Evaluate |\n";
            ss << "| boxTests | ⚠ not recorded |\n";
            ss << "| triTests | ⚠ not recorded |\n";
            ss << "| Composite cost = Ct*boxTests + Ci*triTests | ⚠ not recorded |\n";
        }
        ss << "\n";
    }

    ss << "| Criterion | Measured On | Actual Value | Target Threshold | Status | Details |\n";
    ss << "|---|---|:---:|:---:|:---:|---|\n";

    for (const auto& r : ruleVerdicts) {
        ss << "| " << r.ruleName << " | "
           << (r.measuredOn.empty() ? "⚠ unqualified (metric not stated)" : r.measuredOn)
           << " | "
           << r.actualValue << " | "
           << r.thresholdValue << " | "
           << (r.passed ? "✅ PASS" : "❌ FAIL") << " | "
           << r.message << " |\n";
    }

    return ss.str();
}

bool AcceptanceGate::ExportVerdictJson(const std::filesystem::path& path,
                                        const GateVerdict& verdict) {
    if (path.has_parent_path()) {
        std::error_code ec;
        std::filesystem::create_directories(path.parent_path(), ec);
    }

    nlohmann::json j;
    j["backendName"] = verdict.backendName;
    j["passed"] = verdict.passed;
    j["status"] = verdict.passed ? "PASS" : "FAIL";

    nlohmann::json jTrav;
    jTrav["present"] = verdict.traversal.present;
    jTrav["boxTests"] = verdict.traversal.boxTests;
    jTrav["triTests"] = verdict.traversal.triTests;
    jTrav["ct"] = verdict.traversal.ct;
    jTrav["ci"] = verdict.traversal.ci;
    jTrav["compositeCost"] = verdict.traversal.compositeCost;
    jTrav["boxReductionPct"] = verdict.traversal.boxReductionPct;
    jTrav["compositeReductionPct"] = verdict.traversal.compositeReductionPct;
    jTrav["measuredMetric"] = verdict.traversal.measuredMetric;
    j["traversal"] = jTrav;

    nlohmann::json jRules = nlohmann::json::array();
    for (const auto& r : verdict.ruleVerdicts) {
        nlohmann::json jr;
        jr["ruleName"] = r.ruleName;
        jr["passed"] = r.passed;
        jr["actualValue"] = r.actualValue;
        jr["thresholdValue"] = r.thresholdValue;
        jr["message"] = r.message;
        jr["measuredOn"] = r.measuredOn;
        jRules.push_back(jr);
    }
    j["rules"] = jRules;

    std::ofstream out(path);
    if (!out) return false;
    out << j.dump(4);
    return out.good();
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
