#include "nosp/kbg/ClusterLabels.hpp"

#include "nosp/dsb/DirectionalBuildParams.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::kbg {

namespace {

constexpr double kP90 = 0.9;

bool IsDigit(char c) noexcept { return c >= '0' && c <= '9'; }
bool IsLetter(char c) noexcept { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'); }

bool UsablePositive(double v) noexcept { return std::isfinite(v) && v > 0.0; }

// Cull ratio against the row's static cull. A row without a positive static cull cannot certify the cull bound, so the
// ratio is +inf and the cluster cannot be T1.
double CullRatio(double cull, double staticCull) noexcept {
    if (UsablePositive(staticCull)) return cull / staticCull;
    return std::numeric_limits<double>::infinity();
}

} // namespace

int BaseOfSceneId(std::string_view id) noexcept {
    if (id.size() < 3 || !IsLetter(id[0]) || !IsDigit(id[1]) || !IsDigit(id[2])) return -1;
    return (id[1] - '0') * 10 + (id[2] - '0');
}

std::string_view SceneIdOf(const dsb::DsbRow& row) noexcept {
    std::size_t n = 0;
    while (n < sizeof(row.sceneId) && row.sceneId[n] != '\0') ++n;
    return std::string_view(row.sceneId, n);
}

bool RowCandidateCost(const dsb::DsbRow& row, std::uint32_t candidateId, double& ray, double& cull) noexcept {
    for (const dsb::DsbCandidateCost& c : row.searched) {
        if (c.candidateId != candidateId) continue;
        if (c.refused != 0 || !std::isfinite(c.rayComposite) || !std::isfinite(c.cullTests)) return false;
        ray = c.rayComposite;
        cull = c.cullTests;
        return true;
    }
    return false;
}

double QuantileLower(std::vector<double>& values, double q) {
    if (values.empty()) return 0.0;
    std::sort(values.begin(), values.end());
    const double qq = std::clamp(q, 0.0, 1.0);
    const double last = static_cast<double>(values.size() - 1);
    std::size_t idx = static_cast<std::size_t>(std::floor(qq * last));
    if (idx >= values.size()) idx = values.size() - 1;
    return values[idx];
}

bool LabelClusters(std::span<const dsb::DsbRow* const> rows, std::span<const std::uint32_t> assignment,
                   std::span<const double> memberDist, std::uint32_t k, const GateThresholds& th,
                   std::vector<ClusterRecord>& out, std::string& err) {
    out.clear();
    if (rows.size() != assignment.size() || rows.size() != memberDist.size()) {
        err = "LabelClusters: rows, assignment and memberDist differ in length";
        return false;
    }
    if (k == 0) {
        err = "LabelClusters: k is zero";
        return false;
    }

    const std::size_t n = rows.size();
    std::vector<double> winnerRay(n, 0.0);
    for (std::size_t i = 0; i < n; ++i) {
        if (rows[i] == nullptr) {
            err = "LabelClusters: null row at index " + std::to_string(i);
            return false;
        }
        if (assignment[i] >= k) {
            err = "LabelClusters: assignment out of range at index " + std::to_string(i);
            return false;
        }
        double ray = 0.0, cull = 0.0;
        if (!RowCandidateCost(*rows[i], rows[i]->winnerCandidate, ray, cull) || !UsablePositive(ray)) {
            err = "LabelClusters: row " + std::to_string(i) + " has no usable winner cost";
            return false;
        }
        if (!UsablePositive(rows[i]->staticRay)) {
            err = "LabelClusters: row " + std::to_string(i) + " has no usable staticRay";
            return false;
        }
        winnerRay[i] = ray;
    }

    std::vector<std::vector<std::size_t>> members(k);
    for (std::size_t i = 0; i < n; ++i) members[assignment[i]].push_back(i);

    out.assign(k, ClusterRecord{});   // empty clusters keep this default: T2, kStaticCandidateId
    for (std::uint32_t j = 0; j < k; ++j) {
        const std::vector<std::size_t>& m = members[j];
        if (m.empty()) continue;
        const double count = static_cast<double>(m.size());
        ClusterRecord& rec = out[j];
        rec.rows = static_cast<std::uint32_t>(m.size());

        std::vector<int> bases;
        bases.reserve(m.size());
        for (std::size_t i : m) bases.push_back(BaseOfSceneId(SceneIdOf(*rows[i])));
        std::sort(bases.begin(), bases.end());
        bases.erase(std::unique(bases.begin(), bases.end()), bases.end());
        rec.bases = static_cast<std::uint32_t>(bases.size());

        std::vector<double> dists;
        std::vector<double> gains;
        dists.reserve(m.size());
        gains.reserve(m.size());
        double gainSum = 0.0;
        for (std::size_t i : m) {
            dists.push_back(memberDist[i]);
            const double g = 1.0 - winnerRay[i] / rows[i]->staticRay;
            gains.push_back(g);
            gainSum += g;
        }
        rec.gainMean = gainSum / count;
        rec.radius = QuantileLower(dists, th.radiusQuantile);
        rec.gainP90 = QuantileLower(gains, kP90);

        // T1 candidate: among the Stage A Sah ids, the eligible one with the lowest mean ray / staticRay (ties -> lowest id).
        bool haveCand = false;
        std::uint32_t bestId = 0;
        double bestMean = 0.0;
        for (std::uint32_t c = 0; c < kStageACount; ++c) {
            if (dsb::FromCandidateIndex(c).rootMode != dsb::RootMode::Sah) continue;
            double sumRatio = 0.0;
            bool eligible = true;
            for (std::size_t i : m) {
                double ray = 0.0, cull = 0.0;
                if (!RowCandidateCost(*rows[i], c, ray, cull)) {
                    eligible = false;
                    break;
                }
                sumRatio += ray / rows[i]->staticRay;
            }
            if (!eligible) continue;
            const double mean = sumRatio / count;
            if (!haveCand || mean < bestMean) {
                haveCand = true;
                bestId = c;
                bestMean = mean;
            }
        }

        if (haveCand) {
            std::vector<double> regrets;
            regrets.reserve(m.size());
            double cullSum = 0.0;
            for (std::size_t i : m) {
                double ray = 0.0, cull = 0.0;
                (void)RowCandidateCost(*rows[i], bestId, ray, cull);   // eligibility checked above
                regrets.push_back(ray / winnerRay[i] - 1.0);
                cullSum += CullRatio(cull, rows[i]->staticCull);
            }
            rec.regretP90 = QuantileLower(regrets, kP90);
            rec.cullRatioMean = cullSum / count;
        } else {
            rec.regretP90 = std::numeric_limits<double>::infinity();
            rec.cullRatioMean = std::numeric_limits<double>::infinity();
        }

        rec.candidateId = kStaticCandidateId;
        if (rec.rows < th.minRows || rec.bases < th.minBases) {
            rec.tier = Tier::RunModel;
        } else if (rec.gainP90 <= th.staticGainMax) {
            rec.tier = Tier::ReuseStatic;
        } else if (haveCand && rec.regretP90 <= th.paramRegretMax && rec.cullRatioMean <= kT1CullRatioMax) {
            rec.tier = Tier::CentroidParams;
            rec.candidateId = bestId;
        } else {
            rec.tier = Tier::RunModel;
        }
    }
    return true;
}

} // namespace nosp::kbg
