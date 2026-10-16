// Tests for nosp::spatial::CondenseOutcome, CheckLosslessInvariant and VoteOverMembers
// (plan_onion_knn_prototype_solver.md section 4.3; playground idea 32). Self-contained harness.

#include "nosp/spatial/OutcomeCondenser.hpp"

#include "nosp/neural/KnnConfidenceGate.hpp"
#include "nosp/neural/PoseKnnIndex.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <initializer_list>
#include <limits>
#include <numeric>
#include <optional>
#include <random>
#include <span>
#include <stdexcept>
#include <utility>
#include <vector>

namespace nn = nosp::neural;
namespace sp = nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

constexpr float kInf = std::numeric_limits<float>::infinity();
using CostVec = std::array<float, sp::kCondenseCandidates>;

constexpr std::array<std::uint16_t, 4> kClusterBin{ 10, 40, 77, 120 };

struct Anchors {
    std::vector<nn::PoseKey> keys;
    std::vector<CostVec> costs;
    std::vector<float> sah;
};

nn::PoseKey Point(float x0, float x1, float x2, float x3) {
    nn::PoseKey key;
    key.x = { x0, x1, x2, x3 };
    return key;
}

/// Four pose clusters, cluster c = i % 4 prefers bin kClusterBin[c]. Anchor kinds (i % 10):
///   8, 9  flat: winner at 99.8, next bin at 100.2 (headroom 0.2 %, inside the flat tolerance);
///   6, 7  self-only: winner on a private bin 130 + i % 23 that no other anchor finds finite;
///   5     boundary: winner on the NEXT cluster's bin;
///   rest  non-flat: winner at 90..90.5 (headroom about 10 %), every other bin +inf.
/// sah = 100 for every anchor.
Anchors MakeClusterAnchors(std::uint32_t seed, std::size_t n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> noise(-0.05f, 0.05f);
    std::uniform_real_distribution<float> unit(0.0f, 1.0f);
    const std::array<std::array<float, 4>, 4> centers{ {
        { 0.8f, 0.0f, 0.0f, 0.0f },
        { 0.0f, 0.8f, 0.0f, 0.0f },
        { 0.0f, 0.0f, 0.8f, 0.0f },
        { 0.3f, 0.3f, 0.3f, 0.3f },
    } };

    Anchors a;
    for (std::size_t i = 0; i < n; ++i) {
        const std::size_t c = i % 4;
        nn::PoseKey key;
        for (std::size_t d = 0; d < 4; ++d) {
            key.x[d] = centers[c][d] + noise(rng);
        }

        CostVec costs;
        costs.fill(kInf);
        const std::size_t kind = i % 10;
        if (kind >= 8) {
            const std::size_t bin = kClusterBin[c];
            costs[bin] = 99.8f;
            costs[bin + 1] = 100.2f;
        } else if (kind >= 6) {
            costs[130 + i % 23] = 90.0f + 0.5f * unit(rng);
        } else {
            const std::size_t owner = (kind == 5) ? (c + 1) % 4 : c;
            costs[kClusterBin[owner]] = 90.0f + 0.5f * unit(rng);
        }

        a.keys.push_back(key);
        a.costs.push_back(costs);
        a.sah.push_back(100.0f);
    }
    return a;
}

std::vector<nn::PoseKey> MakeQueries(std::uint32_t seed, std::size_t n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(-1.0f, 1.0f);
    std::vector<nn::PoseKey> out;
    out.reserve(n);
    for (std::size_t i = 0; i < n; ++i) {
        nn::PoseKey key;
        for (float& x : key.x) {
            x = pos(rng);
        }
        out.push_back(key);
    }
    return out;
}

std::vector<std::uint16_t> WinnersOf(const Anchors& a) {
    std::vector<std::uint16_t> winners(a.keys.size());
    for (std::size_t i = 0; i < a.keys.size(); ++i) {
        winners[i] = nn::CostVectorWinner(a.costs[i]);
    }
    return winners;
}

std::vector<std::uint32_t> IdentityMembers(std::size_t n) {
    std::vector<std::uint32_t> all(n);
    std::iota(all.begin(), all.end(), 0u);
    return all;
}

sp::CondenseResult Condense(const Anchors& a, const sp::CondenseConfig& cfg) {
    return sp::CondenseOutcome(a.keys, a.costs, a.sah, cfg);
}

bool SortedUnique(const std::vector<std::uint32_t>& v) {
    return std::is_sorted(v.begin(), v.end()) && std::adjacent_find(v.begin(), v.end()) == v.end();
}

bool Contains(const std::vector<std::uint32_t>& sorted, std::uint32_t id) {
    return std::binary_search(sorted.begin(), sorted.end(), id);
}

template <typename F>
bool Throws(F&& f) {
    try {
        std::forward<F>(f)();
    } catch (const std::invalid_argument&) {
        return true;
    }
    return false;
}

// -----------------------------------------------------------------------------
// Brute-force reference condenser: the same algorithm as the header comment, written
// with no incremental bookkeeping (every served check re-votes over the full kept set).
// -----------------------------------------------------------------------------
struct Reference {
    std::vector<std::uint32_t> kept;
    std::vector<std::uint32_t> unremovable;
    std::vector<std::uint32_t> unserved;
    std::uint32_t passes = 0;
};

std::vector<std::uint32_t> Members(const std::vector<bool>& inK) {
    std::vector<std::uint32_t> out;
    for (std::size_t i = 0; i < inK.size(); ++i) {
        if (inK[i]) {
            out.push_back(static_cast<std::uint32_t>(i));
        }
    }
    return out;
}

bool RefServes(const Anchors& a, const std::vector<std::uint16_t>& winners, std::size_t i,
               const std::vector<std::uint32_t>& members, std::uint32_t k, const sp::CondenseConfig& cfg) {
    const std::uint16_t plane = sp::VoteOverMembers(a.keys[i], a.keys, winners, members, k);
    return plane != nn::kNoPlane &&
           nn::EffectiveRetention(a.costs[i], a.sah[i], plane, cfg.epsilonFlat, cfg.rhoMin) >= cfg.rhoMin;
}

Reference BruteCondense(const Anchors& a, const sp::CondenseConfig& cfg) {
    Reference r;
    const std::size_t n = a.keys.size();
    if (n == 0) {
        return r;
    }
    const std::uint32_t k = std::clamp(cfg.k, 1u, sp::kCondenseMaxK);
    const std::vector<std::uint16_t> winners = WinnersOf(a);
    const std::vector<std::uint32_t> all = IdentityMembers(n);

    std::vector<bool> exempt(n, false);
    for (std::size_t i = 0; i < n; ++i) {
        if (!RefServes(a, winners, i, all, k, cfg)) {
            exempt[i] = true;
            r.unserved.push_back(static_cast<std::uint32_t>(i));
        }
    }

    std::vector<std::uint32_t> order = IdentityMembers(n);
    if (cfg.orderSeed != 0) {
        std::mt19937_64 rng(cfg.orderSeed);
        std::shuffle(order.begin(), order.end(), rng);
    }

    // Phase 1: Hart CNN.
    std::vector<bool> inK(n, false);
    inK[order[0]] = true;
    std::size_t fillCursor = 0;
    bool added = true;
    while (added) {
        added = false;
        for (const std::uint32_t i : order) {
            if (inK[i] || exempt[i]) {
                continue;
            }
            if (!RefServes(a, winners, i, Members(inK), k, cfg)) {
                inK[i] = true;
                added = true;
            }
        }
        ++r.passes;
        if (!added) {
            // Fallback: a kept anchor outvoted by kept neighbours pulls in the next anchor.
            bool keptUnserved = false;
            for (std::uint32_t i = 0; i < n; ++i) {
                if (inK[i] && !exempt[i] && !RefServes(a, winners, i, Members(inK), k, cfg)) {
                    keptUnserved = true;
                    break;
                }
            }
            while (keptUnserved && fillCursor < n && inK[order[fillCursor]]) {
                ++fillCursor;
            }
            if (keptUnserved && fillCursor < n) {
                inK[order[fillCursor]] = true;
                added = true;
            }
        }
    }

    // Phase 2: reduced NN.
    bool dropped = true;
    while (dropped) {
        dropped = false;
        for (const std::uint32_t c : order) {
            if (!inK[c]) {
                continue;
            }
            inK[c] = false;
            const std::vector<std::uint32_t> members = Members(inK);
            bool holds = true;
            for (std::size_t i = 0; i < n && holds; ++i) {
                if (!exempt[i] && !RefServes(a, winners, i, members, k, cfg)) {
                    holds = false;
                }
            }
            if (holds) {
                dropped = true;
            } else {
                inK[c] = true;
            }
        }
        ++r.passes;
    }

    // Unremovable: no other anchor's winner serves it.
    for (std::size_t i = 0; i < n; ++i) {
        bool unremovable = true;
        for (std::size_t j = 0; j < n && unremovable; ++j) {
            if (j == i || winners[j] == nn::kNoPlane) {
                continue;
            }
            if (nn::EffectiveRetention(a.costs[i], a.sah[i], winners[j], cfg.epsilonFlat, cfg.rhoMin) >= cfg.rhoMin) {
                unremovable = false;
            }
        }
        if (unremovable) {
            r.unremovable.push_back(static_cast<std::uint32_t>(i));
        }
    }

    for (std::size_t i = 0; i < n; ++i) {
        if (inK[i]) {
            r.kept.push_back(static_cast<std::uint32_t>(i));
        }
    }
    return r;
}

// -----------------------------------------------------------------------------
// (1) The lossless invariant holds on the result for k = 1, 3, 5 and several seeds.
// The kept list is ascending and duplicate-free, and so is the unserved list.
// -----------------------------------------------------------------------------
void TestInvariantAcrossOrdersAndK() {
    const Anchors a = MakeClusterAnchors(4242u, 300);
    for (const std::uint32_t k : { 1u, 3u, 5u }) {
        for (const std::uint64_t seed : { 0ull, 1ull, 7ull, 99ull }) {
            sp::CondenseConfig cfg;
            cfg.k = k;
            cfg.orderSeed = seed;
            const sp::CondenseResult res = Condense(a, cfg);
            CHECK(SortedUnique(res.kept));
            CHECK(SortedUnique(res.unserved));
            CHECK(!res.kept.empty());
            CHECK(sp::CheckLosslessInvariant(a.keys, a.costs, a.sah, res.kept, res.unserved, cfg));
        }
    }
}

// -----------------------------------------------------------------------------
// (2) Brute-force reference: kept, unremovable, unserved and passes are identical.
// -----------------------------------------------------------------------------
void TestMatchesBruteForceReference() {
    const Anchors a = MakeClusterAnchors(77u, 60);
    for (const std::uint32_t k : { 1u, 3u, 5u }) {
        for (const std::uint64_t seed : { 0ull, 1ull, 7ull }) {
            sp::CondenseConfig cfg;
            cfg.k = k;
            cfg.orderSeed = seed;
            const sp::CondenseResult lib = Condense(a, cfg);
            const Reference ref = BruteCondense(a, cfg);
            CHECK(lib.kept == ref.kept);
            CHECK(lib.unremovable == ref.unremovable);
            CHECK(lib.unserved == ref.unserved);
            CHECK(lib.passes == ref.passes);
        }
    }
}

// -----------------------------------------------------------------------------
// (3) Every unremovable anchor that the full set serves is in kept.
// -----------------------------------------------------------------------------
void TestUnremovableCovered() {
    const Anchors a = MakeClusterAnchors(4242u, 300);
    for (const std::uint32_t k : { 1u, 3u, 5u }) {
        for (const std::uint64_t seed : { 0ull, 7ull }) {
            sp::CondenseConfig cfg;
            cfg.k = k;
            cfg.orderSeed = seed;
            const sp::CondenseResult res = Condense(a, cfg);
            for (const std::uint32_t u : res.unremovable) {
                if (!Contains(res.unserved, u)) {
                    CHECK(Contains(res.kept, u));
                }
            }
        }
    }
}

// -----------------------------------------------------------------------------
// (4) Same seed gives an identical result. Different seeds keep the invariant (checked
// in TestInvariantAcrossOrdersAndK).
// -----------------------------------------------------------------------------
void TestSameSeedDeterministic() {
    const Anchors a = MakeClusterAnchors(4242u, 300);
    sp::CondenseConfig cfg;
    cfg.k = 3;
    cfg.orderSeed = 7;
    const sp::CondenseResult r1 = Condense(a, cfg);
    const sp::CondenseResult r2 = Condense(a, cfg);
    CHECK(r1.kept == r2.kept);
    CHECK(r1.unremovable == r2.unremovable);
    CHECK(r1.unserved == r2.unserved);
    CHECK(r1.passes == r2.passes);
}

// -----------------------------------------------------------------------------
// (5) Flat rule. A is flat (sah 100, costs {3: 99.8, 4: 100.2, 5: 101}), so plane 4 passes
// (100.2 <= 99.8 * 1.005) and plane 5 fails. B wins 4 at its optimum; C wins 5 with
// headroom 50 %. Keys: A at x = 0, B at x = 10, C at x = 20 (k = 1 votes the nearest).
// -----------------------------------------------------------------------------
void TestFlatRuleServes() {
    CostVec ca;
    ca.fill(kInf);
    ca[3] = 99.8f;
    ca[4] = 100.2f;
    ca[5] = 101.0f;
    CostVec cb;
    cb.fill(kInf);
    cb[4] = 100.0f;
    CostVec cc;
    cc.fill(kInf);
    cc[5] = 50.0f;

    CHECK(nn::EffectiveRetention(ca, 100.0f, 4, 0.005f, 0.97f) == 1.0f);
    CHECK(nn::EffectiveRetention(ca, 100.0f, 5, 0.005f, 0.97f) == 0.0f);

    Anchors a;
    a.keys = { Point(0.0f, 0.0f, 0.0f, 0.0f), Point(10.0f, 0.0f, 0.0f, 0.0f), Point(20.0f, 0.0f, 0.0f, 0.0f) };
    a.costs = { ca, cb, cc };
    a.sah = { 100.0f, 100.0f, 100.0f };

    // Kept {B}: A's vote is plane 4 (flat, within tolerance) and B serves itself.
    const std::vector<std::uint32_t> keptB{ 1 };
    const std::vector<std::uint32_t> exemptC{ 2 };
    sp::CondenseConfig cfg;
    cfg.k = 1;
    CHECK(sp::CheckLosslessInvariant(a.keys, a.costs, a.sah, keptB, exemptC, cfg));

    // Kept {C}: A's vote is plane 5, which the flat rule rejects.
    const std::vector<std::uint32_t> keptC{ 2 };
    const std::vector<std::uint32_t> exemptB{ 1 };
    CHECK(!sp::CheckLosslessInvariant(a.keys, a.costs, a.sah, keptC, exemptB, cfg));

    // Condensing: nothing is unserved, B and C cannot be removed, A is dropped.
    const sp::CondenseResult res = Condense(a, cfg);
    CHECK(res.unserved.empty());
    CHECK(res.kept == (std::vector<std::uint32_t>{ 1, 2 }));
    CHECK(res.unremovable == (std::vector<std::uint32_t>{ 1, 2 }));
    CHECK(sp::CheckLosslessInvariant(a.keys, a.costs, a.sah, res.kept, res.unserved, cfg));
}

// -----------------------------------------------------------------------------
// (6) VoteOverMembers equals KnnConfidenceGate::Decide (open thresholds) when the members
// are all anchors, on random queries and on the anchor keys themselves (distance ties).
// -----------------------------------------------------------------------------
void TestVoteOverMembersMatchesGate() {
    const Anchors a = MakeClusterAnchors(4242u, 300);
    const nn::PoseKnnIndex index(a.keys);
    const std::vector<std::uint16_t> winners = WinnersOf(a);
    const std::vector<std::uint32_t> all = IdentityMembers(a.keys.size());

    std::vector<nn::PoseKey> queries = MakeQueries(55u, 150);
    for (std::size_t i = 0; i < 20; ++i) {
        queries.push_back(a.keys[i]);
    }

    std::array<nn::KnnHit, nn::kKnnGateMaxK> scratch{};
    for (const std::uint32_t k : { 1u, 3u, 5u }) {
        nn::KnnGateThresholds t;
        t.k = k;
        const nn::KnnConfidenceGate gate(index, a.costs, a.sah, t);
        for (const nn::PoseKey& q : queries) {
            const nn::KnnGateDecision d = gate.Decide(q, std::nullopt, scratch);
            CHECK(sp::VoteOverMembers(q, a.keys, winners, all, k) == d.plane);
        }
    }
}

// -----------------------------------------------------------------------------
// (7) VoteOverMembers performs no heap allocation.
// -----------------------------------------------------------------------------
void TestVoteNoAlloc() {
    const Anchors a = MakeClusterAnchors(4242u, 300);
    const std::vector<std::uint16_t> winners = WinnersOf(a);
    const std::vector<std::uint32_t> all = IdentityMembers(a.keys.size());
    const std::vector<nn::PoseKey> queries = MakeQueries(56u, 200);
    std::vector<std::uint16_t> out(queries.size(), 0);

    NOSP_EXPECT_NO_ALLOC({
        for (std::size_t i = 0; i < queries.size(); ++i) {
            out[i] = sp::VoteOverMembers(queries[i], a.keys, winners, all, 5u);
        }
    });
    CHECK(out.size() == queries.size());
}

// -----------------------------------------------------------------------------
// (8) Empty input, size mismatches and the empty vote.
// -----------------------------------------------------------------------------
void TestEmptyAndSizeMismatch() {
    const std::vector<nn::PoseKey> noKeys;
    const std::vector<CostVec> noCosts;
    const std::vector<float> noSah;
    sp::CondenseConfig cfg;
    cfg.k = 3;

    const sp::CondenseResult empty = sp::CondenseOutcome(noKeys, noCosts, noSah, cfg);
    CHECK(empty.kept.empty());
    CHECK(empty.unremovable.empty());
    CHECK(empty.unserved.empty());
    CHECK(empty.passes == 0);
    CHECK(sp::CheckLosslessInvariant(noKeys, noCosts, noSah, empty.kept, empty.unserved, cfg));

    const std::vector<nn::PoseKey> threeKeys(3);
    const std::vector<CostVec> twoCosts(2);
    const std::vector<CostVec> threeCosts(3);
    const std::vector<float> threeSah(3, 1.0f);
    const std::vector<float> twoSah(2, 1.0f);

    bool threw = Throws([&] { static_cast<void>(sp::CondenseOutcome(threeKeys, twoCosts, threeSah, cfg)); });
    CHECK(threw);
    threw = Throws([&] { static_cast<void>(sp::CondenseOutcome(threeKeys, threeCosts, twoSah, cfg)); });
    CHECK(threw);
    threw = Throws([&] { static_cast<void>(sp::CheckLosslessInvariant(threeKeys, twoCosts, threeSah, {}, {}, cfg)); });
    CHECK(threw);
    threw = Throws([&] { static_cast<void>(sp::CheckLosslessInvariant(threeKeys, threeCosts, twoSah, {}, {}, cfg)); });
    CHECK(threw);

    const std::vector<std::uint32_t> noMembers;
    CHECK(sp::VoteOverMembers(nn::PoseKey{}, threeKeys, std::vector<std::uint16_t>(3, 0), noMembers, 3u) ==
          nn::kNoPlane);
}

// -----------------------------------------------------------------------------
// (9) Phase 1 fallback. Anchors (order 0..3 = identity, k = 3), winner-only cost vectors
// (cost 1.0, sah 1.0: the winner serves itself, no other plane does):
//   0 A  (2D point (0, 0),     winner Q = 5)  seed of K;
//   1 B1 ((0.8, 0.8),          winner P = 4);
//   2 B2 ((0.4, 0.3),          winner P = 4);
//   3 X  ((1, 0),              winner Q = 5), exempt.
// Squared distances: A-B2 0.25 < B2-B1 0.41 < B2-X 0.45; A-X 1.00 < A-B1 1.28;
// X-B1 0.68, X-B2 0.45 < 1.00 = X-A.
// Full set: A's top 3 = {A, B2, X} -> Q x2 -> served. X's top 3 = {X, B2, B1} -> P x2
// -> X unserved (exempt). B1 and B2 are served by the full set.
// Pass 1: B1 sees {A}: plane Q, not served, added. B2 sees {A, B1}: nearest voter A
// (tie 1-1, first voter A) -> Q, not served, added. X is exempt and skipped.
// Pass 2 adds nothing, but A (kept) is outvoted by {A, B1, B2}: P x2 -> fallback adds
// order[3] = X. Then A sees {A, B2, X} -> Q, B1 sees {B2, B1, X} -> P, B2 sees
// {B2, A, B1} -> P: every kept non-exempt anchor is served, and no drop is accepted.
// -----------------------------------------------------------------------------
void TestFallbackPathK3() {
    constexpr std::uint16_t kQ = 5;
    constexpr std::uint16_t kP = 4;
    const auto winnerOnly = [](std::uint16_t plane) {
        CostVec c;
        c.fill(kInf);
        c[plane] = 1.0f;
        return c;
    };

    Anchors a;
    a.keys = { Point(0.0f, 0.0f, 0.0f, 0.0f), Point(0.8f, 0.8f, 0.0f, 0.0f), Point(0.4f, 0.3f, 0.0f, 0.0f),
               Point(1.0f, 0.0f, 0.0f, 0.0f) };
    a.costs = { winnerOnly(kQ), winnerOnly(kP), winnerOnly(kP), winnerOnly(kQ) };
    a.sah = { 1.0f, 1.0f, 1.0f, 1.0f };

    sp::CondenseConfig cfg;
    cfg.k = 3;
    cfg.orderSeed = 0;

    // Before the fallback (K = {A, B1, B2}) A is outvoted, so the invariant fails there.
    const std::vector<std::uint32_t> beforeFallback{ 0, 1, 2 };
    const std::vector<std::uint32_t> exemptX{ 3 };
    CHECK(!sp::CheckLosslessInvariant(a.keys, a.costs, a.sah, beforeFallback, exemptX, cfg));

    const sp::CondenseResult lib = Condense(a, cfg);
    const Reference ref = BruteCondense(a, cfg);
    CHECK(lib.kept == ref.kept);
    CHECK(lib.unremovable == ref.unremovable);
    CHECK(lib.unserved == ref.unserved);
    CHECK(lib.passes == ref.passes);

    CHECK(lib.unserved == exemptX);
    CHECK(Contains(lib.kept, 3));  // the fallback-added anchor survives phase 2
    CHECK(lib.kept == (std::vector<std::uint32_t>{ 0, 1, 2, 3 }));
    CHECK(sp::CheckLosslessInvariant(a.keys, a.costs, a.sah, lib.kept, lib.unserved, cfg));
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestEmptyAndSizeMismatch();
    TestFlatRuleServes();
    TestFallbackPathK3();
    TestVoteOverMembersMatchesGate();
    TestVoteNoAlloc();
    TestInvariantAcrossOrdersAndK();
    TestMatchesBruteForceReference();
    TestUnremovableCovered();
    TestSameSeedDeterministic();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
