// PairPruner: see PairPruner.hpp for the contract.

#include "nosp/spatial/PairPruner.hpp"

#include "nosp/spatial/RetentionMatrix.hpp" // KneedleKnee

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace nosp::spatial {
namespace {

constexpr double kInf = std::numeric_limits<double>::infinity();

double OracleOf(const PairCostTable& t, std::uint32_t cell) {
    double best = kInf;
    for (std::uint32_t s = 0; s < t.slotCount; ++s) {
        const double v = t.Cost(cell, s);
        if (std::isfinite(v) && v < best) best = v;
    }
    return best;
}

bool Covers(double cost, double oracle, double tol) {
    return std::isfinite(cost) && cost <= oracle * (1.0 + tol);
}

double Regret(double kept, double oracle) {
    if (!std::isfinite(kept)) return 1.0; // nothing usable kept: count as a full miss
    if (oracle > 0.0) return kept / oracle - 1.0;
    return kept > 0.0 ? 1.0 : 0.0;
}

void Validate(const PairCostTable& t) {
    if (t.slotCount == 0 || t.costs.size() != static_cast<std::size_t>(t.cellCount) * t.slotCount) {
        throw std::invalid_argument("PairCostTable: costs size != cellCount * slotCount");
    }
    if (!t.slotMemoryBytes.empty() && t.slotMemoryBytes.size() != t.slotCount) {
        throw std::invalid_argument("PairCostTable: slotMemoryBytes size != slotCount");
    }
}

std::size_t Mem(const PairCostTable& t, std::uint32_t slot) {
    return t.slotMemoryBytes.empty() ? 0 : t.slotMemoryBytes[slot];
}

} // namespace

PruneResult PrunePairs(const PairCostTable& table, std::span<const std::uint32_t> trainCells,
                       float tolerance, std::uint32_t kMax) {
    Validate(table);
    if (trainCells.empty()) throw std::invalid_argument("PrunePairs: empty training split");

    struct Fit {
        std::uint32_t cell;
        double oracle;
    };
    std::vector<Fit> fit;
    fit.reserve(trainCells.size());
    for (std::uint32_t cell : trainCells) {
        if (cell >= table.cellCount) throw std::invalid_argument("PrunePairs: training cell out of range");
        const double o = OracleOf(table, cell);
        if (std::isfinite(o)) fit.push_back({ cell, o });
    }
    if (fit.empty()) throw std::invalid_argument("PrunePairs: no training cell has a finite oracle");

    PruneResult result;
    result.fitCells = static_cast<std::uint32_t>(fit.size());
    const double tol = tolerance;

    std::vector<std::uint8_t> covered(fit.size(), 0);
    std::vector<double> bestKept(fit.size(), kInf);
    std::vector<std::uint8_t> chosen(table.slotCount, 0);
    std::uint32_t coveredCount = 0;
    std::size_t memory = 0;
    const std::uint32_t limit = std::min(kMax, table.slotCount);

    while (result.keptSlots.size() < limit && coveredCount < fit.size()) {
        std::uint32_t bestSlot = 0;
        std::uint32_t bestGain = 0;
        bool found = false;
        for (std::uint32_t s = 0; s < table.slotCount; ++s) {
            if (chosen[s]) continue;
            std::uint32_t gain = 0;
            for (std::size_t i = 0; i < fit.size(); ++i) {
                if (!covered[i] && Covers(table.Cost(fit[i].cell, s), fit[i].oracle, tol)) ++gain;
            }
            if (!found || gain > bestGain) { // strict: ties keep the lower slot
                found = true;
                bestGain = gain;
                bestSlot = s;
            }
        }
        if (!found) break;
        chosen[bestSlot] = 1;
        result.keptSlots.push_back(static_cast<std::uint16_t>(bestSlot));
        memory += Mem(table, bestSlot);

        double regretSum = 0.0;
        for (std::size_t i = 0; i < fit.size(); ++i) {
            const double c = table.Cost(fit[i].cell, bestSlot);
            if (std::isfinite(c) && c < bestKept[i]) bestKept[i] = c;
            if (!covered[i] && Covers(c, fit[i].oracle, tol)) {
                covered[i] = 1;
                ++coveredCount;
            }
            regretSum += Regret(bestKept[i], fit[i].oracle);
        }
        PrunePoint p;
        p.k = static_cast<std::uint32_t>(result.keptSlots.size());
        p.coverage = static_cast<float>(static_cast<double>(coveredCount) / static_cast<double>(fit.size()));
        p.meanRegret = static_cast<float>(regretSum / static_cast<double>(fit.size()));
        p.memoryBytes = memory;
        result.curve.push_back(p);
        if (coveredCount == fit.size() && !result.fullCoverageK) result.fullCoverageK = p.k;
    }

    if (!result.curve.empty()) {
        std::vector<double> cov;
        cov.reserve(result.curve.size());
        for (const PrunePoint& p : result.curve) cov.push_back(p.coverage);
        result.kneeK = KneedleKnee(cov);
    }
    return result;
}

SubsetEvaluation EvaluatePairSubset(const PairCostTable& table, std::span<const std::uint16_t> subset,
                                    std::span<const std::uint32_t> cells, float tolerance) {
    Validate(table);
    SubsetEvaluation ev;
    for (std::uint16_t s : subset) {
        if (s >= table.slotCount) throw std::invalid_argument("EvaluatePairSubset: slot out of range");
        ev.memoryBytes += Mem(table, s);
    }
    double regretSum = 0.0;
    std::uint32_t covered = 0;
    for (std::uint32_t cell : cells) {
        if (cell >= table.cellCount) throw std::invalid_argument("EvaluatePairSubset: cell out of range");
        const double oracle = OracleOf(table, cell);
        if (!std::isfinite(oracle)) continue;
        double kept = kInf;
        for (std::uint16_t s : subset) {
            const double c = table.Cost(cell, s);
            if (std::isfinite(c) && c < kept) kept = c;
        }
        ++ev.cells;
        ev.oracleCost += oracle;
        ev.subsetCost += std::isfinite(kept) ? kept : 0.0;
        if (Covers(kept, oracle, tolerance)) ++covered;
        regretSum += Regret(kept, oracle);
    }
    if (ev.cells > 0) {
        ev.coverage = static_cast<float>(static_cast<double>(covered) / ev.cells);
        ev.meanRegret = static_cast<float>(regretSum / ev.cells);
    }
    return ev;
}

} // namespace nosp::spatial
