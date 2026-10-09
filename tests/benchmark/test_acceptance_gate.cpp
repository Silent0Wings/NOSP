// Acceptance gate tests — backlog `box-test-metric-is-gameable`.
//
// The gate's traversal criterion must be un-gameable: a metrics set with a
// great BOX-test reduction but a terrible COMPOSITE cost (Ct*boxTests +
// Ci*triTests) has to fail, and every published traversal figure must carry
// its triangle-test count and composite cost beside it.

#include "nosp/benchmark/AcceptanceGate.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>

using nosp::benchmark::AcceptanceGate;
using nosp::benchmark::AcceptanceThresholds;
using nosp::benchmark::GateInputMetrics;
using nosp::benchmark::GateVerdict;
using nosp::benchmark::RuleVerdict;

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

/// Full metrics set: good box AND good composite figures, with the traversal
/// counts that make both auditable.
GateInputMetrics NominalMetrics() {
    GateInputMetrics m{};
    m.backendName = "NOSP Model 1";
    m.inferenceLatencyP99Us = 48.0;
    m.traversalReductionPct = 24.5; // box-test reduction (informational)
    m.compositeReductionPct = 24.5; // composite-cost reduction (gating)
    m.boxTests = 800;
    m.triTests = 1000;              // composite = 1*800 + 1.2*1000 = 2000
    m.oracleParityPct = 100.0;
    m.steadyStateAllocations = 0;
    return m;
}

void TestNominalPass() {
    GateInputMetrics metrics = NominalMetrics();

    GateVerdict verdict = AcceptanceGate::Evaluate(metrics);
    CHECK(verdict.passed);
    CHECK(verdict.ruleVerdicts.size() == 4);

    for (const auto& r : verdict.ruleVerdicts) {
        CHECK(r.passed);
        // Every rule states the metric it was measured on (`multi-metric-verdict`).
        CHECK(!r.measuredOn.empty());
    }

    // The traversal rule is measured on COMPOSITE cost, not box tests.
    const RuleVerdict& rTraversal = verdict.ruleVerdicts[1];
    CHECK(rTraversal.measuredOn.find("composite") != std::string::npos);
    CHECK(rTraversal.actualValue == metrics.compositeReductionPct);

    // Structural counterparts: boxTests, triTests and the composite cost are
    // always attached to the verdict (`report-tri-tests-always`).
    CHECK(verdict.traversal.present);
    CHECK(verdict.traversal.boxTests == 800);
    CHECK(verdict.traversal.triTests == 1000);
    CHECK(std::abs(verdict.traversal.compositeCost - 2000.0) < 1e-9);
    CHECK(std::abs(metrics.CompositeCost() - 2000.0) < 1e-9);
    CHECK(verdict.traversal.boxReductionPct == 24.5);
    CHECK(verdict.traversal.compositeReductionPct == 24.5);

    std::string md = verdict.GenerateMarkdownSummary();
    CHECK(!md.empty());
    CHECK(md.find("PASS") != std::string::npos);
    CHECK(md.find("Measured On") != std::string::npos);  // qualified metric column
    CHECK(md.find("Measured on (gating metric)") != std::string::npos);
    CHECK(md.find("triTests") != std::string::npos);     // triangle tests beside box
    CHECK(md.find("Composite cost") != std::string::npos);
    CHECK(md.find("boxTests") != std::string::npos);
    CHECK(md.find("unqualified") == std::string::npos);  // no naked percentages
}

void TestRegressionViolations() {
    AcceptanceThresholds thresholds{
        .maxInferenceLatencyUs = 100.0,
        .minHeadroomPct = 20.0,
        .minCompositeHeadroomPct = 20.0,
        .minOracleParityPct = 100.0,
        .maxAllowedAllocations = 0
    };

    // Case 1: Latency violation
    {
        GateInputMetrics m{};
        m.backendName = "Test";
        m.inferenceLatencyP99Us = 150.0;
        m.traversalReductionPct = 25.0;
        m.compositeReductionPct = 25.0;
        m.oracleParityPct = 100.0;
        auto v = AcceptanceGate::Evaluate(m, thresholds);
        CHECK(!v.passed);
        CHECK(!v.ruleVerdicts[0].passed);
    }

    // Case 2: Traversal shortfall (measured on composite cost)
    {
        GateInputMetrics m{};
        m.backendName = "Test";
        m.inferenceLatencyP99Us = 50.0;
        m.traversalReductionPct = 15.0;
        m.compositeReductionPct = 15.0; // below the 20% composite threshold
        m.oracleParityPct = 100.0;
        auto v = AcceptanceGate::Evaluate(m, thresholds);
        CHECK(!v.passed);
        CHECK(!v.ruleVerdicts[1].passed);
    }

    // Case 3: Oracle parity shortfall
    {
        GateInputMetrics m{};
        m.backendName = "Test";
        m.inferenceLatencyP99Us = 50.0;
        m.traversalReductionPct = 25.0;
        m.compositeReductionPct = 25.0;
        m.oracleParityPct = 99.8;
        auto v = AcceptanceGate::Evaluate(m, thresholds);
        CHECK(!v.passed);
        CHECK(!v.ruleVerdicts[2].passed);
    }

    // Case 4: Allocation violation
    {
        GateInputMetrics m{};
        m.backendName = "Test";
        m.inferenceLatencyP99Us = 50.0;
        m.traversalReductionPct = 25.0;
        m.compositeReductionPct = 25.0;
        m.oracleParityPct = 100.0;
        m.steadyStateAllocations = 4;
        auto v = AcceptanceGate::Evaluate(m, thresholds);
        CHECK(!v.passed);
        CHECK(!v.ruleVerdicts[3].passed);
    }
}

// ---------------------------------------------------------------------------
// THE Done-when case: the exact artifact that produced the false
// "+23.09% MET". The single-leaf tree records the global box-test minimum
// (1 per ray) while testing all 4,968 bunny triangles per ray; on composite
// cost the same run measures -2.93%. A great box figure with a terrible
// composite MUST NOT pass the traversal criterion.
// ---------------------------------------------------------------------------
void TestBoxTestGameDoesNotPass() {
    GateInputMetrics m{};
    m.backendName = "Single-leaf exploit";
    m.inferenceLatencyP99Us = 48.0;
    m.traversalReductionPct = 23.09; // the false "+23.09% MET" (box tests)
    m.compositeReductionPct = -2.93; // the same run on composite cost
    m.boxTests = 1;                  // one box test per ray: the global minimum
    m.triTests = 4968;               // ...while testing every bunny triangle
    m.oracleParityPct = 100.0;
    m.steadyStateAllocations = 0;

    GateVerdict v = AcceptanceGate::Evaluate(m); // default thresholds
    CHECK(!v.passed);                            // must NOT pass
    CHECK(v.ruleVerdicts.size() == 4);
    CHECK(!v.ruleVerdicts[1].passed);            // traversal rule fails on composite
    CHECK(v.ruleVerdicts[1].actualValue < 0.0);
    CHECK(v.ruleVerdicts[1].thresholdValue == 20.0);
    CHECK(v.ruleVerdicts[1].measuredOn.find("composite") != std::string::npos);
    // The message names the trap explicitly.
    CHECK(v.ruleVerdicts[1].message.find("box tests alone would have passed") !=
          std::string::npos);

    // Counterparts are attached structurally...
    CHECK(v.traversal.present);
    CHECK(v.traversal.boxTests == 1);
    CHECK(v.traversal.triTests == 4968);
    CHECK(std::abs(v.traversal.compositeCost - (1.0 + 1.2 * 4968.0)) < 1e-6);
    CHECK(v.traversal.boxReductionPct == 23.09);
    CHECK(v.traversal.compositeReductionPct == -2.93);

    // ...and emitted in the exported verdict beside the box figure.
    std::string md = v.GenerateMarkdownSummary();
    CHECK(md.find("FAIL") != std::string::npos);
    CHECK(md.find("triTests") != std::string::npos);
    CHECK(md.find("5962.6") != std::string::npos); // composite cost figure
    CHECK(md.find("23.09") != std::string::npos);  // box figure still reported
    CHECK(md.find("-2.93") != std::string::npos);  // ...next to the composite one
}

// ---------------------------------------------------------------------------
// The gate must not pass on box tests alone: supplying ONLY the legacy box
// figure (the pre-`gate-on-composite-cost` call shape) fails the traversal
// criterion, and the export still reports triTests/composite alongside.
// ---------------------------------------------------------------------------
void TestBoxOnlyMetricsCannotPass() {
    GateInputMetrics m{
        .backendName = "Box-only claim",
        .inferenceLatencyP99Us = 48.0,
        .traversalReductionPct = 24.5, // great box number, no composite supplied
        .oracleParityPct = 100.0,
        .steadyStateAllocations = 0
    };

    GateVerdict v = AcceptanceGate::Evaluate(m);
    CHECK(!v.passed); // composite defaults to 0.0 -> below any sane threshold
    CHECK(!v.ruleVerdicts[1].passed);
    CHECK(v.ruleVerdicts[1].message.find("WARNING: no boxTests/triTests") !=
          std::string::npos);

    std::string md = v.GenerateMarkdownSummary();
    CHECK(md.find("triTests") != std::string::npos);
    CHECK(md.find("Composite cost") != std::string::npos);
    CHECK(md.find("box-test reduction (informational") != std::string::npos ||
          md.find("Box-test reduction") != std::string::npos);
}

// ---------------------------------------------------------------------------
// Symmetric guarantee: the legacy box threshold never gates either. Weak box
// numbers with a strong composite still pass, because composite cost is the
// ground truth (`gate-on-composite-cost` semantics documented in the header).
// ---------------------------------------------------------------------------
void TestCompositeIsTheOnlyGatingMetric() {
    AcceptanceThresholds thresholds; // defaults: minHeadroomPct = 20,
                                     // minCompositeHeadroomPct = 20
    GateInputMetrics m{};
    m.backendName = "Composite win";
    m.inferenceLatencyP99Us = 50.0;
    m.traversalReductionPct = 5.0;  // weak box figure (below the legacy 20%)
    m.compositeReductionPct = 25.0; // strong composite figure
    m.boxTests = 900;
    m.triTests = 500;
    m.oracleParityPct = 100.0;

    GateVerdict v = AcceptanceGate::Evaluate(m, thresholds);
    CHECK(v.passed);
    CHECK(v.ruleVerdicts[1].passed);
    CHECK(v.ruleVerdicts[1].actualValue == 25.0);
    CHECK(v.ruleVerdicts[1].thresholdValue == 20.0);
    CHECK(v.ruleVerdicts[1].message.find("informational, never gating") !=
          std::string::npos);
}

// ---------------------------------------------------------------------------
// A hand-built verdict (a consumer bypassing Evaluate) still cannot report a
// traversal rule without its triangle-test and composite-cost lines: the
// export renders them as explicit "not recorded" entries and flags the rule
// as unqualified.
// ---------------------------------------------------------------------------
void TestHandBuiltVerdictStillReportsCounterparts() {
    GateVerdict v;
    v.backendName = "hand-built";
    v.passed = true;
    RuleVerdict r;
    r.ruleName = "Ray Traversal Reduction vs Static SAH";
    r.actualValue = 23.09;
    r.thresholdValue = 20.0;
    r.passed = true;
    v.ruleVerdicts.push_back(r);

    std::string md = v.GenerateMarkdownSummary();
    CHECK(md.find("triTests") != std::string::npos);
    CHECK(md.find("Composite cost") != std::string::npos);
    CHECK(md.find("not recorded") != std::string::npos);  // counterparts not omitted
    CHECK(md.find("⚠ unqualified") != std::string::npos); // metric must be stated
}

void TestMarkdownExport() {
    std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_acceptance";
    std::filesystem::path reportPath = tempDir / "acceptance_verdict.md";

    GateInputMetrics metrics = NominalMetrics();
    metrics.backendName = "NOSP Model 2 LUT";
    metrics.inferenceLatencyP99Us = 28.0;
    metrics.traversalReductionPct = 21.0;
    metrics.compositeReductionPct = 21.0;

    GateVerdict verdict = AcceptanceGate::Evaluate(metrics);
    CHECK(AcceptanceGate::ExportVerdictMarkdown(reportPath, verdict));
    CHECK(std::filesystem::exists(reportPath));
    CHECK(std::filesystem::file_size(reportPath) > 50);

    // The exported file itself must carry the multi-metric traversal figures.
    std::string exported;
    {
        std::ifstream in(reportPath);
        exported.assign((std::istreambuf_iterator<char>(in)),
                        std::istreambuf_iterator<char>());
    } // close before remove_all (Windows cannot delete an open file)
    CHECK(exported.find("Measured On") != std::string::npos);
    CHECK(exported.find("triTests") != std::string::npos);
    CHECK(exported.find("Composite cost") != std::string::npos);
    CHECK(exported.find("boxTests") != std::string::npos);

    std::filesystem::remove_all(tempDir);
}

void TestJsonExport() {
    GateInputMetrics metrics = NominalMetrics();
    GateVerdict verdict = AcceptanceGate::Evaluate(metrics);

    std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_gate_test_json";
    std::filesystem::path reportPath = tempDir / "acceptance_verdict.json";

    CHECK(AcceptanceGate::ExportVerdictJson(reportPath, verdict));
    CHECK(std::filesystem::exists(reportPath));
    CHECK(std::filesystem::file_size(reportPath) > 50);

    std::string exported;
    {
        std::ifstream in(reportPath);
        exported.assign((std::istreambuf_iterator<char>(in)),
                        std::istreambuf_iterator<char>());
    }
    CHECK(exported.find("\"status\": \"PASS\"") != std::string::npos);
    CHECK(exported.find("\"compositeReductionPct\"") != std::string::npos);

    std::filesystem::remove_all(tempDir);
}

} // namespace

int main() {
    std::printf("=== AcceptanceGate Unit Tests ===\n");
    TestNominalPass();
    TestRegressionViolations();
    TestBoxTestGameDoesNotPass();
    TestBoxOnlyMetricsCannotPass();
    TestCompositeIsTheOnlyGatingMetric();
    TestHandBuiltVerdictStillReportsCounterparts();
    TestMarkdownExport();
    TestJsonExport();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
