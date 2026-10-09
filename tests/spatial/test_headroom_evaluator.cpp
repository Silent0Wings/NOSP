#include "nosp/spatial/HeadroomEvaluator.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

using nosp::spatial::HeadroomEvaluator;
using nosp::spatial::HeadroomMetrics;
using nosp::spatial::PredictionRecord;
using nosp::spatial::GroundTruthViewRecord;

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

void TestEtaComputation() {
    // Perfect match to optimal: eta = 1.0
    CHECK_NEAR(HeadroomEvaluator::ComputeEta(100.0f, 60.0f, 60.0f), 1.0f, 1e-5f);

    // Partial recovery: eta = (100 - 70) / (100 - 60) = 0.75
    CHECK_NEAR(HeadroomEvaluator::ComputeEta(100.0f, 60.0f, 70.0f), 0.75f, 1e-5f);

    // Equal to SAH baseline: eta = 0.0
    CHECK_NEAR(HeadroomEvaluator::ComputeEta(100.0f, 60.0f, 100.0f), 0.0f, 1e-5f);

    // Regressed relative to SAH: eta = -0.25
    CHECK_NEAR(HeadroomEvaluator::ComputeEta(100.0f, 60.0f, 110.0f), -0.25f, 1e-5f);

    // Edge case: no headroom available (C_SAH == C_opt)
    CHECK_NEAR(HeadroomEvaluator::ComputeEta(50.0f, 50.0f, 50.0f), 1.0f, 1e-5f);
}

void TestCandidateCostLookup() {
    std::array<float, 153> costs{};
    for (std::size_t i = 0; i < 153; ++i) {
        costs[i] = static_cast<float>(i * 10);
    }

    // Axis 0 (X), offset 0.0 -> index 0 -> 0.0
    CHECK_NEAR(HeadroomEvaluator::LookupCandidateCost(costs, 0, 0.0f), 0.0f, 1e-5f);

    // Axis 0 (X), offset 1.0 -> index 50 -> 500.0
    CHECK_NEAR(HeadroomEvaluator::LookupCandidateCost(costs, 0, 1.0f), 500.0f, 1e-5f);

    // Axis 1 (Y), offset 0.5 -> index 51 + 25 = 76 -> 760.0
    CHECK_NEAR(HeadroomEvaluator::LookupCandidateCost(costs, 1, 0.5f), 760.0f, 1e-5f);

    // Axis 2 (Z), offset 0.2 -> index 102 + 10 = 112 -> 1120.0
    CHECK_NEAR(HeadroomEvaluator::LookupCandidateCost(costs, 2, 0.2f), 1120.0f, 1e-5f);
}

void TestStatisticalAggregationAndGate() {
    HeadroomEvaluator eval(0.85f);

    std::vector<GroundTruthViewRecord> gt(10);
    for (std::uint32_t i = 0; i < 10; ++i) {
        gt[i].viewId = i;
        gt[i].sahCost = 100.0f;
        gt[i].optCost = 50.0f; // Headroom = 50.0
        gt[i].optAxis = 1;
        gt[i].optOffset = 0.5f;

        // Fill candidate grid with 100.0 default, and 55.0 at axis 1, offset 0.5
        gt[i].candidateCosts.fill(100.0f);
        gt[i].candidateCosts[51 + 25] = 55.0f; // eta = (100 - 55) / 50 = 0.90
    }
    eval.SetGroundTruth(gt);

    // Passing predictions (axis 1, offset 0.5 -> cost 55 -> eta 0.90)
    std::vector<PredictionRecord> goodPreds(10);
    for (std::uint32_t i = 0; i < 10; ++i) {
        goodPreds[i] = { i, 1, 0.5f };
    }

    auto goodMetrics = eval.Evaluate(goodPreds);
    CHECK(goodMetrics.totalViews == 10);
    CHECK_NEAR(goodMetrics.meanEta, 0.90f, 1e-4f);
    CHECK_NEAR(goodMetrics.medianEta, 0.90f, 1e-4f);
    CHECK_NEAR(static_cast<float>(goodMetrics.etaPooled), 0.90f, 1e-4f);
    CHECK_NEAR(static_cast<float>(goodMetrics.costRatio), 0.55f, 1e-4f);
    CHECK_NEAR(static_cast<float>(goodMetrics.oracleCostRatio), 0.50f, 1e-4f);
    CHECK(goodMetrics.regressionCount == 0);
    CHECK(goodMetrics.passesGate);

    // Failing predictions (axis 0, offset 0.0 -> cost 100 -> eta 0.0)
    std::vector<PredictionRecord> poorPreds(10);
    for (std::uint32_t i = 0; i < 10; ++i) {
        poorPreds[i] = { i, 0, 0.0f };
    }

    auto poorMetrics = eval.Evaluate(poorPreds);
    CHECK_NEAR(poorMetrics.meanEta, 0.0f, 1e-4f);
    CHECK_NEAR(static_cast<float>(poorMetrics.etaPooled), 0.0f, 1e-4f);
    CHECK_NEAR(static_cast<float>(poorMetrics.costRatio), 1.0f, 1e-4f);
    CHECK(!poorMetrics.passesGate);
}

void TestCsvParsing() {
    std::string csv =
        "# Comment line\n"
        "100,0,0.45\n"
        "101,1,0.55\n"
        "\n"
        "102,2,0.80\n";

    auto preds = HeadroomEvaluator::ParsePredictionsCsv(csv);
    CHECK(preds.size() == 3);

    CHECK(preds[0].viewId == 100);
    CHECK(preds[0].axis == 0);
    CHECK_NEAR(preds[0].offset, 0.45f, 1e-4f);

    CHECK(preds[1].viewId == 101);
    CHECK(preds[1].axis == 1);
    CHECK_NEAR(preds[1].offset, 0.55f, 1e-4f);

    CHECK(preds[2].viewId == 102);
    CHECK(preds[2].axis == 2);
    CHECK_NEAR(preds[2].offset, 0.80f, 1e-4f);
}

void TestMarkdownReportFormatting() {
    HeadroomMetrics m{};
    m.totalViews = 100;
    m.etaPooled = 0.88;
    m.costRatio = 0.95;
    m.oracleCostRatio = 0.85;
    m.meanEta = 0.88f;
    m.medianEta = 0.86f;
    m.p10Eta = 0.60f;
    m.p90Eta = 0.95f;
    m.regressionCount = 2;
    m.regressionPct = 2.0f;
    m.meanCostReductionPct = 24.5f;
    m.passesGate = true;

    std::string report = HeadroomEvaluator::FormatMarkdownReport(m, "Model 1 Generalizer Test");
    CHECK(!report.empty());
    CHECK(report.find("0.88") != std::string::npos);
    CHECK(report.find("PASS") != std::string::npos);
}

} // namespace

int main() {
    std::printf("Running nosp headroom evaluator unit tests...\n");

    TestEtaComputation();
    TestCandidateCostLookup();
    TestStatisticalAggregationAndGate();
    TestCsvParsing();
    TestMarkdownReportFormatting();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
