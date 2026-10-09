#pragma once

#include "nosp/Core.hpp"
#include <vector>
#include <string>
#include <array>
#include <cstdint>
#include <cstddef>
#include <span>

namespace nosp::spatial {

/// Prediction record emitted by a trained model for an orbital viewpoint.
struct PredictionRecord {
    std::uint32_t viewId = 0;
    int axis = 0;        ///< 0: X, 1: Y, 2: Z
    float offset = 0.5f; ///< Continuous split plane offset [0.0, 1.0]
};

/// Ground truth viewpoint evaluation record from supervised brute-force search.
struct GroundTruthViewRecord {
    std::uint32_t viewId = 0;
    float sahCost = 0.0f;
    float optCost = 0.0f;
    int optAxis = 0;
    float optOffset = 0.5f;
    std::array<float, 153> candidateCosts{};
};

/// Aggregated headroom efficiency metrics and exit-gate verdict.
struct HeadroomMetrics {
    std::size_t totalViews = 0;

    // Gate metrics
    double etaPooled = 0.0;        ///< sum(C_SAH - C_pred) / sum(C_SAH - C_opt)
    double costRatio = 0.0;        ///< sum(C_pred) / sum(C_SAH)
    double oracleCostRatio = 0.0;  ///< sum(C_opt) / sum(C_SAH)
    float requiredEta = 0.85f;

    // Diagnostic metrics
    float meanEta = 0.0f;
    float medianEta = 0.0f;
    float p10Eta = 0.0f;
    float p90Eta = 0.0f;
    float fractionNegativeEta = 0.0f; ///< Fraction of views with per-view eta < 0

    std::size_t regressionCount = 0;   ///< Views with C_pred > C_SAH * 1.001
    float regressionPct = 0.0f;
    float meanCostReductionPct = 0.0f;

    std::size_t negativeHeadroomCount = 0; ///< Views where C_SAH < C_opt

    bool passesGate = false;       ///< Gate: etaPooled >= requiredEta && costRatio < 1.0
};

/// Offline Headroom Evaluator for scoring neural spatial split predictions.
///
/// Computes the efficiency ratio:
///   eta = (C_SAH - C_pred) / (C_SAH - C_opt)
///
/// Features:
/// - Exact candidate grid cost lookup across 3 axes x 51 offsets (K = 153).
/// - Statistical aggregation: mean, median, P10, and regression distribution.
/// - Exit-gate assertion against project performance thresholds (e.g. eta >= 0.85).
/// - Automated Markdown report exporter.
class HeadroomEvaluator {
public:
    explicit HeadroomEvaluator(float requiredEta = 0.85f);

    /// Ingest ground truth records.
    void SetGroundTruth(std::span<const GroundTruthViewRecord> groundTruth);

    /// Evaluate a set of prediction records against ingested ground truth.
    [[nodiscard]] HeadroomMetrics Evaluate(std::span<const PredictionRecord> predictions) const;

    /// Calculate efficiency ratio eta for a single view.
    [[nodiscard]] static float ComputeEta(float sahCost, float optCost, float predCost) noexcept;

    /// Lookup candidate cost for a given axis and continuous offset.
    [[nodiscard]] static float LookupCandidateCost(std::span<const float, 153> candidateCosts, int axis, float offset) noexcept;

    /// Generate structured markdown report from evaluated metrics.
    [[nodiscard]] static std::string FormatMarkdownReport(const HeadroomMetrics& metrics, const std::string& modelName = "Model 1 Generalizer");

    /// Parse predictions from CSV content (format: viewId,axis,offset).
    [[nodiscard]] static std::vector<PredictionRecord> ParsePredictionsCsv(const std::string& csvContent);

private:
    float requiredEta_ = 0.85f;
    std::vector<GroundTruthViewRecord> groundTruth_;
};

} // namespace nosp::spatial
