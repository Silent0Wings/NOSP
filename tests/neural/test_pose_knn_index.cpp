// Tests for nosp::neural::PoseKnnIndex and MakePoseKey (plan
// plan_knn_confidence_gate.md, idea 29, shared kNN contract section 4.2).
// Self-contained harness.

#include "nosp/neural/PoseKnnIndex.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <random>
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

/// Deterministic pseudo-random keys with components in [-1, 1].
std::vector<PoseKey> MakeRandomKeys(std::size_t n, std::uint32_t seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> dist(-1.0f, 1.0f);
    std::vector<PoseKey> keys(n);
    for (PoseKey& key : keys) {
        for (float& c : key.x) {
            c = dist(rng);
        }
    }
    return keys;
}

/// Same arithmetic as PoseKnnIndex::Query, written independently for the reference.
float RefDist2(const PoseKey& a, const PoseKey& b) {
    const float d0 = a.x[0] - b.x[0];
    const float d1 = a.x[1] - b.x[1];
    const float d2 = a.x[2] - b.x[2];
    const float d3 = a.x[3] - b.x[3];
    return d0 * d0 + d1 * d1 + d2 * d2 + d3 * d3;
}

/// Reference answer: full sort by (dist2, id), truncated to k.
std::vector<KnnHit> NaiveTopK(const std::vector<PoseKey>& keys, const PoseKey& q, std::size_t k) {
    std::vector<KnnHit> all;
    all.reserve(keys.size());
    for (std::size_t i = 0; i < keys.size(); ++i) {
        all.push_back(KnnHit{ static_cast<std::uint32_t>(i), RefDist2(q, keys[i]) });
    }
    std::sort(all.begin(), all.end(), [](const KnnHit& a, const KnnHit& b) {
        return a.dist2 < b.dist2 || (a.dist2 == b.dist2 && a.id < b.id);
    });
    all.resize(std::min(k, all.size()));
    return all;
}

// -----------------------------------------------------------------------------
// Parity: brute-force top-k matches a naive full sort on ~500 pseudo-random keys.
// -----------------------------------------------------------------------------
void TestParityWithNaiveSort() {
    const std::vector<PoseKey> keys = MakeRandomKeys(500, 20260516u);
    const PoseKnnIndex index(keys);
    CHECK(index.Size() == 500u);

    std::mt19937 queryRng(7u);
    std::uniform_real_distribution<float> dist(-1.0f, 1.0f);
    for (const std::uint32_t k : { 1u, 3u, 5u, 8u }) {
        for (int qi = 0; qi < 50; ++qi) {
            PoseKey q{};
            for (float& c : q.x) {
                c = dist(queryRng);
            }
            std::array<KnnHit, 8> out{};
            const std::uint32_t hits = index.Query(q, k, out);
            const std::vector<KnnHit> ref = NaiveTopK(keys, q, k);
            CHECK(hits == ref.size());
            for (std::size_t j = 0; j < ref.size() && j < out.size(); ++j) {
                CHECK(out[j].id == ref[j].id);
                CHECK_NEAR(out[j].dist2, ref[j].dist2, 1e-5);
            }
        }
    }
}

// -----------------------------------------------------------------------------
// Ties: equal distances are ordered by ascending id, across and within groups.
// -----------------------------------------------------------------------------
void TestTieOrderById() {
    const PoseKey dup{ { 0.5f, 0.5f, 0.5f, 0.5f } };     // squared norm 1.0 from the origin
    const PoseKey far{ { -1.0f, -1.0f, -1.0f, -1.0f } };  // squared norm 4.0 from the origin
    std::vector<PoseKey> keys(10, far);
    keys[7] = dup;
    keys[2] = dup;
    keys[9] = dup;
    const PoseKnnIndex index(keys);

    // Query at the duplicate key: three exact zeros, ordered by id.
    {
        std::array<KnnHit, 3> out{};
        CHECK(index.Query(dup, 3, out) == 3u);
        CHECK(out[0].id == 2u && out[1].id == 7u && out[2].id == 9u);
        CHECK(out[0].dist2 == 0.0f && out[1].dist2 == 0.0f && out[2].dist2 == 0.0f);
    }
    // k = 2 keeps the two lowest ids of the tied group.
    {
        std::array<KnnHit, 2> out{};
        CHECK(index.Query(dup, 2, out) == 2u);
        CHECK(out[0].id == 2u && out[1].id == 7u);
    }
    // Query at the origin: the dup group (dist2 1.0) precedes the far group (dist2 4.0),
    // and the far keys tie among themselves, so the lowest far ids (0, 1) come next.
    {
        std::array<KnnHit, 5> out{};
        CHECK(index.Query(PoseKey{}, 5, out) == 5u);
        CHECK(out[0].id == 2u && out[1].id == 7u && out[2].id == 9u);
        CHECK(out[3].id == 0u && out[4].id == 1u);
        CHECK(out[0].dist2 == 1.0f && out[3].dist2 == 4.0f);
    }
}

// -----------------------------------------------------------------------------
// Fewer keys than k: the surplus slots hold { kNoHit, +inf }; the return value is
// the real hit count. Also covers an out span smaller than k and an empty index.
// -----------------------------------------------------------------------------
void TestFewerKeysThanK() {
    const std::vector<PoseKey> keys{ PoseKey{ { 0.0f, 0.0f, 0.0f, 0.0f } },
                                     PoseKey{ { 1.0f, 0.0f, 0.0f, 0.0f } } };
    const PoseKnnIndex index(keys);
    {
        std::array<KnnHit, 5> out{};
        CHECK(index.Query(PoseKey{}, 5, out) == 2u);
        CHECK(out[0].id == 0u && out[0].dist2 == 0.0f);
        CHECK(out[1].id == 1u && out[1].dist2 == 1.0f);
        for (std::size_t j = 2; j < out.size(); ++j) {
            CHECK(out[j].id == kNoHit);
            CHECK(std::isinf(out[j].dist2) && out[j].dist2 > 0.0f);
        }
    }
    {
        // Span smaller than k: only out.size() slots are written.
        std::array<KnnHit, 1> out{};
        CHECK(index.Query(PoseKey{}, 5, out) == 1u);
        CHECK(out[0].id == 0u && out[0].dist2 == 0.0f);
    }
    {
        // Empty index: no hits, every requested slot is a sentinel.
        const PoseKnnIndex empty;
        std::array<KnnHit, 3> out{};
        CHECK(empty.Query(PoseKey{}, 3, out) == 0u);
        for (const KnnHit& h : out) {
            CHECK(h.id == kNoHit);
            CHECK(std::isinf(h.dist2) && h.dist2 > 0.0f);
        }
    }
}

// -----------------------------------------------------------------------------
// k == 0 returns 0 and leaves the caller's buffer untouched.
// -----------------------------------------------------------------------------
void TestKZero() {
    const PoseKnnIndex index(MakeRandomKeys(20, 3u));
    std::array<KnnHit, 3> out{};
    out[0] = KnnHit{ 42u, 3.0f };
    CHECK(index.Query(PoseKey{}, 0, out) == 0u);
    CHECK(out[0].id == 42u && out[0].dist2 == 3.0f);
}

// -----------------------------------------------------------------------------
// MakePoseKey: hand-computed direction and log radius; unit direction; scene radius
// fallback for sceneRadius <= 0.
// -----------------------------------------------------------------------------
void TestMakePoseKeyHandCase() {
    // Camera (3, 4, 0) around the origin: r = 5, u = (0.6, 0.8, 0), log(r / R) = log(0.5).
    const PoseKey key = MakePoseKey(Vector3{ 3.0f, 4.0f, 0.0f }, Vector3{ 0.0f, 0.0f, 0.0f }, 10.0f);
    CHECK_NEAR(key.x[0], 0.6, 1e-6);
    CHECK_NEAR(key.x[1], 0.8, 1e-6);
    CHECK_NEAR(key.x[2], 0.0, 1e-6);
    CHECK_NEAR(key.x[3], std::log(0.5), 1e-6);
    CHECK_NEAR(std::sqrt(key.x[0] * key.x[0] + key.x[1] * key.x[1] + key.x[2] * key.x[2]), 1.0, 1e-6);

    // sceneRadius <= 0 is treated as 1, so the radius term is log(5).
    CHECK_NEAR(MakePoseKey(Vector3{ 3.0f, 4.0f, 0.0f }, Vector3{}, 0.0f).x[3], std::log(5.0), 1e-5);
    CHECK_NEAR(MakePoseKey(Vector3{ 3.0f, 4.0f, 0.0f }, Vector3{}, -2.0f).x[3], std::log(5.0), 1e-5);
}

// -----------------------------------------------------------------------------
// MakePoseKey degenerate cases: camera at the center and non-finite positions map
// to the direction (0, 0, 1); the radius term uses the 1e-12 floor.
// -----------------------------------------------------------------------------
void TestMakePoseKeyDegenerate() {
    const PoseKey atCenter = MakePoseKey(Vector3{ 1.0f, 2.0f, 3.0f }, Vector3{ 1.0f, 2.0f, 3.0f }, 2.0f);
    CHECK(atCenter.x[0] == 0.0f && atCenter.x[1] == 0.0f && atCenter.x[2] == 1.0f);
    CHECK_NEAR(atCenter.x[3], std::log(1e-12 / 2.0), 1e-3);

    const float nan = std::numeric_limits<float>::quiet_NaN();
    const PoseKey nanPos = MakePoseKey(Vector3{ nan, 0.0f, 0.0f }, Vector3{}, 1.0f);
    CHECK(nanPos.x[0] == 0.0f && nanPos.x[1] == 0.0f && nanPos.x[2] == 1.0f);
    CHECK(std::isfinite(nanPos.x[3]));
}

// -----------------------------------------------------------------------------
// Repeated queries on the same index give identical results.
// -----------------------------------------------------------------------------
void TestRepeatedQueriesIdentical() {
    const PoseKnnIndex index(MakeRandomKeys(500, 11u));
    const PoseKey q{ { 0.1f, -0.2f, 0.3f, 0.05f } };
    std::array<KnnHit, 8> first{};
    const std::uint32_t firstHits = index.Query(q, 8, first);
    for (int rep = 0; rep < 3; ++rep) {
        std::array<KnnHit, 8> again{};
        CHECK(index.Query(q, 8, again) == firstHits);
        for (std::size_t j = 0; j < first.size(); ++j) {
            CHECK(again[j].id == first[j].id);
            CHECK(again[j].dist2 == first[j].dist2);
        }
    }
}

// -----------------------------------------------------------------------------
// Query performs no heap allocation in steady state.
// -----------------------------------------------------------------------------
void TestQueryNoAlloc() {
    const PoseKnnIndex index(MakeRandomKeys(500, 99u));
    const PoseKey q{ { 0.1f, -0.2f, 0.3f, 0.0f } };
    std::array<KnnHit, 8> out{};
    (void)index.Query(q, 8, out);  // warm up

    NOSP_EXPECT_NO_ALLOC({
        for (int i = 0; i < 100; ++i) {
            (void)index.Query(q, 8, out);
        }
    });
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestParityWithNaiveSort();
    TestTieOrderById();
    TestFewerKeysThanK();
    TestKZero();
    TestMakePoseKeyHandCase();
    TestMakePoseKeyDegenerate();
    TestRepeatedQueriesIdentical();
    TestQueryNoAlloc();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
