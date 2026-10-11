#pragma once

// OcclusionSplitOracle — exact budget-constrained cuts for near/far partitions.
// Contract owner: plan_occlusion_aware_near_far_split.md Stage 1 Item 3 (idea
// 19), generalised by plan_svm_curved_occlusion_split.md §4.4 (`ExactKeyCut`,
// `CeilingSkip`).
//
// MONOTONE KEY CUT. For any per-unit scalar key k_u, the near sets
// {u : k_u >= tau} are nested in tau. Raising tau moves units from near to
// far only, so S(tau) and P(tau) are both non-decreasing step functions with
// steps at the distinct key values. The best cut at pixel budget B is therefore
// the LARGEST tau with P(tau) <= B. It is found exactly in O(N log N) by
// sorting by key and taking prefix sums (equal keys move together).
// The planar depth cut of idea 19 Stage A is the key k = -centroidDepth.
//
// CEILING. S_ceil(B) is the best S ANY per-unit rule can reach at budget B.
// Drop every zero-pixel front-facing unit, then the front-facing visible units
// with the fewest pixels while the dropped pixels stay <= B * covered. Each
// unit is worth the same, so greedy by ascending pixels is optimal.
//
// Deviation from the parent plan: the 64-station `Curve` and the Stage B
// `ExactTiltedCut` are idea-19-only and are not built here.
//
// NO ALLOCATION: the sort runs in caller-owned index scratch.

#include "nosp/Core.hpp"
#include "nosp/spatial/NearFarSplitScore.hpp" // TriangleViewStats, NearFarScore

#include <cstdint>
#include <limits>
#include <span>

namespace nosp::spatial {

struct KeyCut {
    float tau = std::numeric_limits<float>::infinity(); ///< near iff key >= tau
    NearFarScore score{};
    bool feasible = false; ///< some tau reaches P <= B with S > 0
};

class OcclusionSplitOracle {
public:
    /// Exact max-S cut at pixel budget B (a fraction, e.g. 0.0025). keys and
    /// stats have the same length; sortScratch must be at least that long.
    /// When even tau = +inf (draw nothing) fits the budget, that cut is returned
    /// (covered == 0 views); a view with no feasible S > 0 returns the cut that
    /// keeps every unit near (tau = lowest key) with feasible = false.
    [[nodiscard]] static KeyCut ExactKeyCut(std::span<const float> keys,
                                            std::span<const TriangleViewStats> stats,
                                            float pixelBudget,
                                            std::span<std::uint32_t> sortScratch) noexcept;

    /// Planar depth cut (idea 19 Stage A): key = -centroidDepth, so near iff
    /// centroidDepth <= -tau. `keyScratch` is a float span of stats.size().
    [[nodiscard]] static KeyCut ExactDepthCut(std::span<const TriangleViewStats> stats,
                                              float pixelBudget,
                                              std::span<float> keyScratch,
                                              std::span<std::uint32_t> sortScratch) noexcept;

    /// S_ceil(B) of §4.4, as a fraction of |T_FF| (0 when T_FF is empty).
    [[nodiscard]] static float CeilingSkip(std::span<const TriangleViewStats> stats,
                                           float pixelBudget,
                                           std::span<std::uint32_t> sortScratch) noexcept;
};

} // namespace nosp::spatial
