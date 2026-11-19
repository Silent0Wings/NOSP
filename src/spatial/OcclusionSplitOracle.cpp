#include "nosp/spatial/OcclusionSplitOracle.hpp"

#include <algorithm>
#include <cmath>
#include <numeric>

namespace nosp::spatial {

KeyCut OcclusionSplitOracle::ExactKeyCut(std::span<const float> keys,
                                         std::span<const TriangleViewStats> stats,
                                         float pixelBudget,
                                         std::span<std::uint32_t> sortScratch) noexcept {
    KeyCut cut;
    const std::size_t n = stats.size();
    if (keys.size() < n || sortScratch.size() < n) {
        cut.score.degenerate = true;
        return cut;
    }
    if (n == 0) {
        cut.score = NearFarSplitScore::EvaluateKey(stats, keys, cut.tau);
        return cut;
    }
    std::uint64_t covered = 0;
    for (const auto& st : stats) covered += st.pixels;
    const double budget = double(std::max(pixelBudget, 0.0f)) * double(covered);

    auto idx = sortScratch.first(n);
    std::iota(idx.begin(), idx.end(), 0u);
    std::sort(idx.begin(), idx.end(), [&](std::uint32_t a, std::uint32_t b) {
        return keys[a] < keys[b] || (keys[a] == keys[b] && a < b);
    });

    // Walk the groups of equal keys in ascending order. Cutting at group g
    // (tau = key_g) sends every earlier group far. The lost pixels only grow,
    // so the last feasible group start is the max-S cut.
    float bestTau = keys[idx[0]];
    std::uint64_t lostBefore = 0;
    std::size_t i = 0;
    while (i < n) {
        const float k = keys[idx[i]];
        if (double(lostBefore) > budget) break;
        bestTau = k;
        while (i < n && keys[idx[i]] == k) lostBefore += stats[idx[i++]].pixels;
    }
    if (i == n && double(lostBefore) <= budget) bestTau = std::numeric_limits<float>::infinity();

    cut.tau = bestTau;
    cut.score = NearFarSplitScore::EvaluateKey(stats, keys, cut.tau);
    cut.feasible = cut.score.skipped > 0.0f &&
                   double(cut.score.lostPixels) <= budget;
    return cut;
}

KeyCut OcclusionSplitOracle::ExactDepthCut(std::span<const TriangleViewStats> stats,
                                           float pixelBudget, std::span<float> keyScratch,
                                           std::span<std::uint32_t> sortScratch) noexcept {
    if (keyScratch.size() < stats.size()) {
        KeyCut bad;
        bad.score.degenerate = true;
        return bad;
    }
    for (std::size_t u = 0; u < stats.size(); ++u) keyScratch[u] = -stats[u].centroidDepth;
    return ExactKeyCut(keyScratch.first(stats.size()), stats, pixelBudget, sortScratch);
}

float OcclusionSplitOracle::CeilingSkip(std::span<const TriangleViewStats> stats,
                                        float pixelBudget,
                                        std::span<std::uint32_t> sortScratch) noexcept {
    std::uint64_t covered = 0;
    std::size_t ff = 0, zero = 0, m = 0;
    for (std::size_t u = 0; u < stats.size(); ++u) {
        covered += stats[u].pixels;
        if (!stats[u].frontFacing) continue;
        ++ff;
        if (stats[u].pixels == 0) {
            ++zero;
        } else if (m < sortScratch.size()) {
            sortScratch[m++] = static_cast<std::uint32_t>(u);
        }
    }
    if (ff == 0) return 0.0f;
    auto idx = sortScratch.first(m);
    std::sort(idx.begin(), idx.end(), [&](std::uint32_t a, std::uint32_t b) {
        return stats[a].pixels < stats[b].pixels || (stats[a].pixels == stats[b].pixels && a < b);
    });
    const double budget = double(std::max(pixelBudget, 0.0f)) * double(covered);
    std::uint64_t lost = 0;
    std::size_t dropped = zero;
    for (const std::uint32_t u : idx) {
        if (double(lost + stats[u].pixels) > budget) break;
        lost += stats[u].pixels;
        ++dropped;
    }
    return float(double(dropped) / double(ff));
}

} // namespace nosp::spatial
