#pragma once

// Candidate windows for the kNN warm-start split search
// (plan_knn_warm_start_split_search.md section 4.3): the k nearest labelled
// poses' winners, widened by +-halfWidth offsets on the same axis, select the
// axis candidates that OptimalSliceEvaluator::EvaluateMasked scores.
//
// Candidate index c = axis * kWindowOffsetsPerAxis + offsetIndex, the order of
// OptimalSliceEvaluator::GenerateCandidateGrid(50) and DatasetRecord::costVector.

#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

inline constexpr std::uint32_t kWindowOffsetsPerAxis = 51;
inline constexpr std::uint32_t kWindowCandidateCount = 3 * kWindowOffsetsPerAxis; // 153
/// Winner sentinel: the pose has no finite candidate (or the slot is unused).
inline constexpr std::uint16_t kNoWinner = 0xFFFF;

struct WindowConfig {
    std::uint32_t k = 3;               ///< Neighbour winners used: the first min(k, size) entries
    std::uint32_t halfWidth = 5;       ///< Offsets added on each side, same axis, clipped to [0, 50]
    bool includeGlobalTop = false;     ///< Also set the first globalTopCount entries of `globalTop`
    std::uint32_t globalTopCount = 0;
};

/// Clears `mask`, then sets mask[c] = 1 for every c within +-cfg.halfWidth
/// offsets (same axis, clipped at offsets 0 and 50) of each of the first
/// min(cfg.k, neighbourWinners.size()) winners; winners equal to kNoWinner or
/// >= kWindowCandidateCount are skipped. When cfg.includeGlobalTop, the first
/// min(cfg.globalTopCount, globalTop.size()) valid entries of `globalTop` are
/// set too (union). Returns the number of set entries. Allocation-free.
std::uint32_t BuildCandidateWindow(std::span<const std::uint16_t> neighbourWinners,
                                   const WindowConfig& cfg,
                                   std::span<std::uint8_t, kWindowCandidateCount> mask,
                                   std::span<const std::uint16_t> globalTop = {}) noexcept;

/// Uniform-stride baseline (plan section 4.4): clears `mask`, then sets every
/// ceil(153 / m)-th candidate starting at index 0. m == 0 sets nothing; m >= 153
/// sets everything. Returns the number of set entries. Allocation-free.
std::uint32_t BuildStrideMask(std::uint32_t m, std::span<std::uint8_t, kWindowCandidateCount> mask) noexcept;

/// Global-top-m baseline ranking (build time, allocates): every candidate index
/// that wins at least once in `trainingWinners`, sorted by win count descending,
/// ties by lower index. kNoWinner / out-of-range entries are ignored.
[[nodiscard]] std::vector<std::uint16_t> RankGlobalTopWinners(std::span<const std::uint16_t> trainingWinners);

/// Winner label of a cost vector: index of the strict minimum among finite
/// entries, lowest index on exact ties; kNoWinner when no entry is finite or
/// the vector is longer than kNoWinner. Allocation-free.
[[nodiscard]] std::uint16_t ArgminCandidate(std::span<const float> costVector) noexcept;

} // namespace nosp::spatial
