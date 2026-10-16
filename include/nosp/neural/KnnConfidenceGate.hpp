#pragma once

// kNN confidence gate (knn-confidence-gate, plan_knn_confidence_gate.md section 4.2,
// playground idea 29). kNN does not choose the plane: it decides whether a
// proposed plane (the kNN vote, arm G1, or the currently held plane, arm G2)
// can be trusted at a query pose, from three signals:
//   s_dist   distance to the k-th neighbour / median training k-th distance;
//   s_margin (votes of the top plane - votes of the runner-up) / k;
//   s_agree  min over the k neighbours of the retention rho_j(proposed plane),
//            read from each neighbour's MEASURED 153-entry cost vector with the
//            PlaneRetentionProbe flat rule (ComputeRetentionVerdict).

#include "nosp/neural/PoseKnnIndex.hpp"

#include <array>
#include <cstdint>
#include <limits>
#include <optional>
#include <span>
#include <vector>

namespace nosp::neural {

inline constexpr std::uint32_t kKnnGateCandidates = 153;  ///< Axis family: 3 axes x 51 offsets
inline constexpr std::uint32_t kKnnGateMaxK = 8;
inline constexpr std::uint16_t kNoPlane = 0xFFFFu;

/// Accept iff sAgree >= agreeMin and sMargin >= marginMin and sDist <= distMax.
/// A signal is disabled with agreeMin = -inf, marginMin = -inf or distMax = +inf
/// (the distance-only baseline disables the first two). k is clamped to [1, kKnnGateMaxK].
/// A disabled signal admits every value, including sAgree = -inf (a plane rejected at
/// some neighbour): that is what makes the distance-only baseline distance-only.
/// A missing plane (kNoPlane) is always rejected.
struct KnnGateThresholds {
    float agreeMin = -std::numeric_limits<float>::infinity();
    float marginMin = -std::numeric_limits<float>::infinity();
    float distMax = std::numeric_limits<float>::infinity();
    std::uint32_t k = 5;
    float epsilonFlat = 0.005f;        ///< Headroom below which a neighbour is flat (0.5 %)
    float retentionThreshold = 0.97f;  ///< rho a non-flat neighbour must keep
};

struct KnnGateDecision {
    bool accept = false;
    std::uint16_t plane = kNoPlane;  ///< Proposed plane (vote or held); kNoPlane when none exists
    float sAgree = -std::numeric_limits<float>::infinity();
    float sMargin = 0.0f;
    float sDist = std::numeric_limits<float>::infinity();
};

/// Effective retention of candidate `plane` against one measured cost vector:
/// ComputeRetentionVerdict(costs[plane], min(costs), sah, epsilonFlat, threshold);
/// flat -> 1 when it passes, else 0; non-flat -> rho (a rejected plane, cost +inf,
/// gives -inf). Shared by the gate and the tools so the flat rule exists once.
[[nodiscard]] float EffectiveRetention(std::span<const float, kKnnGateCandidates> costs, float sah,
                                       std::uint16_t plane, float epsilonFlat,
                                       float retentionThreshold) noexcept;

/// Argmin of a cost vector (ties: lowest index); kNoPlane when every entry is +inf or NaN.
[[nodiscard]] std::uint16_t CostVectorWinner(std::span<const float, kKnnGateCandidates> costs) noexcept;

class KnnConfidenceGate {
public:
    /// `index`, `costs` and `sah` must outlive the gate; costs[i] and sah[i]
    /// belong to index key i (sizes must equal index.Size(), else
    /// std::invalid_argument). Construction precomputes each key's winner and
    /// the median leave-one-out k-th-neighbour distance (allocates).
    KnnConfidenceGate(const PoseKnnIndex& index, std::span<const std::array<float, kKnnGateCandidates>> costs,
                      std::span<const float> sah, KnnGateThresholds t);

    /// Decide for query `q`. Proposed plane: `heldPlane` when given (G2), else the
    /// kNN vote (most votes among the k neighbours' winners; ties: the plane whose
    /// first voter is nearest, i.e. lowest hit rank). s_margin is always the
    /// vote margin. `scratch.size()` must be >= k (else the decision rejects with
    /// default signals). Allocation-free; deterministic.
    [[nodiscard]] KnnGateDecision Decide(const PoseKey& q, std::optional<std::uint16_t> heldPlane,
                                         std::span<KnnHit> scratch) const noexcept;

    /// Same signals, judged against other thresholds (k must equal Thresholds().k).
    [[nodiscard]] static bool Accepts(const KnnGateDecision& d, const KnnGateThresholds& t) noexcept;

    [[nodiscard]] const KnnGateThresholds& Thresholds() const noexcept { return t_; }
    [[nodiscard]] float MedianKthDistance() const noexcept { return medianKth_; }
    [[nodiscard]] std::uint16_t Winner(std::uint32_t id) const noexcept { return winners_[id]; }

private:
    const PoseKnnIndex* index_ = nullptr;
    std::span<const std::array<float, kKnnGateCandidates>> costs_;
    std::span<const float> sah_;
    KnnGateThresholds t_;
    std::vector<std::uint16_t> winners_;
    float medianKth_ = 1.0f;  ///< Median leave-one-out k-th neighbour distance (not squared); 1 when undefined
};

} // namespace nosp::neural
