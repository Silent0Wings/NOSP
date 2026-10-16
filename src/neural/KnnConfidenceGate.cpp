#include "nosp/neural/KnnConfidenceGate.hpp"

#include "nosp/spatial/PlaneRetentionProbe.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <vector>

// kNN confidence gate (knn-confidence-gate, plan_knn_confidence_gate.md section 4.2,
// playground idea 29). Signal semantics follow "Signal semantics" in the frozen
// interface spec (idea29_interfaces.md); the flat rule is the shared
// nosp::spatial::ComputeRetentionVerdict, so the gate and the tools agree on it.

namespace nosp::neural {
namespace {

constexpr float kInfF = std::numeric_limits<float>::infinity();
constexpr double kInfD = std::numeric_limits<double>::infinity();

/// Smallest finite entry of a cost vector; +inf when no entry is finite.
float FiniteMin(std::span<const float, kKnnGateCandidates> costs) noexcept {
    float best = kInfF;
    for (const float c : costs) {
        if (std::isfinite(c) && c < best) {
            best = c;
        }
    }
    return best;
}

/// k is clamped to [1, kKnnGateMaxK] everywhere the gate uses it.
std::uint32_t ClampK(std::uint32_t k) noexcept {
    return std::clamp(k, 1u, kKnnGateMaxK);
}

} // namespace

std::uint16_t CostVectorWinner(std::span<const float, kKnnGateCandidates> costs) noexcept {
    std::uint16_t winner = kNoPlane;
    float best = kInfF;
    for (std::uint32_t i = 0; i < kKnnGateCandidates; ++i) {
        const float c = costs[i];
        // Strict '<' keeps the lowest index on ties; NaN and +inf never win.
        if (std::isfinite(c) && c < best) {
            best = c;
            winner = static_cast<std::uint16_t>(i);
        }
    }
    return winner;
}

float EffectiveRetention(std::span<const float, kKnnGateCandidates> costs, float sah, std::uint16_t plane,
                         float epsilonFlat, float retentionThreshold) noexcept {
    // A plane outside the candidate family (or kNoPlane) counts as rejected: cost +inf.
    const double cHeld = (plane == kNoPlane || plane >= kKnnGateCandidates)
                             ? kInfD
                             : static_cast<double>(costs[plane]);
    const double cOptRaw = static_cast<double>(FiniteMin(costs));
    const spatial::RetentionVerdict v = spatial::ComputeRetentionVerdict(
        cHeld, cOptRaw, static_cast<double>(sah), epsilonFlat, retentionThreshold);
    if (v.flat) {
        return v.pass ? 1.0f : 0.0f;
    }
    return v.rho;
}

KnnConfidenceGate::KnnConfidenceGate(const PoseKnnIndex& index,
                                     std::span<const std::array<float, kKnnGateCandidates>> costs,
                                     std::span<const float> sah, KnnGateThresholds t)
    : index_(&index), costs_(costs), sah_(sah), t_(t) {
    const std::size_t n = index.Size();
    if (costs.size() != n || sah.size() != n) {
        throw std::invalid_argument("KnnConfidenceGate: costs and sah must hold one entry per index key");
    }
    t_.k = ClampK(t.k);
    const std::uint32_t k = t_.k;

    winners_.resize(n);
    for (std::size_t i = 0; i < n; ++i) {
        winners_[i] = CostVectorWinner(costs[i]);
    }

    // Median leave-one-out k-th neighbour distance. With n <= k no training key has
    // a k-th neighbour besides itself, so the fallback 1.0 applies.
    medianKth_ = 1.0f;
    if (n <= k) {
        return;
    }

    // Each key queries k+1 neighbours; its own id is dropped and the k-th remaining
    // hit gives the distance. The scratch buffer is construction-time only.
    std::vector<KnnHit> scratch(static_cast<std::size_t>(k) + 1);
    std::vector<float> kthDist;
    kthDist.reserve(n);
    for (std::uint32_t i = 0; i < n; ++i) {
        const std::uint32_t got = index.Query(index.Key(i), k + 1, scratch);
        float kth = kInfF;
        std::uint32_t rank = 0;  // number of non-self hits already passed
        bool skippedSelf = false;
        for (std::uint32_t h = 0; h < got; ++h) {
            if (!skippedSelf && scratch[h].id == i) {
                skippedSelf = true;
                continue;
            }
            if (rank + 1 == k) {
                kth = std::sqrt(scratch[h].dist2);
                break;
            }
            ++rank;
        }
        kthDist.push_back(kth);
    }

    std::sort(kthDist.begin(), kthDist.end());
    const std::size_t mid = n / 2;
    const double median = (n % 2 == 1)
                              ? static_cast<double>(kthDist[mid])
                              : 0.5 * (static_cast<double>(kthDist[mid - 1]) + static_cast<double>(kthDist[mid]));
    if (std::isfinite(median) && median > 0.0) {
        medianKth_ = static_cast<float>(median);
    }
}

KnnGateDecision KnnConfidenceGate::Decide(const PoseKey& q, std::optional<std::uint16_t> heldPlane,
                                          std::span<KnnHit> scratch) const noexcept {
    KnnGateDecision d{};
    const std::uint32_t k = t_.k;
    if (scratch.size() < k) {
        return d;
    }

    const std::uint32_t real = index_->Query(q, k, scratch.first(k));
    if (real == 0) {
        return d;
    }
    const std::span<const KnnHit> hits = scratch.first(real);

    // Vote among the hits' winners. Fixed buffers: at most k distinct planes.
    std::array<std::uint16_t, kKnnGateMaxK> planes{};
    std::array<std::uint32_t, kKnnGateMaxK> votes{};
    std::array<std::uint32_t, kKnnGateMaxK> firstRank{};
    std::uint32_t slots = 0;
    for (std::uint32_t r = 0; r < real; ++r) {
        const std::uint16_t w = winners_[hits[r].id];
        if (w == kNoPlane) {
            continue;
        }
        std::uint32_t s = 0;
        while (s < slots && planes[s] != w) {
            ++s;
        }
        if (s == slots) {
            planes[s] = w;
            votes[s] = 0;
            firstRank[s] = r;
            ++slots;
        }
        ++votes[s];
    }

    // Top plane: most votes; ties go to the plane whose first voter ranks nearest.
    const bool hasTop = slots > 0;
    std::uint32_t top = 0;
    for (std::uint32_t s = 1; s < slots; ++s) {
        if (votes[s] > votes[top] || (votes[s] == votes[top] && firstRank[s] < firstRank[top])) {
            top = s;
        }
    }
    std::uint32_t runnerUp = 0;
    for (std::uint32_t s = 0; s < slots; ++s) {
        if (s != top) {
            runnerUp = std::max(runnerUp, votes[s]);
        }
    }
    d.sMargin = hasTop ? static_cast<float>(votes[top] - runnerUp) / static_cast<float>(k) : 0.0f;

    // Proposed plane: the held plane (G2) when given, else the vote winner (G1).
    const std::uint16_t voted = hasTop ? planes[top] : kNoPlane;
    const std::uint16_t proposed = heldPlane.value_or(voted);
    d.plane = proposed;

    d.sDist = std::sqrt(hits[real - 1].dist2) / medianKth_;

    if (proposed != kNoPlane) {
        float agree = kInfF;
        for (const KnnHit& h : hits) {
            agree = std::min(agree, EffectiveRetention(costs_[h.id], sah_[h.id], proposed,
                                                       t_.epsilonFlat, t_.retentionThreshold));
        }
        d.sAgree = agree;
    }

    d.accept = Accepts(d, t_);
    return d;
}

bool KnnConfidenceGate::Accepts(const KnnGateDecision& d, const KnnGateThresholds& t) noexcept {
    return d.plane != kNoPlane && d.sAgree >= t.agreeMin && d.sMargin >= t.marginMin && d.sDist <= t.distMax;
}

} // namespace nosp::neural
