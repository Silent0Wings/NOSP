// Candidate windows for the kNN warm-start split search (plan
// plan_knn_warm_start_split_search.md, sections 4.3 and 4.4).

#include "nosp/spatial/CandidateWindow.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>

namespace nosp::spatial {

std::uint32_t BuildCandidateWindow(std::span<const std::uint16_t> neighbourWinners,
                                   const WindowConfig& cfg,
                                   std::span<std::uint8_t, kWindowCandidateCount> mask,
                                   std::span<const std::uint16_t> globalTop) noexcept {
    std::fill(mask.begin(), mask.end(), std::uint8_t{0});

    std::uint32_t count = 0;
    const auto setIndex = [&mask, &count](std::uint32_t c) {
        if (mask[c] == 0) {
            mask[c] = 1;
            ++count;
        }
    };

    // Neighbour winners: same-axis window of +-halfWidth offsets, clipped to [0, 50].
    const std::size_t neighbourLimit =
        std::min<std::size_t>(cfg.k, neighbourWinners.size());
    for (std::size_t i = 0; i < neighbourLimit; ++i) {
        const std::uint16_t w = neighbourWinners[i];
        if (w == kNoWinner || w >= kWindowCandidateCount) {
            continue;
        }

        const std::uint32_t axisBase = (w / kWindowOffsetsPerAxis) * kWindowOffsetsPerAxis;
        const std::uint32_t offset = w % kWindowOffsetsPerAxis;
        const std::uint32_t maxOffset = kWindowOffsetsPerAxis - 1;

        // Overflow-safe clipping: halfWidth may be any uint32 value.
        const std::uint32_t lo = (cfg.halfWidth >= offset) ? 0u : offset - cfg.halfWidth;
        const std::uint32_t hi =
            (cfg.halfWidth >= maxOffset - offset) ? maxOffset : offset + cfg.halfWidth;

        for (std::uint32_t o = lo; o <= hi; ++o) {
            setIndex(axisBase + o);
        }
    }

    // Global-top entries: the first min(globalTopCount, size) positions, valid ones only.
    if (cfg.includeGlobalTop) {
        const std::size_t globalLimit =
            std::min<std::size_t>(cfg.globalTopCount, globalTop.size());
        for (std::size_t i = 0; i < globalLimit; ++i) {
            const std::uint16_t g = globalTop[i];
            if (g == kNoWinner || g >= kWindowCandidateCount) {
                continue;
            }
            setIndex(g);
        }
    }

    return count;
}

std::uint32_t BuildStrideMask(std::uint32_t m,
                              std::span<std::uint8_t, kWindowCandidateCount> mask) noexcept {
    std::fill(mask.begin(), mask.end(), std::uint8_t{0});

    if (m == 0) {
        return 0;
    }
    if (m >= kWindowCandidateCount) {
        std::fill(mask.begin(), mask.end(), std::uint8_t{1});
        return kWindowCandidateCount;
    }

    // stride = ceil(153 / m); m < 153 here, so the addition cannot overflow.
    const std::uint32_t stride = (kWindowCandidateCount + m - 1) / m;
    std::uint32_t count = 0;
    for (std::uint32_t c = 0; c < kWindowCandidateCount; c += stride) {
        mask[c] = 1;
        ++count;
    }
    return count;
}

std::vector<std::uint16_t> RankGlobalTopWinners(std::span<const std::uint16_t> trainingWinners) {
    std::vector<std::uint32_t> winCounts(kWindowCandidateCount, 0u);
    for (const std::uint16_t w : trainingWinners) {
        if (w == kNoWinner || w >= kWindowCandidateCount) {
            continue;
        }
        ++winCounts[w];
    }

    std::vector<std::uint16_t> ranked;
    ranked.reserve(kWindowCandidateCount);
    for (std::uint32_t c = 0; c < kWindowCandidateCount; ++c) {
        if (winCounts[c] > 0) {
            ranked.push_back(static_cast<std::uint16_t>(c));
        }
    }

    // Win count descending, ties by lower index (stable on ascending input).
    std::stable_sort(ranked.begin(), ranked.end(),
                     [&winCounts](std::uint16_t a, std::uint16_t b) {
                         return winCounts[a] > winCounts[b];
                     });
    return ranked;
}

std::uint16_t ArgminCandidate(std::span<const float> costVector) noexcept {
    // Indices must fit in uint16_t and stay below the kNoWinner sentinel.
    if (costVector.size() > static_cast<std::size_t>(kNoWinner)) {
        return kNoWinner;
    }

    std::uint16_t best = kNoWinner;
    float bestCost = std::numeric_limits<float>::infinity();
    for (std::size_t i = 0; i < costVector.size(); ++i) {
        const float cost = costVector[i];
        // isfinite is false for NaN, +inf and -inf, so those are never chosen.
        if (!std::isfinite(cost)) {
            continue;
        }
        // Strict '<' keeps the lowest index on exact ties.
        if (best == kNoWinner || cost < bestCost) {
            best = static_cast<std::uint16_t>(i);
            bestCost = cost;
        }
    }
    return best;
}

} // namespace nosp::spatial
