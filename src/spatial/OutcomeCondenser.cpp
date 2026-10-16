#include "nosp/spatial/OutcomeCondenser.hpp"

#include "nosp/neural/KnnConfidenceGate.hpp"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <numeric>
#include <random>
#include <span>
#include <stdexcept>
#include <vector>

// Lossless outcome-space condensing of onion anchors (onion-knn-prototype-solver,
// plan_onion_knn_prototype_solver.md section 4.3, playground idea 32). The contract
// (served, vote, ordering, unremovable) is the comment block of OutcomeCondenser.hpp.
//
// Every anchor keeps its k nearest members of the current kept set as a sorted list.
// Adding an anchor offers it to every list; removing an anchor (tentatively) rebuilds
// only the lists that held it. The served flags and the count of failing non-exempt
// anchors are maintained the same way, so a drop is kept iff the brute-force
// invariant still holds.

static_assert(nosp::spatial::kCondenseCandidates == nosp::neural::kKnnGateCandidates,
              "OutcomeCondenser shares the flat rule and plane family with KnnConfidenceGate");
static_assert(nosp::spatial::kCondenseMaxK == nosp::neural::kKnnGateMaxK,
              "OutcomeCondenser votes with the same k bound as KnnConfidenceGate");

namespace nosp::spatial {
namespace {

using CostVec = std::array<float, kCondenseCandidates>;

/// One neighbour of an anchor: squared distance to its key and its anchor index.
struct Neighbour {
    float dist2 = 0.0f;
    std::uint32_t id = 0;
};

/// The k nearest members of one anchor, sorted by (dist2, id) ascending.
struct NeighbourList {
    std::array<Neighbour, kCondenseMaxK> hits{};
    std::uint32_t size = 0;
};

/// Squared Euclidean distance in R^4. Same arithmetic order as neural::PoseKnnIndex,
/// so the ties resolve identically.
float SquaredDistance(const neural::PoseKey& a, const neural::PoseKey& b) noexcept {
    const float d0 = a.x[0] - b.x[0];
    const float d1 = a.x[1] - b.x[1];
    const float d2 = a.x[2] - b.x[2];
    const float d3 = a.x[3] - b.x[3];
    return d0 * d0 + d1 * d1 + d2 * d2 + d3 * d3;
}

/// Strict order on (dist2, id): smaller distance first, ties by smaller anchor index.
bool Precedes(float dist2, std::uint32_t id, const Neighbour& other) noexcept {
    return dist2 < other.dist2 || (dist2 == other.dist2 && id < other.id);
}

/// Offers (dist2, id) to a list holding at most k entries, keeping the (dist2, id) order.
void Offer(NeighbourList& list, std::uint32_t k, float dist2, std::uint32_t id) noexcept {
    std::uint32_t pos = 0;
    if (list.size < k) {
        pos = list.size++;
    } else if (Precedes(dist2, id, list.hits[k - 1])) {
        pos = k - 1;  // overwrites the current worst neighbour
    } else {
        return;
    }
    while (pos > 0 && Precedes(dist2, id, list.hits[pos - 1])) {
        list.hits[pos] = list.hits[pos - 1];
        --pos;
    }
    list.hits[pos] = Neighbour{ dist2, id };
}

/// Fills `list` with the k nearest of `members` (indices into keys) to `query`.
void NearestOver(const neural::PoseKey& query, std::span<const neural::PoseKey> keys,
                 std::span<const std::uint32_t> members, std::uint32_t k, NeighbourList& list) noexcept {
    list.size = 0;
    for (const std::uint32_t m : members) {
        Offer(list, k, SquaredDistance(query, keys[m]), m);
    }
}

/// True when `id` is one of the list's neighbours.
bool ListHolds(const NeighbourList& list, std::uint32_t id) noexcept {
    for (std::uint32_t h = 0; h < list.size; ++h) {
        if (list.hits[h].id == id) {
            return true;
        }
    }
    return false;
}

/// Plane proposed by the vote over `list`, the same rule as KnnConfidenceGate::Decide:
/// most votes; kNoPlane winners do not vote; ties go to the plane whose first voter
/// ranks nearest (lowest hit rank). kNoPlane when no neighbour votes.
std::uint16_t VoteOver(const NeighbourList& list, std::span<const std::uint16_t> winners) noexcept {
    std::array<std::uint16_t, kCondenseMaxK> planes{};
    std::array<std::uint32_t, kCondenseMaxK> votes{};
    std::array<std::uint32_t, kCondenseMaxK> firstRank{};
    std::uint32_t slots = 0;
    for (std::uint32_t r = 0; r < list.size; ++r) {
        const std::uint16_t w = winners[list.hits[r].id];
        if (w == neural::kNoPlane) {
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
    if (slots == 0) {
        return neural::kNoPlane;
    }

    std::uint32_t top = 0;
    for (std::uint32_t s = 1; s < slots; ++s) {
        if (votes[s] > votes[top] || (votes[s] == votes[top] && firstRank[s] < firstRank[top])) {
            top = s;
        }
    }
    return planes[top];
}

/// Served: `plane` passes the flat-or-retention rule against one anchor's measured costs.
/// The flat rule returns 1 or 0 and the non-flat rule returns rho, so one comparison covers both.
bool ServesPlane(const CostVec& costs, float sah, std::uint16_t plane, const CondenseConfig& cfg) noexcept {
    if (plane == neural::kNoPlane) {
        return false;
    }
    return neural::EffectiveRetention(costs, sah, plane, cfg.epsilonFlat, cfg.rhoMin) >= cfg.rhoMin;
}

/// Anchor visit order: identity for seed 0, otherwise a seeded shuffle of 0..n-1.
std::vector<std::uint32_t> MakeOrder(std::size_t n, std::uint64_t seed) {
    std::vector<std::uint32_t> order(n);
    std::iota(order.begin(), order.end(), 0u);
    if (seed != 0) {
        std::mt19937_64 rng(seed);
        std::shuffle(order.begin(), order.end(), rng);
    }
    return order;
}

} // namespace

std::uint16_t VoteOverMembers(const neural::PoseKey& query, std::span<const neural::PoseKey> keys,
                              std::span<const std::uint16_t> winners,
                              std::span<const std::uint32_t> members, std::uint32_t k) noexcept {
    NeighbourList list;
    NearestOver(query, keys, members, std::clamp(k, 1u, kCondenseMaxK), list);
    return VoteOver(list, winners);
}

CondenseResult CondenseOutcome(std::span<const neural::PoseKey> keys,
                               std::span<const std::array<float, kCondenseCandidates>> costs,
                               std::span<const float> sah, const CondenseConfig& cfg) {
    const std::size_t n = keys.size();
    if (costs.size() != n || sah.size() != n) {
        throw std::invalid_argument("CondenseOutcome: keys, costs and sah must hold one entry per anchor");
    }

    CondenseResult result;
    if (n == 0) {
        return result;
    }

    const std::uint32_t k = std::clamp(cfg.k, 1u, kCondenseMaxK);

    std::vector<std::uint16_t> winners(n);
    for (std::size_t i = 0; i < n; ++i) {
        winners[i] = neural::CostVectorWinner(costs[i]);
    }

    // Exempt anchors: those the full set cannot serve (their vote over all anchors fails).
    std::vector<std::uint32_t> all(n);
    std::iota(all.begin(), all.end(), 0u);
    std::vector<std::uint8_t> exempt(n, 0);
    NeighbourList list;
    for (std::size_t i = 0; i < n; ++i) {
        NearestOver(keys[i], keys, all, k, list);
        if (!ServesPlane(costs[i], sah[i], VoteOver(list, winners), cfg)) {
            exempt[i] = 1;
            result.unserved.push_back(static_cast<std::uint32_t>(i));
        }
    }

    // Unremovable: no other anchor's winner serves the anchor. Only the planes that win
    // somewhere are tried; a plane owned solely by the anchor itself does not count.
    std::array<std::uint32_t, kCondenseCandidates> ownerCount{};
    for (const std::uint16_t w : winners) {
        if (w != neural::kNoPlane) {
            ++ownerCount[w];
        }
    }
    for (std::size_t i = 0; i < n; ++i) {
        bool servedByOther = false;
        for (std::uint32_t p = 0; p < kCondenseCandidates && !servedByOther; ++p) {
            const std::uint32_t own = (winners[i] == p) ? 1u : 0u;
            if (ownerCount[p] > own && ServesPlane(costs[i], sah[i], static_cast<std::uint16_t>(p), cfg)) {
                servedByOther = true;
            }
        }
        if (!servedByOther) {
            result.unremovable.push_back(static_cast<std::uint32_t>(i));
        }
    }

    const std::vector<std::uint32_t> order = MakeOrder(n, cfg.orderSeed);

    // Per-anchor k-NN lists over the current kept set (maintained for every anchor).
    std::vector<NeighbourList> lists(n);
    std::vector<std::uint8_t> inKept(n, 0);
    std::vector<std::uint32_t> kept;

    const auto keep = [&](std::uint32_t a) {
        inKept[a] = 1;
        kept.push_back(a);
        for (std::size_t j = 0; j < n; ++j) {
            Offer(lists[j], k, SquaredDistance(keys[j], keys[a]), a);
        }
    };

    // Phase 1, Hart CNN: add every non-exempt anchor that the kept set does not serve,
    // until a pass adds nothing. With k > 1 a KEPT anchor can be outvoted by its kept
    // neighbours; then the next non-kept anchor in `order` is added and passes resume.
    // At worst every anchor is kept, which serves every non-exempt anchor by definition.
    keep(order[0]);
    std::size_t fillCursor = 0;
    bool added = true;
    while (added) {
        added = false;
        for (const std::uint32_t i : order) {
            if (inKept[i] || exempt[i]) {
                continue;
            }
            if (!ServesPlane(costs[i], sah[i], VoteOver(lists[i], winners), cfg)) {
                keep(i);
                added = true;
            }
        }
        ++result.passes;
        if (!added) {
            bool keptUnserved = false;
            for (const std::uint32_t i : kept) {
                if (!exempt[i] && !ServesPlane(costs[i], sah[i], VoteOver(lists[i], winners), cfg)) {
                    keptUnserved = true;
                    break;
                }
            }
            while (keptUnserved && fillCursor < n && inKept[order[fillCursor]]) {
                ++fillCursor;
            }
            if (keptUnserved && fillCursor < n) {
                keep(order[fillCursor]);
                added = true;
            }
        }
    }

    // Served flags of every anchor, and how many non-exempt anchors are currently unserved.
    std::vector<std::uint8_t> served(n, 0);
    std::size_t failing = 0;
    for (std::size_t i = 0; i < n; ++i) {
        served[i] = ServesPlane(costs[i], sah[i], VoteOver(lists[i], winners), cfg) ? 1 : 0;
        if (!exempt[i] && served[i] == 0) {
            ++failing;
        }
    }

    // Phase 2, reduced NN: tentatively drop each kept anchor; keep the drop iff every
    // non-exempt anchor is still served. Only lists holding the dropped anchor change.
    std::vector<std::uint32_t> affected;
    std::vector<std::uint32_t> remaining;
    std::vector<NeighbourList> trial;
    std::vector<std::uint8_t> trialServed;
    bool dropped = true;
    while (dropped) {
        dropped = false;
        for (const std::uint32_t r : order) {
            if (!inKept[r]) {
                continue;
            }

            affected.clear();
            for (std::size_t j = 0; j < n; ++j) {
                if (ListHolds(lists[j], r)) {
                    affected.push_back(static_cast<std::uint32_t>(j));
                }
            }

            remaining.clear();
            for (const std::uint32_t m : kept) {
                if (m != r) {
                    remaining.push_back(m);
                }
            }

            trial.resize(affected.size());
            trialServed.resize(affected.size());
            std::size_t failAfter = failing;
            for (std::size_t t = 0; t < affected.size(); ++t) {
                const std::uint32_t j = affected[t];
                NearestOver(keys[j], keys, remaining, k, trial[t]);
                trialServed[t] = ServesPlane(costs[j], sah[j], VoteOver(trial[t], winners), cfg) ? 1 : 0;
                if (!exempt[j]) {
                    if (served[j] == 0) {
                        --failAfter;
                    }
                    if (trialServed[t] == 0) {
                        ++failAfter;
                    }
                }
            }

            if (failAfter == 0) {
                for (std::size_t t = 0; t < affected.size(); ++t) {
                    lists[affected[t]] = trial[t];
                    served[affected[t]] = trialServed[t];
                }
                failing = failAfter;
                inKept[r] = 0;
                kept.erase(std::find(kept.begin(), kept.end(), r));
                dropped = true;
            }
        }
        ++result.passes;
    }

    std::sort(kept.begin(), kept.end());
    result.kept = std::move(kept);
    return result;
}

bool CheckLosslessInvariant(std::span<const neural::PoseKey> keys,
                            std::span<const std::array<float, kCondenseCandidates>> costs,
                            std::span<const float> sah, std::span<const std::uint32_t> kept,
                            std::span<const std::uint32_t> exempt, const CondenseConfig& cfg) {
    const std::size_t n = keys.size();
    if (costs.size() != n || sah.size() != n) {
        throw std::invalid_argument("CheckLosslessInvariant: keys, costs and sah must hold one entry per anchor");
    }
    for (const std::uint32_t id : kept) {
        if (id >= n) {
            throw std::invalid_argument("CheckLosslessInvariant: kept index out of range");
        }
    }
    std::vector<std::uint8_t> isExempt(n, 0);
    for (const std::uint32_t id : exempt) {
        if (id >= n) {
            throw std::invalid_argument("CheckLosslessInvariant: exempt index out of range");
        }
        isExempt[id] = 1;
    }

    const std::uint32_t k = std::clamp(cfg.k, 1u, kCondenseMaxK);
    std::vector<std::uint16_t> winners(n);
    for (std::size_t i = 0; i < n; ++i) {
        winners[i] = neural::CostVectorWinner(costs[i]);
    }

    NeighbourList list;
    for (std::size_t i = 0; i < n; ++i) {
        if (isExempt[i] != 0) {
            continue;
        }
        NearestOver(keys[i], keys, kept, k, list);
        if (!ServesPlane(costs[i], sah[i], VoteOver(list, winners), cfg)) {
            return false;
        }
    }
    return true;
}

} // namespace nosp::spatial
