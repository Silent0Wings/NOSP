// Tests for nosp::neural::KnnConfidenceGate (plan plane_knn_confidence_gate, Stage 3
// Item 1; idea 29 knn-confidence-gate). Self-contained harness.

#include "nosp/neural/KnnConfidenceGate.hpp"

#include "../NoAllocTestHarness.hpp"

#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <initializer_list>
#include <limits>
#include <optional>
#include <random>
#include <span>
#include <stdexcept>
#include <thread>
#include <utility>
#include <vector>

using namespace nosp;
using namespace nosp::neural;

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

#define CHECK_NEAR(a, b, tol)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        const double _va = (a), _vb = (b);                                           \
        if (std::abs(_va - _vb) > (tol)) {                                           \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s (=%g) !~ %s (=%g)\n",               \
                         __FILE__, __LINE__, #a, _va, #b, _vb);                      \
        }                                                                            \
    } while (0)

constexpr float kInf = std::numeric_limits<float>::infinity();
using CostVec = std::array<float, kKnnGateCandidates>;

/// Cost vector with +inf everywhere except the listed (plane, cost) entries.
CostVec Costs(std::initializer_list<std::pair<std::uint16_t, float>> entries) {
    CostVec c;
    c.fill(kInf);
    for (const auto& [plane, cost] : entries) {
        c[plane] = cost;
    }
    return c;
}

PoseKey Line(float x) {
    PoseKey key;
    key.x[0] = x;
    return key;
}

KnnGateThresholds Open(std::uint32_t k) {
    KnnGateThresholds t;
    t.k = k;
    return t;
}

struct Fixture {
    std::vector<PoseKey> keys;
    std::vector<CostVec> costs;
    std::vector<float> sah;
};

/// Four keys on the x axis (x = 0, 1, 2, 3) with hand-made cost vectors, sah = 20:
///   key0: {5: 10, 7: 12}          winner 5, rho(5) = 1.0, rho(7) = 0.8
///   key1: {5: 18, 7: 11, 9: 15}   winner 7, rho(5) = 2/9, rho(7) = 1.0
///   key2: {5: 14, 9: 16}          winner 5, rho(5) = 1.0, rho(7) = -inf
///   key3: {5: 15}                 winner 5
Fixture LineFourKeys() {
    Fixture f;
    for (const float x : { 0.0f, 1.0f, 2.0f, 3.0f }) {
        f.keys.push_back(Line(x));
    }
    f.costs.push_back(Costs({ { 5, 10.0f }, { 7, 12.0f } }));
    f.costs.push_back(Costs({ { 5, 18.0f }, { 7, 11.0f }, { 9, 15.0f } }));
    f.costs.push_back(Costs({ { 5, 14.0f }, { 9, 16.0f } }));
    f.costs.push_back(Costs({ { 5, 15.0f } }));
    f.sah.assign(4, 20.0f);
    return f;
}

/// One key per winner on the x axis; key i sits at x = i. A kNoPlane entry has no
/// finite cost. Each finite cost is the only entry of its vector (sah = cost, so
/// every vote plane is flat and passes).
Fixture WinnerLine(const std::vector<std::uint16_t>& winners) {
    Fixture f;
    for (std::size_t i = 0; i < winners.size(); ++i) {
        f.keys.push_back(Line(static_cast<float>(i)));
        CostVec c;
        c.fill(kInf);
        if (winners[i] != kNoPlane) {
            c[winners[i]] = 1.0f;
        }
        f.costs.push_back(c);
        f.sah.push_back(1.0f);
    }
    return f;
}

struct RandomFixture {
    std::vector<PoseKey> keys;
    std::vector<CostVec> costs;
    std::vector<float> sah;
};

RandomFixture MakeRandomFixture(std::uint32_t seed, std::size_t n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(-1.0f, 1.0f);
    std::uniform_real_distribution<float> cost(1.0f, 2.0f);
    std::uniform_real_distribution<float> sahDist(1.5f, 3.0f);
    std::uniform_int_distribution<std::uint32_t> plane(0, kKnnGateCandidates - 1);
    RandomFixture f;
    for (std::size_t i = 0; i < n; ++i) {
        PoseKey key;
        for (float& x : key.x) {
            x = pos(rng);
        }
        f.keys.push_back(key);
        CostVec c;
        c.fill(kInf);
        for (int j = 0; j < 3; ++j) {
            c[plane(rng)] = cost(rng);
        }
        f.costs.push_back(c);
        f.sah.push_back(sahDist(rng));
    }
    return f;
}

std::vector<PoseKey> MakeQueries(std::uint32_t seed, std::size_t n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(-1.0f, 1.0f);
    std::vector<PoseKey> out;
    out.reserve(n);
    for (std::size_t i = 0; i < n; ++i) {
        PoseKey key;
        for (float& x : key.x) {
            x = pos(rng);
        }
        out.push_back(key);
    }
    return out;
}

/// Held plane for the path tests: a mix of vote-driven (G1) and held (G2) queries.
std::optional<std::uint16_t> HeldFor(std::size_t i) {
    if (i % 3 == 0) {
        return std::nullopt;
    }
    return static_cast<std::uint16_t>(i % kKnnGateCandidates);
}

bool SameDecision(const KnnGateDecision& a, const KnnGateDecision& b) {
    return a.accept == b.accept && a.plane == b.plane &&
           std::bit_cast<std::uint32_t>(a.sAgree) == std::bit_cast<std::uint32_t>(b.sAgree) &&
           std::bit_cast<std::uint32_t>(a.sMargin) == std::bit_cast<std::uint32_t>(b.sMargin) &&
           std::bit_cast<std::uint32_t>(a.sDist) == std::bit_cast<std::uint32_t>(b.sDist);
}

std::size_t CountAccepted(const std::vector<KnnGateDecision>& ds, const KnnGateThresholds& t) {
    std::size_t n = 0;
    for (const KnnGateDecision& d : ds) {
        if (KnnConfidenceGate::Accepts(d, t)) {
            ++n;
        }
    }
    return n;
}

// -----------------------------------------------------------------------------
// (a) s_agree equals a hand-computed rho on the four-key fixture (k = 3).
// Query x = 0.4: hits key0 (d2 0.16), key1 (0.36), key2 (2.56). Votes: plane 5 x2,
// plane 7 x1, so proposed = 5 and margin = (2 - 1) / 3. s_agree = min(1.0, 2/9, 1.0)
// = 2/9. s_dist = 1.6 / medianKth 2.5 = 0.64.
// -----------------------------------------------------------------------------
void TestSAgreeHandComputed() {
    const Fixture f = LineFourKeys();
    const PoseKnnIndex index(f.keys);
    const KnnConfidenceGate gate(index, f.costs, f.sah, Open(3));
    std::array<KnnHit, kKnnGateMaxK> scratch{};

    // EffectiveRetention on key1 for plane 5: headroom 9, rho = (20 - 18) / 9 = 2/9.
    CHECK_NEAR(EffectiveRetention(f.costs[1], 20.0f, 5, 0.005f, 0.97f), 2.0 / 9.0, 1e-6);

    const KnnGateDecision d = gate.Decide(Line(0.4f), std::nullopt, scratch);
    CHECK(d.plane == 5);
    CHECK_NEAR(d.sAgree, 2.0 / 9.0, 1e-6);
    CHECK_NEAR(d.sMargin, 1.0 / 3.0, 1e-6);
    CHECK_NEAR(d.sDist, 0.64, 1e-5);
    CHECK(d.accept);

    // Thresholds judged against the same signals.
    KnnGateThresholds t = Open(3);
    t.agreeMin = 0.2f;
    CHECK(KnnConfidenceGate::Accepts(d, t));
    t.agreeMin = 0.25f;
    CHECK(!KnnConfidenceGate::Accepts(d, t));
    t = Open(3);
    t.marginMin = 0.5f;
    CHECK(!KnnConfidenceGate::Accepts(d, t));
    t = Open(3);
    t.distMax = 0.5f;
    CHECK(!KnnConfidenceGate::Accepts(d, t));
    t.distMax = 0.7f;
    CHECK(KnnConfidenceGate::Accepts(d, t));
}

// -----------------------------------------------------------------------------
// (d) The held plane (G2) replaces the vote for s_agree; s_margin stays the vote margin.
// Held 7: rho per key = 0.8, 1.0, -inf (key2 rejects plane 7), so s_agree = -inf.
// Held 5 gives the same s_agree as the vote.
// -----------------------------------------------------------------------------
void TestHeldPlanePath() {
    const Fixture f = LineFourKeys();
    const PoseKnnIndex index(f.keys);
    const KnnConfidenceGate gate(index, f.costs, f.sah, Open(3));
    std::array<KnnHit, kKnnGateMaxK> scratch{};

    const KnnGateDecision held7 = gate.Decide(Line(0.4f), std::uint16_t{ 7 }, scratch);
    CHECK(held7.plane == 7);
    CHECK(std::isinf(held7.sAgree) && held7.sAgree < 0.0f);
    CHECK_NEAR(held7.sMargin, 1.0 / 3.0, 1e-6);  // vote margin, unaffected by the held plane
    KnnGateThresholds t = Open(3);
    t.agreeMin = 0.0f;
    CHECK(!KnnConfidenceGate::Accepts(held7, t));

    const KnnGateDecision held5 = gate.Decide(Line(0.4f), std::uint16_t{ 5 }, scratch);
    CHECK(held5.plane == 5);
    CHECK_NEAR(held5.sAgree, 2.0 / 9.0, 1e-6);
    CHECK_NEAR(held5.sDist, 0.64, 1e-5);
}

// -----------------------------------------------------------------------------
// (b) Flat rule. Optimum 99.6, sah 100: headroom 0.4 % < 0.5 %, so the neighbour is
// flat and a plane passes iff cost <= 99.6 * (1 + 0.005) = 100.098.
// -----------------------------------------------------------------------------
void TestFlatRule() {
    const CostVec flat = Costs({ { 10, 99.6f }, { 11, 100.0f }, { 12, 100.2f } });
    CHECK(EffectiveRetention(flat, 100.0f, 10, 0.005f, 0.97f) == 1.0f);
    CHECK(EffectiveRetention(flat, 100.0f, 11, 0.005f, 0.97f) == 1.0f);
    CHECK(EffectiveRetention(flat, 100.0f, 12, 0.005f, 0.97f) == 0.0f);
    CHECK(EffectiveRetention(flat, 100.0f, 20, 0.005f, 0.97f) == 0.0f);  // no entry: rejected

    // Non-flat (headroom 1 %): rho = (100 - cost) / 1.
    const CostVec nonFlat = Costs({ { 3, 99.0f }, { 4, 99.5f } });
    CHECK_NEAR(EffectiveRetention(nonFlat, 100.0f, 4, 0.005f, 0.97f), 0.5, 1e-6);
    CHECK_NEAR(EffectiveRetention(nonFlat, 100.0f, 3, 0.005f, 0.97f), 1.0, 1e-6);
    const float rejected = EffectiveRetention(nonFlat, 100.0f, 9, 0.005f, 0.97f);
    CHECK(std::isinf(rejected) && rejected < 0.0f);

    // Through the gate: one key, k = 1. A flat neighbour contributes 1 for the
    // within-tolerance plane 11 and 0 for plane 12.
    const PoseKnnIndex index(std::vector<PoseKey>{ Line(0.0f) });
    const std::vector<CostVec> costs{ flat };
    const std::vector<float> sah{ 100.0f };
    const KnnConfidenceGate gate(index, costs, sah, Open(1));
    std::array<KnnHit, 1> scratch{};
    const KnnGateDecision d11 = gate.Decide(Line(0.0f), std::uint16_t{ 11 }, scratch);
    const KnnGateDecision d12 = gate.Decide(Line(0.0f), std::uint16_t{ 12 }, scratch);
    CHECK(d11.sAgree == 1.0f);
    CHECK(d12.sAgree == 0.0f);
    KnnGateThresholds t = Open(1);
    t.agreeMin = 0.5f;
    CHECK(KnnConfidenceGate::Accepts(d11, t));
    CHECK(!KnnConfidenceGate::Accepts(d12, t));
    // Vote path: the winner is plane 10 (lowest finite cost), flat and passing.
    const KnnGateDecision vote = gate.Decide(Line(0.0f), std::nullopt, scratch);
    CHECK(vote.plane == 10);
    CHECK(vote.sAgree == 1.0f);
    CHECK_NEAR(vote.sDist, 0.0, 1e-9);
}

// -----------------------------------------------------------------------------
// (c) Vote, margin and tie rule. Winners are set by single-entry cost vectors.
// -----------------------------------------------------------------------------
void CheckVote(const std::vector<std::uint16_t>& winners, float x, std::uint32_t k,
               std::uint16_t plane, float margin) {
    const Fixture f = WinnerLine(winners);
    const PoseKnnIndex index(f.keys);
    const KnnConfidenceGate gate(index, f.costs, f.sah, Open(k));
    std::array<KnnHit, kKnnGateMaxK> scratch{};
    const KnnGateDecision d = gate.Decide(Line(x), std::nullopt, scratch);
    CHECK(d.plane == plane);
    CHECK_NEAR(d.sMargin, margin, 1e-6);
}

void TestVoteMarginTie() {
    const std::vector<std::uint16_t> w{ 9, 4, 4, 9, 9 };
    // Tie 1-1 at k = 2: the plane whose first voter is nearest wins (plane 9, key0).
    CheckVote(w, 0.0f, 2, 9, 0.0f);
    // Same tie with the nearest voter on plane 4 (key1 is nearest to x = 1).
    CheckVote(w, 1.0f, 2, 4, 0.0f);
    // Majority beats nearness: hits key0 (9), key1 (4), key2 (4) -> plane 4, margin 1/3.
    CheckVote(w, 0.0f, 3, 4, 1.0f / 3.0f);
    // Query x = 3: hits key3 (9), key2 (4), key4 (9) -> plane 9, margin 1/3.
    CheckVote(w, 3.0f, 3, 9, 1.0f / 3.0f);
    // Query x = 1: hits key1 (4), key0 and key2 tie on distance (id order) -> plane 4 x2.
    CheckVote(w, 1.0f, 3, 4, 1.0f / 3.0f);
    // k = 1: a single vote, margin 1.
    CheckVote(w, 1.0f, 1, 4, 1.0f);
    // kNoPlane voters are skipped: hits key0 (9) and key1 (none) -> plane 9, margin 1/2.
    CheckVote({ 9, kNoPlane, 4 }, 0.0f, 2, 9, 0.5f);
    // No voter at all: plane kNoPlane, margin 0, and the decision rejects.
    const Fixture none = WinnerLine({ kNoPlane, kNoPlane });
    const PoseKnnIndex index(none.keys);
    const KnnConfidenceGate gate(index, none.costs, none.sah, Open(2));
    std::array<KnnHit, kKnnGateMaxK> scratch{};
    const KnnGateDecision d = gate.Decide(Line(0.0f), std::nullopt, scratch);
    CHECK(d.plane == kNoPlane);
    CHECK(d.sMargin == 0.0f);
    CHECK(!d.accept);
}

// -----------------------------------------------------------------------------
// Reject paths: a scratch buffer smaller than k rejects with default signals.
// -----------------------------------------------------------------------------
void TestRejectPaths() {
    const Fixture f = LineFourKeys();
    const PoseKnnIndex index(f.keys);
    const KnnConfidenceGate gate(index, f.costs, f.sah, Open(3));
    std::array<KnnHit, 2> small{};
    const KnnGateDecision d = gate.Decide(Line(0.4f), std::nullopt, small);
    CHECK(!d.accept);
    CHECK(d.plane == kNoPlane);
    CHECK(!KnnConfidenceGate::Accepts(d, Open(3)));
}

// -----------------------------------------------------------------------------
// CostVectorWinner: argmin, ties to the lowest index, NaN and +inf never win.
// -----------------------------------------------------------------------------
void TestCostVectorWinner() {
    CostVec none;
    none.fill(kInf);
    CHECK(CostVectorWinner(none) == kNoPlane);

    const CostVec nanEntry = Costs({ { 0, std::numeric_limits<float>::quiet_NaN() }, { 3, 4.0f }, { 7, 2.0f } });
    CHECK(CostVectorWinner(nanEntry) == 7);

    const CostVec tie = Costs({ { 40, 5.0f }, { 10, 5.0f } });
    CHECK(CostVectorWinner(tie) == 10);
}

// -----------------------------------------------------------------------------
// (i) medianKth on the four-key line with k = 3. Leave-one-out 3rd-neighbour
// distances are 3, 2, 2, 3, so the median is (2 + 3) / 2 = 2.5. Also: the fallback
// to 1.0 when n <= k, and k clamping. Winners follow the fixture comments.
// -----------------------------------------------------------------------------
void TestMedianKthAndWinners() {
    const Fixture f = LineFourKeys();
    const PoseKnnIndex index(f.keys);
    const KnnConfidenceGate gate(index, f.costs, f.sah, Open(3));
    CHECK_NEAR(gate.MedianKthDistance(), 2.5, 1e-6);
    CHECK(gate.Winner(0) == 5);
    CHECK(gate.Winner(1) == 7);
    CHECK(gate.Winner(2) == 5);
    CHECK(gate.Winner(3) == 5);

    // n = 4 <= k = 8: no k-th neighbour exists, so the fallback 1.0 applies.
    const KnnConfidenceGate wide(index, f.costs, f.sah, Open(8));
    CHECK_NEAR(wide.MedianKthDistance(), 1.0, 1e-6);

    // k is clamped to [1, kKnnGateMaxK] and the clamped value is reported.
    const KnnConfidenceGate low(index, f.costs, f.sah, Open(0));
    CHECK(low.Thresholds().k == 1u);
    const KnnConfidenceGate high(index, f.costs, f.sah, Open(50));
    CHECK(high.Thresholds().k == kKnnGateMaxK);
}

// -----------------------------------------------------------------------------
// (h) The constructor throws std::invalid_argument on a size mismatch.
// -----------------------------------------------------------------------------
void TestConstructorSizeMismatch() {
    const Fixture f = LineFourKeys();
    const PoseKnnIndex index(f.keys);

    const std::vector<CostVec> fewerCosts(3, f.costs[0]);
    bool threw = false;
    try {
        static_cast<void>(KnnConfidenceGate(index, fewerCosts, f.sah, Open(3)));
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);

    const std::vector<float> fewerSah(3, 20.0f);
    threw = false;
    try {
        static_cast<void>(KnnConfidenceGate(index, f.costs, fewerSah, Open(3)));
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);
}

// -----------------------------------------------------------------------------
// (e) Monotone thresholds on a ~300-key random fixture. Decisions are computed once
// with open thresholds; raising agreeMin or marginMin, or lowering distMax, must
// never increase the number of accepted queries.
// -----------------------------------------------------------------------------
void TestMonotoneThresholds() {
    const RandomFixture f = MakeRandomFixture(777u, 300);
    const PoseKnnIndex index(f.keys);
    const KnnConfidenceGate gate(index, f.costs, f.sah, Open(5));
    const std::vector<PoseKey> queries = MakeQueries(991u, 200);
    std::array<KnnHit, kKnnGateMaxK> scratch{};
    std::vector<KnnGateDecision> ds;
    ds.reserve(queries.size());
    for (const PoseKey& q : queries) {
        ds.push_back(gate.Decide(q, std::nullopt, scratch));
    }

    const std::size_t total = CountAccepted(ds, Open(5));
    CHECK(total == queries.size());  // open thresholds accept every decision with a plane

    const float agreeVals[] = { -kInf, 0.0f, 0.2f, 0.4f, 0.6f, 0.8f, 0.95f };
    std::size_t prev = total;
    for (const float a : agreeVals) {
        KnnGateThresholds t = Open(5);
        t.agreeMin = a;
        const std::size_t c = CountAccepted(ds, t);
        CHECK(c <= prev);
        prev = c;
    }
    KnnGateThresholds mid = Open(5);
    mid.agreeMin = 0.4f;
    CHECK(CountAccepted(ds, mid) < total);  // the signal is not vacuous on this fixture

    const float marginVals[] = { -kInf, 0.0f, 0.2f, 0.4f, 0.6f, 0.8f };
    prev = total;
    for (const float m : marginVals) {
        KnnGateThresholds t = Open(5);
        t.marginMin = m;
        const std::size_t c = CountAccepted(ds, t);
        CHECK(c <= prev);
        prev = c;
    }

    const float distVals[] = { kInf, 2.0f, 1.5f, 1.0f, 0.7f, 0.5f };
    prev = total;
    for (const float dmax : distVals) {
        KnnGateThresholds t = Open(5);
        t.distMax = dmax;
        const std::size_t c = CountAccepted(ds, t);
        CHECK(c <= prev);
        prev = c;
    }

    // A stricter triple accepts a subset of what a looser triple accepts.
    KnnGateThresholds loose = Open(5);
    loose.agreeMin = 0.2f;
    loose.marginMin = 0.2f;
    loose.distMax = 1.5f;
    KnnGateThresholds tight = loose;
    tight.agreeMin = 0.6f;
    tight.marginMin = 0.4f;
    tight.distMax = 1.0f;
    CHECK(CountAccepted(ds, tight) <= CountAccepted(ds, loose));
}

// -----------------------------------------------------------------------------
// (f) Decide performs no heap allocation. Output and scratch are allocated up front.
// -----------------------------------------------------------------------------
void TestDecideNoAlloc() {
    const RandomFixture f = MakeRandomFixture(777u, 300);
    const PoseKnnIndex index(f.keys);
    const KnnConfidenceGate gate(index, f.costs, f.sah, Open(5));
    const std::vector<PoseKey> queries = MakeQueries(991u, 200);
    std::array<KnnHit, kKnnGateMaxK> scratch{};
    std::vector<KnnGateDecision> out(queries.size());

    NOSP_EXPECT_NO_ALLOC({
        for (std::size_t i = 0; i < queries.size(); ++i) {
            out[i] = gate.Decide(queries[i], HeldFor(i), scratch);
        }
    });
    CHECK(out.size() == queries.size());
}

// -----------------------------------------------------------------------------
// (g) Determinism: four threads over disjoint query ranges reproduce the
// single-threaded pass bit for bit.
// -----------------------------------------------------------------------------
void TestThreadInvariance() {
    const RandomFixture f = MakeRandomFixture(777u, 300);
    const PoseKnnIndex index(f.keys);
    const KnnConfidenceGate gate(index, f.costs, f.sah, Open(5));
    const std::vector<PoseKey> queries = MakeQueries(991u, 200);
    const std::size_t n = queries.size();

    std::array<KnnHit, kKnnGateMaxK> serialScratch{};
    std::vector<KnnGateDecision> serial(n);
    for (std::size_t i = 0; i < n; ++i) {
        serial[i] = gate.Decide(queries[i], HeldFor(i), serialScratch);
    }

    constexpr std::size_t kThreads = 4;
    std::vector<std::array<KnnHit, kKnnGateMaxK>> scratches(kThreads);
    std::vector<KnnGateDecision> parallel(n);
    std::vector<std::thread> threads;
    threads.reserve(kThreads);
    for (std::size_t t = 0; t < kThreads; ++t) {
        const std::size_t begin = t * n / kThreads;
        const std::size_t end = (t + 1) * n / kThreads;
        threads.emplace_back([&, t, begin, end] {
            for (std::size_t i = begin; i < end; ++i) {
                parallel[i] = gate.Decide(queries[i], HeldFor(i), scratches[t]);
            }
        });
    }
    for (std::thread& th : threads) {
        th.join();
    }

    std::size_t mismatches = 0;
    for (std::size_t i = 0; i < n; ++i) {
        if (!SameDecision(serial[i], parallel[i])) {
            ++mismatches;
        }
    }
    CHECK(mismatches == 0);
}

// -----------------------------------------------------------------------------
// Edge (a): leave-one-out median with duplicate keys. Ids 0-3 share x = 0. For a
// duplicate, the k+1 = 3 hits are dups at distance 0; for id 3 self is outside them,
// so nothing is dropped and the 2nd remaining dup (distance 0) is the k-th. Spread
// keys at x = 1, 3, 7, 15, 31, 63 (ids 4-9) take their 2nd non-self distance:
// 1, 3, 6, 12, 24, 48. Sorted: 0,0,0,0,1,3,6,12,24,48, so the median is (1+3)/2 = 2.
// -----------------------------------------------------------------------------
void TestMedianKthDuplicateKeys() {
    Fixture f;
    for (const float x : { 0.0f, 0.0f, 0.0f, 0.0f, 1.0f, 3.0f, 7.0f, 15.0f, 31.0f, 63.0f }) {
        f.keys.push_back(Line(x));
        f.costs.push_back(Costs({}));
        f.sah.push_back(1.0f);
    }
    const PoseKnnIndex index(f.keys);
    const KnnConfidenceGate gate(index, f.costs, f.sah, Open(2));
    CHECK_NEAR(gate.MedianKthDistance(), 2.0, 1e-6);
}

// -----------------------------------------------------------------------------
// Edge (b): fewer real hits than k. Three keys at x = 0, 1, 2 with k = 5: n <= k, so
// medianKth falls back to 1.0. Query x = 0.4 gives 3 real hits; s_dist uses the last
// real hit (key2, distance 1.6) and the unused slots keep kNoHit / +inf.
// -----------------------------------------------------------------------------
void TestSDistFewerHitsThanK() {
    Fixture f;
    for (const float x : { 0.0f, 1.0f, 2.0f }) {
        f.keys.push_back(Line(x));
        f.costs.push_back(Costs({ { 5, 1.0f } }));
        f.sah.push_back(1.0f);
    }
    const PoseKnnIndex index(f.keys);
    const KnnConfidenceGate gate(index, f.costs, f.sah, Open(5));
    CHECK_NEAR(gate.MedianKthDistance(), 1.0, 1e-6);

    std::array<KnnHit, kKnnGateMaxK> scratch{};
    const KnnGateDecision d = gate.Decide(Line(0.4f), std::nullopt, scratch);
    CHECK(d.plane == 5);
    CHECK_NEAR(d.sDist, 1.6, 1e-5);       // sqrt(2.56) / 1.0, last real hit
    CHECK_NEAR(d.sMargin, 0.6, 1e-6);     // 3 votes out of k = 5
    CHECK(d.sAgree == 1.0f);              // flat, pass for every neighbour
    CHECK(d.accept);
    CHECK(scratch[3].id == kNoHit);       // slots beyond the real hits
    CHECK(std::isinf(scratch[3].dist2));
}

// -----------------------------------------------------------------------------
// Edge (c): held plane kNoPlane rejects with s_agree = -inf. A held plane outside the
// 153-plane family (200) counts as rejected: EffectiveRetention is -inf on every
// neighbour, so s_agree = -inf and the decision rejects under any threshold with
// agreeMin > -inf.
// -----------------------------------------------------------------------------
void TestHeldPlaneRejectPaths() {
    const Fixture f = LineFourKeys();
    const PoseKnnIndex index(f.keys);
    const KnnConfidenceGate gate(index, f.costs, f.sah, Open(3));
    std::array<KnnHit, kKnnGateMaxK> scratch{};

    const KnnGateDecision none = gate.Decide(Line(0.4f), std::uint16_t{ kNoPlane }, scratch);
    CHECK(none.plane == kNoPlane);
    CHECK(std::isinf(none.sAgree) && none.sAgree < 0.0f);
    CHECK(!none.accept);
    CHECK(!KnnConfidenceGate::Accepts(none, Open(3)));

    const float rejected = EffectiveRetention(f.costs[1], 20.0f, 200, 0.005f, 0.97f);
    CHECK(std::isinf(rejected) && rejected < 0.0f);

    const KnnGateDecision far = gate.Decide(Line(0.4f), std::uint16_t{ 200 }, scratch);
    CHECK(far.plane == 200);
    CHECK(std::isinf(far.sAgree) && far.sAgree < 0.0f);
    KnnGateThresholds t = Open(3);
    t.agreeMin = 0.0f;
    CHECK(!KnnConfidenceGate::Accepts(far, t));
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestMedianKthDuplicateKeys();
    TestSDistFewerHitsThanK();
    TestHeldPlaneRejectPaths();
    TestSAgreeHandComputed();
    TestHeldPlanePath();
    TestFlatRule();
    TestVoteMarginTie();
    TestRejectPaths();
    TestCostVectorWinner();
    TestMedianKthAndWinners();
    TestConstructorSizeMismatch();
    TestMonotoneThresholds();
    TestDecideNoAlloc();
    TestThreadInvariance();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
