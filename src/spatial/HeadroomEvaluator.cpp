#include "nosp/spatial/HeadroomEvaluator.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <sstream>
#include <unordered_map>

namespace nosp::spatial {

HeadroomEvaluator::HeadroomEvaluator(float requiredEta)
    : requiredEta_(requiredEta)
{
}

void HeadroomEvaluator::SetGroundTruth(std::span<const GroundTruthViewRecord> groundTruth) {
    groundTruth_.assign(groundTruth.begin(), groundTruth.end());
}

float HeadroomEvaluator::ComputeEta(float sahCost, float optCost, float predCost) noexcept {
    const float headroom = sahCost - optCost;
    if (headroom <= 1e-6f) {
        return (predCost <= sahCost + 1e-5f) ? 1.0f : 0.0f;
    }
    return (sahCost - predCost) / headroom;
}

float HeadroomEvaluator::LookupCandidateCost(std::span<const float, 153> candidateCosts, int axis, float offset) noexcept {
    const int ax = std::clamp(axis, 0, 2);
    const float off = std::clamp(offset, 0.0f, 1.0f);
    const int step = std::clamp(static_cast<int>(std::round(off * 50.0f)), 0, 50);
    const std::size_t idx = static_cast<std::size_t>(ax * 51 + step);
    return candidateCosts[idx];
}

HeadroomMetrics HeadroomEvaluator::Evaluate(std::span<const PredictionRecord> predictions) const {
    HeadroomMetrics metrics{};
    if (predictions.empty() || groundTruth_.empty()) {
        return metrics;
    }

    std::unordered_map<std::uint32_t, const GroundTruthViewRecord*> gtMap;
    gtMap.reserve(groundTruth_.size());
    for (const auto& gt : groundTruth_) {
        gtMap[gt.viewId] = &gt;
    }

    std::vector<float> etas;
    etas.reserve(predictions.size());
    float sumEta = 0.0f;
    float sumCostReductionPct = 0.0f;
    std::size_t evaluatedCount = 0;

    for (const auto& pred : predictions) {
        auto it = gtMap.find(pred.viewId);
        if (it == gtMap.end()) {
            continue;
        }

        const auto* gt = it->second;
        const float predCost = LookupCandidateCost(gt->candidateCosts, pred.axis, pred.offset);
        const float eta = ComputeEta(gt->sahCost, gt->optCost, predCost);

        etas.push_back(eta);
        sumEta += eta;

        if (gt->sahCost > 1e-6f) {
            const float reduction = (gt->sahCost - predCost) / gt->sahCost * 100.0f;
            sumCostReductionPct += reduction;
        }

        if (predCost > gt->sahCost + 1e-4f) {
            metrics.regressionCount++;
        }
        evaluatedCount++;
    }

    if (evaluatedCount == 0) {
        return metrics;
    }

    metrics.totalViews = evaluatedCount;
    metrics.meanEta = sumEta / static_cast<float>(evaluatedCount);
    metrics.meanCostReductionPct = sumCostReductionPct / static_cast<float>(evaluatedCount);
    metrics.regressionPct = (static_cast<float>(metrics.regressionCount) / static_cast<float>(evaluatedCount)) * 100.0f;

    std::sort(etas.begin(), etas.end());
    metrics.medianEta = etas[evaluatedCount / 2];
    metrics.p10Eta = etas[evaluatedCount / 10];
    metrics.p90Eta = etas[std::min(evaluatedCount - 1, evaluatedCount * 9 / 10)];

    metrics.passesGate = (metrics.meanEta >= requiredEta_);
    return metrics;
}

std::string HeadroomEvaluator::FormatMarkdownReport(const HeadroomMetrics& metrics, const std::string& modelName) {
    std::ostringstream ss;
    ss << "# NOSP Offline Headroom Evaluation Report\n\n";
    ss << "**Model / Candidate Evaluated:** " << modelName << "\n";
    ss << "**Exit Gate Status:** " << (metrics.passesGate ? "🟢 PASS" : "🔴 FAIL") << "\n\n";

    ss << "| Metric | Evaluated Value | Target Gate | Status |\n";
    ss << "|---|:---:|:---:|:---:|\n";
    ss << "| **Mean Efficiency Ratio (eta)** | `" << metrics.meanEta << "` | `>= 0.85` | "
       << (metrics.meanEta >= 0.85f ? "PASS" : "FAIL") << " |\n";
    ss << "| **Median Efficiency Ratio** | `" << metrics.medianEta << "` | `>= 0.80` | "
       << (metrics.medianEta >= 0.80f ? "PASS" : "FAIL") << " |\n";
    ss << "| **P10 Worst-Decile Ratio** | `" << metrics.p10Eta << "` | `>= 0.50` | "
       << (metrics.p10Eta >= 0.50f ? "PASS" : "FAIL") << " |\n";
    ss << "| **P90 Best-Decile Ratio** | `" << metrics.p90Eta << "` | `--` | INFO |\n";
    ss << "| **Mean Cost Reduction** | `" << metrics.meanCostReductionPct << "%` | `> 0.0%` | "
       << (metrics.meanCostReductionPct > 0.0f ? "PASS" : "FAIL") << " |\n";
    ss << "| **Regressed Views Count** | `" << metrics.regressionCount << " / " << metrics.totalViews
       << " (" << metrics.regressionPct << "%)` | `<= 5.0%` | "
       << (metrics.regressionPct <= 5.0f ? "PASS" : "FAIL") << " |\n\n";

    if (metrics.passesGate) {
        ss << "> **Verdict:** Meets or exceeds M2 Headroom Exit Gate (eta >= 0.85). Ready for engine runtime integration.\n";
    } else {
        ss << "> **Verdict:** Fails M2 Headroom Exit Gate (eta < 0.85). Hyperparameter retuning required.\n";
    }

    return ss.str();
}

std::vector<PredictionRecord> HeadroomEvaluator::ParsePredictionsCsv(const std::string& csvContent) {
    std::vector<PredictionRecord> records;
    std::istringstream stream(csvContent);
    std::string line;

    while (std::getline(stream, line)) {
        if (line.empty() || line[0] == '#') {
            continue;
        }

        std::istringstream lineStream(line);
        std::string part;
        PredictionRecord rec;

        // format: viewId,axis,offset
        if (std::getline(lineStream, part, ',')) {
            rec.viewId = static_cast<std::uint32_t>(std::stoul(part));
        }
        if (std::getline(lineStream, part, ',')) {
            rec.axis = std::stoi(part);
        }
        if (std::getline(lineStream, part, ',')) {
            rec.offset = std::stof(part);
            records.push_back(rec);
        }
    }
    return records;
}

} // namespace nosp::spatial
