#pragma once

// Lossless outcome-space condensing of onion anchors (onion-knn-prototype-solver,
// plan_onion_knn_prototype_solver.md section 4.3, playground idea 32).
//
// Anchor i carries a pose key, its MEASURED 153-entry cost vector and its SAH cost.
// Its winner w_i is CostVectorWinner(costs[i]) (argmin, ties lowest index).
//
// "Served": anchor i is served by a kept set K when the k-NN vote over K at key i
// (k nearest kept keys, i itself included when i is in K) proposes a plane b with
//   neural::EffectiveRetention(costs[i], sah[i], b, epsilonFlat, rhoMin) passes,
// i.e. flat -> the flat rule passes (value 1), non-flat -> rho >= rhoMin.
// Vote rule (identical to neural::KnnConfidenceGate::Decide, so the runtime lookup
// proposes the same plane): the plane with the most votes among the hits' winners
// (kNoPlane winners do not vote); ties go to the plane whose first voter has the
// lowest hit rank. Hit order is PoseKnnIndex order: dist2 ascending, ties by
// ANCHOR index ascending (not kept-set position).
//
// Invariant (lossless): after CondenseOutcome, every anchor that is served by the
// FULL anchor set is served by `kept`. Anchors the full set cannot serve are
// listed in `unserved` and exempt (with k = 1 that is only an anchor whose winner
// is kNoPlane).
//
// Algorithm (deterministic for a fixed orderSeed):
//   order  = permutation of 0..n-1 from std::mt19937_64(orderSeed) + std::shuffle
//            (orderSeed = 0 -> identity order);
//   phase 1, Hart CNN: K = { order[0] }; repeat passes over `order`, adding every
//            anchor i not in K that K does not serve and the full set does, until
//            a pass adds nothing; if a non-exempt KEPT anchor is then still unserved
//            (possible for k > 1: outvoted by kept neighbours), add the next anchor
//            of `order` not in K and resume passes (worst case K = all anchors);
//   phase 2, reduced NN: repeat passes over K in `order` order; tentatively drop
//            each kept anchor r and keep the drop iff the invariant still holds
//            over every non-exempt anchor; stop when a pass drops nothing.
//   `passes` counts every phase-1 and phase-2 pass.
//
// "Unremovable": anchor i is unremovable when no OTHER anchor's winner serves it
// (for every j != i, EffectiveRetention(costs[i], sah[i], w_j) fails). The vote
// over any set without i proposes some other anchor's winner, so a servable
// unremovable anchor is always in `kept`.

#include "nosp/neural/PoseKnnIndex.hpp"

#include <array>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

inline constexpr std::uint32_t kCondenseCandidates = 153;
inline constexpr std::uint32_t kCondenseMaxK = 8;

struct CondenseConfig {
    float rhoMin = 0.97f;         ///< Retention a served non-flat anchor must keep
    float epsilonFlat = 0.005f;   ///< Headroom below which an anchor is flat (0.5 %)
    std::uint32_t k = 1;          ///< Vote size, clamped to [1, kCondenseMaxK]
    std::uint64_t orderSeed = 0;  ///< 0 = identity order
};

struct CondenseResult {
    std::vector<std::uint32_t> kept;         ///< Anchor indices, ascending
    std::vector<std::uint32_t> unremovable;  ///< Anchor indices, ascending (subset of kept unless unserved)
    std::vector<std::uint32_t> unserved;     ///< Anchors the full set cannot serve, ascending (exempt)
    std::uint32_t passes = 0;
};

/// Condense `keys` (costs[i], sah[i] belong to keys[i]; sizes must match, else
/// std::invalid_argument). An empty input returns an empty result. Allocates.
[[nodiscard]] CondenseResult CondenseOutcome(std::span<const neural::PoseKey> keys,
                                             std::span<const std::array<float, kCondenseCandidates>> costs,
                                             std::span<const float> sah, const CondenseConfig& cfg);

/// Plane the vote over the anchors in `members` proposes at `query` (same vote rule
/// as above; `members` holds anchor indices into keys/winners, any order, no
/// duplicates). kNoPlane (0xFFFF) when no member has a winner. Brute force,
/// allocation-free; used by the condenser, its tests and the tool's checks.
[[nodiscard]] std::uint16_t VoteOverMembers(const neural::PoseKey& query, std::span<const neural::PoseKey> keys,
                                            std::span<const std::uint16_t> winners,
                                            std::span<const std::uint32_t> members, std::uint32_t k) noexcept;

/// True when every anchor not in `exempt` is served by `kept` (cfg.k, cfg.rhoMin,
/// cfg.epsilonFlat). Brute force reference check of the lossless invariant; allocates.
[[nodiscard]] bool CheckLosslessInvariant(std::span<const neural::PoseKey> keys,
                                          std::span<const std::array<float, kCondenseCandidates>> costs,
                                          std::span<const float> sah, std::span<const std::uint32_t> kept,
                                          std::span<const std::uint32_t> exempt, const CondenseConfig& cfg);

} // namespace nosp::spatial
