#include "nosp/spatial/HeadroomEvaluator.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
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

bool HeadroomEvaluator::IsFlatView(float sahCost, float optCost, float flatRelTol) noexcept {
    return (sahCost - optCost) <= std::max(1e-6f, flatRelTol * sahCost);
}

float HeadroomEvaluator::ComputeEta(float sahCost, float optCost, float predCost,
                                    float flatRelTol) noexcept {
    if (flatRelTol <= 0.0f) return ComputeEta(sahCost, optCost, predCost);  // legacy, bit-identical
    if (IsFlatView(sahCost, optCost, flatRelTol)) {
        return (predCost <= sahCost + 1e-5f) ? 1.0f : 0.0f;
    }
    return (sahCost - predCost) / (sahCost - optCost);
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
    double sumEta = 0.0;
    double sumCostReductionPct = 0.0;
    std::size_t evaluatedCount = 0;
    std::size_t negativeEtaCount = 0;

    double dPred = 0.0;
    double dOpt = 0.0;
    double sumSah = 0.0;
    double sumOpt = 0.0;
    double sumPred = 0.0;

    for (const auto& pred : predictions) {
        auto it = gtMap.find(pred.viewId);
        if (it == gtMap.end()) {
            continue;
        }

        const auto* gt = it->second;
        const float predCost = LookupCandidateCost(gt->candidateCosts, pred.axis, pred.offset);
        const double sah = static_cast<double>(gt->sahCost);
        const double opt = static_cast<double>(gt->optCost);
        const double pCost = static_cast<double>(predCost);
        const double head = sah - opt;

        if (head < -1e-5) {
            metrics.negativeHeadroomCount++;
        }

        dPred += (sah - pCost);
        dOpt += head;
        sumSah += sah;
        sumOpt += opt;
        sumPred += pCost;

        // Regression: C_pred > C_SAH * 1.001 (0.1% threshold)
        if (pCost > sah * 1.001) {
            metrics.regressionCount++;
        }

        if (sah > 1e-6) {
            const double reduction = (sah - pCost) / sah * 100.0;
            sumCostReductionPct += reduction;
        }

        if (IsFlatView(gt->sahCost, gt->optCost, flatRelTol_)) {
            metrics.flatGuardedCount++;
            metrics.flatGuardedViews.push_back(pred.viewId);
        }
        const float eta = ComputeEta(gt->sahCost, gt->optCost, predCost, flatRelTol_);
        if (std::isfinite(eta)) {
            etas.push_back(eta);
            sumEta += eta;
            if (eta < 0.0f) {
                negativeEtaCount++;
            }
        }

        evaluatedCount++;
    }

    if (evaluatedCount == 0) {
        return metrics;
    }

    metrics.totalViews = evaluatedCount;
    metrics.etaPooled = (dOpt > 1e-9) ? (dPred / dOpt) : (dPred == 0.0 ? 0.0 : -std::numeric_limits<double>::infinity());
    metrics.costRatio = (sumSah > 1e-9) ? (sumPred / sumSah) : 1.0;
    metrics.oracleCostRatio = (sumSah > 1e-9) ? (sumOpt / sumSah) : 1.0;

    metrics.regressionPct = (static_cast<float>(metrics.regressionCount) / static_cast<float>(evaluatedCount)) * 100.0f;
    metrics.meanCostReductionPct = static_cast<float>(sumCostReductionPct / static_cast<double>(evaluatedCount));

    if (!etas.empty()) {
        metrics.meanEta = static_cast<float>(sumEta / static_cast<double>(etas.size()));
        metrics.fractionNegativeEta = static_cast<float>(negativeEtaCount) / static_cast<float>(etas.size());
        std::sort(etas.begin(), etas.end());
        metrics.medianEta = etas[etas.size() / 2];
        metrics.p10Eta = etas[etas.size() / 10];
        metrics.p90Eta = etas[std::min(etas.size() - 1, etas.size() * 9 / 10)];
    }

    metrics.requiredEta = requiredEta_;
    // Gate: etaPooled >= requiredEta && costRatio < 1.0
    metrics.passesGate = (std::isfinite(metrics.etaPooled) &&
                          metrics.etaPooled >= static_cast<double>(requiredEta_) &&
                          std::isfinite(metrics.costRatio) &&
                          metrics.costRatio < 1.0);
    return metrics;
}

std::string HeadroomEvaluator::FormatMarkdownReport(const HeadroomMetrics& metrics, const std::string& modelName) {
    std::ostringstream ss;
    ss << "# NOSP Offline Headroom Evaluation Report\n\n";
    ss << "**Model / Candidate Evaluated:** " << modelName << "\n";
    ss << "**Exit Gate Status:** " << (metrics.passesGate ? "🟢 PASS" : "🔴 FAIL") << "\n\n";

    ss << "| Metric | Evaluated Value | Target Gate | Status |\n";
    ss << "|---|:---:|:---:|:---:|\n";
    ss << "| **Pooled Efficiency Ratio (etaPooled)** | `" << metrics.etaPooled << "` | `>= " << metrics.requiredEta << "` | "
       << (metrics.etaPooled >= static_cast<double>(metrics.requiredEta) ? "PASS" : "FAIL") << " |\n";
    ss << "| **Model Cost Ratio (sum C_pred / sum C_SAH)** | `" << metrics.costRatio << "` | `< 1.0000` | "
       << (metrics.costRatio < 1.0 ? "PASS" : "FAIL") << " |\n";
    ss << "| **Oracle Cost Ratio (sum C_opt / sum C_SAH)** | `" << metrics.oracleCostRatio << "` | `--` | INFO |\n";
    ss << "| **Median Efficiency Ratio (diagnostic)** | `" << metrics.medianEta << "` | `>= 0.80` | "
       << (metrics.medianEta >= 0.80f ? "PASS" : "FAIL") << " |\n";
    ss << "| **P10 Worst-Decile Ratio (diagnostic)** | `" << metrics.p10Eta << "` | `>= 0.50` | "
       << (metrics.p10Eta >= 0.50f ? "PASS" : "FAIL") << " |\n";
    ss << "| **P90 Best-Decile Ratio (diagnostic)** | `" << metrics.p90Eta << "` | `--` | INFO |\n";
    ss << "| **Negative eta Views Fraction (diagnostic)** | `" << (metrics.fractionNegativeEta * 100.0f) << "%` | `--` | INFO |\n";
    ss << "| **Mean Cost Reduction** | `" << metrics.meanCostReductionPct << "%` | `> 0.0%` | "
       << (metrics.meanCostReductionPct > 0.0f ? "PASS" : "FAIL") << " |\n";
    ss << "| **Regressed Views Count (C_pred > 1.001*C_SAH)** | `" << metrics.regressionCount << " / " << metrics.totalViews
       << " (" << metrics.regressionPct << "%)` | `<= 5.0%` | "
       << (metrics.regressionPct <= 5.0f ? "PASS" : "FAIL") << " |\n";
    if (metrics.negativeHeadroomCount > 0) {
        ss << "| **Negative Headroom Count (C_SAH < C_opt)** | `" << metrics.negativeHeadroomCount << " / " << metrics.totalViews << "` | `0` | WARN |\n";
    }
    ss << "\n";

    if (metrics.passesGate) {
        ss << "> **Verdict:** Meets or exceeds M2 Headroom Exit Gate (etaPooled >= " << metrics.requiredEta
           << " && costRatio < 1.0). Ready for engine runtime integration.\n";
    } else {
        ss << "> **Verdict:** Fails M2 Headroom Exit Gate (etaPooled >= " << metrics.requiredEta
           << " && costRatio < 1.0). Hyperparameter retuning required.\n";
    }

    return ss.str();
}

std::vector<EtaConditioningRow> HeadroomEvaluator::ComputeEtaConditioning(
    std::span<const float> sahCost, std::span<const float> optCost,
    std::span<const float> predCost, std::span<const float> constCost, float flatRelTol) {
    const double inf = std::numeric_limits<double>::infinity();
    const double nan = std::numeric_limits<double>::quiet_NaN();
    std::vector<EtaConditioningRow> rows = {
        { "headroom <= 0 %", -inf, 0.0 },
        { "0 < headroom <= 0.5 %", 0.0, 0.5 },
        { "0.5 < headroom <= 1 %", 0.5, 1.0 },
        { "1 < headroom <= 5 %", 1.0, 5.0 },
        { "headroom > 5 %", 5.0, inf },
        { "all views", -inf, inf },
    };
    const std::size_t n = std::min({ sahCost.size(), optCost.size(), predCost.size(), constCost.size() });
    for (EtaConditioningRow& row : rows) {
        double sumEta = 0.0, minEta = inf, dPred = 0.0, dConst = 0.0, dOpt = 0.0;
        double sumPred = 0.0, sumConst = 0.0, sumSah = 0.0;
        std::size_t etaCount = 0;
        for (std::size_t i = 0; i < n; ++i) {
            const double sah = sahCost[i], opt = optCost[i], pred = predCost[i], cst = constCost[i];
            if (!(sah > 0.0) || !std::isfinite(pred)) continue;
            const double headPct = (sah - opt) / sah * 100.0;
            const bool inBand = row.label == "all views" || (headPct > row.loPct && headPct <= row.hiPct);
            if (!inBand) continue;
            ++row.views;
            const float eta = ComputeEta(sahCost[i], optCost[i], predCost[i], flatRelTol);
            if (std::isfinite(eta)) {
                sumEta += eta;
                minEta = std::min(minEta, double(eta));
                ++etaCount;
            }
            dPred += sah - pred;
            dOpt += sah - opt;
            sumPred += pred;
            sumSah += sah;
            if (std::isfinite(cst)) {
                dConst += sah - cst;
                sumConst += cst;
            }
        }
        row.meanEta = etaCount ? sumEta / double(etaCount) : nan;
        row.minEta = etaCount ? minEta : nan;
        row.pooledEta = dOpt > 1e-9 ? dPred / dOpt : nan;
        row.pooledEtaConstant = dOpt > 1e-9 ? dConst / dOpt : nan;
        row.costRatio = sumSah > 0.0 ? sumPred / sumSah : nan;
        row.costRatioConstant = sumSah > 0.0 ? sumConst / sumSah : nan;
    }
    return rows;
}

std::string HeadroomEvaluator::FormatEtaConditioning(const std::vector<EtaConditioningRow>& rows) {
    std::ostringstream ss;
    auto num = [&](double v, int prec) {
        std::ostringstream o;
        if (std::isnan(v)) o << "n/a";
        else { o.setf(std::ios::fixed); o.precision(prec); o << v; }
        return o.str();
    };
    ss << "## eta conditioning (eta-gate-conditioning)\n\n";
    ss << "Per-view eta divides by the view's oracle headroom, so near-zero-headroom views dominate "
          "mean eta. Pooled eta and the cost ratio stay bounded. The best constant cell is the "
          "no-learning reference.\n\n";
    ss << "| headroom band | views | mean eta | min eta | pooled eta (model) | pooled eta (best const) | "
          "C/C_SAH (model) | C/C_SAH (best const) |\n|---|---|---|---|---|---|---|---|\n";
    for (const auto& r : rows) {
        ss << "| " << r.label << " | " << r.views << " | " << num(r.meanEta, 3) << " | " << num(r.minEta, 2)
           << " | " << num(r.pooledEta, 4) << " | " << num(r.pooledEtaConstant, 4) << " | "
           << num(r.costRatio, 5) << " | " << num(r.costRatioConstant, 5) << " |\n";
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
