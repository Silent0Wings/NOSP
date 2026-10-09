#pragma once

#include "nosp/spatial/TraversalKernel.hpp"

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

namespace nosp::benchmark {

/// Criteria thresholds for performance and correctness gate.
struct AcceptanceThresholds {
    double maxInferenceLatencyUs = 500.0;  ///< P99 latency target (< 0.5 ms CPU)

    /// LEGACY box-test reduction threshold (percent).
    ///
    /// Informational only since backlog `box-test-metric-is-gameable`: box
    /// tests alone are minimised by a tree with NO hierarchy (one box test per
    /// ray while every triangle is tested), so the traversal verdict NEVER
    /// gates on this value. It is still reported beside the gating figure so
    /// the two numbers can be compared directly.
    double minHeadroomPct = 20.0;

    /// GATING traversal threshold (percent): minimum reduction of the
    /// COMPOSITE traversal cost `Ct*boxTests + Ci*triTests` versus the
    /// baseline. The traversal verdict passes only on this metric, never on
    /// box tests alone. Mirrors the repo's ground-truth cost contract
    /// (PartitionConfigSchema defaults Ct = 1.0, Ci = 1.2).
    double minCompositeHeadroomPct = 20.0;

    double minOracleParityPct = 100.0;     ///< 100% parity with Brute Force oracle
    std::size_t maxAllowedAllocations = 0; ///< Zero dynamic heap allocations
};

/// Observed metrics evaluated by the gate.
///
/// Traversal quality is a COUPLED three-figure claim (`report-tri-tests-
/// always`): a box-test reduction is only meaningful beside the triangle-test
/// count it was bought with and the composite cost both imply. Supply all of
/// them — `AcceptanceGate::Evaluate` always publishes them together, and the
/// traversal verdict is scored on `compositeReductionPct` alone
/// (`gate-on-composite-cost`). Leaving the composite fields at their defaults
/// (0.0) fails the traversal criterion, so box tests can never pass the gate
/// on their own.
struct GateInputMetrics {
    std::string backendName;
    double inferenceLatencyP99Us = 0.0;

    /// Reduction versus the baseline, in percent.
    double traversalReductionPct = 0.0; ///< box-test reduction — INFORMATIONAL, never gating
    double compositeReductionPct = 0.0; ///< composite-cost reduction — GATING metric

    /// Measured traversal work of this run; always reported together with the
    /// reduction figures above (never a bare box-test count).
    std::uint64_t boxTests = 0;          ///< box tests performed
    std::uint64_t triTests = 0;          ///< triangle tests performed
    double traversalCostCt = 1.0;        ///< Ct used for the composite (repo default 1.0)
    double intersectionCostCi = 1.2;     ///< Ci used for the composite (repo default 1.2)

    double oracleParityPct = 100.0;
    std::size_t steadyStateAllocations = 0;

    /// Composite traversal cost `Ct*boxTests + Ci*triTests` for this run —
    /// the figure published beside every box-test number.
    [[nodiscard]] double CompositeCost() const {
        return spatial::CompositeTraversalCost(boxTests, triTests,
                                               traversalCostCt, intersectionCostCi);
    }
};

/// Individual rule verdict.
struct RuleVerdict {
    std::string ruleName;
    bool passed = false;
    double actualValue = 0.0;
    double thresholdValue = 0.0;
    std::string message;
    /// Qualified name of the metric `actualValue` was measured on (e.g.
    /// "composite cost reduction % (Ct*boxTests + Ci*triTests)"). Empty only
    /// for hand-built verdicts, which the markdown export flags as
    /// "unqualified" — a verdict must state its metric, not publish a naked
    /// percentage.
    std::string measuredOn;
};

/// The coupled traversal figures behind the traversal rule
/// (`multi-metric-verdict`). `AcceptanceGate::Evaluate` always records one,
/// and `GateVerdict::GenerateMarkdownSummary` always renders it next to the
/// box-test figure — a traversal improvement is never published without its
/// triangle-test count and composite cost.
struct TraversalMeasurement {
    bool present = false;                ///< true once a measurement is attached
    std::uint64_t boxTests = 0;          ///< box tests of the candidate
    std::uint64_t triTests = 0;          ///< triangle tests of the candidate
    double ct = 1.0;                     ///< Ct used for the composite cost
    double ci = 1.2;                     ///< Ci used for the composite cost
    double compositeCost = 0.0;          ///< Ct*boxTests + Ci*triTests
    double boxReductionPct = 0.0;        ///< box-test reduction (informational)
    double compositeReductionPct = 0.0;  ///< composite-cost reduction (gating)
    std::string measuredMetric;          ///< qualified name of the gating metric
};

/// Comprehensive acceptance evaluation verdict.
struct GateVerdict {
    bool passed = false;
    std::string backendName;

    /// Multi-metric traversal record backing the traversal rule. Produced by
    /// `Evaluate`; if you build a `GateVerdict` by hand, either fill this in
    /// or the export will report the traversal rule with its counterparts
    /// marked "not recorded" instead of silently omitting them.
    TraversalMeasurement traversal;

    std::vector<RuleVerdict> ruleVerdicts;

    [[nodiscard]] std::string GenerateMarkdownSummary() const;
};

/// Automated pass/fail acceptance gate for CI and release validation.
///
/// Produce verdicts through `Evaluate`: it is the only path that guarantees
/// every traversal claim carries its `triTests` and composite-cost
/// counterparts and that the traversal rule is measured on composite cost
/// rather than box tests.
class AcceptanceGate {
public:
    /// Evaluate metrics against acceptance thresholds. The traversal rule is
    /// decided by `compositeReductionPct >= minCompositeHeadroomPct`; the
    /// box-test reduction (`traversalReductionPct` vs `minHeadroomPct`) is
    /// reported but never gates.
    [[nodiscard]] static GateVerdict Evaluate(const GateInputMetrics& metrics,
                                              const AcceptanceThresholds& thresholds = {});

    /// Export verdict report to a machine-readable JSON file.
    [[nodiscard]] static bool ExportVerdictJson(const std::filesystem::path& path,
                                                const GateVerdict& verdict);

    /// Export verdict report (multi-metric summary included) to a Markdown file.
    [[nodiscard]] static bool ExportVerdictMarkdown(const std::filesystem::path& path,
                                                    const GateVerdict& verdict);
};

} // namespace nosp::benchmark
