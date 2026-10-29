// test_occ_cluster_buckets -- OccClusterBuckets (plan_occlusion_aware_near_far_split.md
// Stage 3 / Phase III, `occ-cluster-buckets`).
//
//   A  Build: 162 bins, every Order(b) is a permutation of the clusters, Depth(b)
//      ascending, two builds are bit-identical, BinOf(BinDirection(b)) == b.
//   B  Near(): count equals a brute-force count of clusters with key >= tau
//      (key = -(proj - eye.w)); the prefix IS that cluster set; monotone in d;
//      zero allocation in BinOf / Near / NearTriangleCount.
//   C  Fidelity on a synthetic scene whose answer is known: four 64-triangle
//      plates stacked along a bin direction, only the nearest plate owns pixels.
//      The exact cut keeps exactly that plate near (S = 3/4, P = 0); the cluster
//      prefix must reproduce it (dS = dP = 0, one cluster), with zero allocation.

#include "nosp/spatial/OccClusterBuckets.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

float Dot(Vector3 a, Vector3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
Vector3 Cross(Vector3 a, Vector3 b) { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
Vector3 Norm(Vector3 a) { const float l = std::sqrt(Dot(a, a)); return { a.x / l, a.y / l, a.z / l }; }

// A bin direction with all components well away from zero (generic Morton behaviour).
std::uint32_t GenericBin(const OccClusterBuckets& bk) {
    for (std::uint32_t b = 0; b < bk.BinCount(); ++b) {
        const Vector3 w = bk.BinDirection(b);
        if (std::fabs(w.x) > 0.2f && std::fabs(w.y) > 0.2f && std::fabs(w.z) > 0.2f) return b;
    }
    return 0;
}

// Four plates of 8 x 4 quads (64 triangles each), centred i * 100 along w,
// lying in the plane perpendicular to w.
std::vector<Triangle> MakePlates(Vector3 w) {
    const Vector3 u = Norm(Cross(w, Vector3{ 0.3f, 0.5f, 0.8f }));
    const Vector3 v = Cross(w, u);
    auto P = [&](float i, float a, float b) {
        return Vector3{ w.x * i * 100.0f + u.x * a + v.x * b, w.y * i * 100.0f + u.y * a + v.y * b,
                        w.z * i * 100.0f + u.z * a + v.z * b };
    };
    std::vector<Triangle> t;
    for (int i = 1; i <= 4; ++i) {
        for (int qa = 0; qa < 8; ++qa) {
            for (int qb = 0; qb < 4; ++qb) {
                const float a0 = qa * 0.1f, a1 = a0 + 0.1f, b0 = qb * 0.1f, b1 = b0 + 0.1f;
                t.push_back({ P(float(i), a0, b0), P(float(i), a1, b0), P(float(i), a1, b1) });
                t.push_back({ P(float(i), a0, b0), P(float(i), a1, b1), P(float(i), a0, b1) });
            }
        }
    }
    return t;
}

void TestBuildAndNear(const TriangleClusterSet& cs, const OccClusterBuckets& bk, Vector3 eye) {
    CHECK(bk.BinCount() == 162);
    const std::uint32_t nc = bk.ClusterCount();
    CHECK(nc == cs.Clusters().size());

    const OccClusterBuckets bk2 = OccClusterBuckets::Build(cs);
    for (std::uint32_t b = 0; b < bk.BinCount(); ++b) {
        CHECK(bk.BinOf(bk.BinDirection(b)) == b);
        const auto ord = bk.Order(b);
        const auto dep = bk.Depth(b);
        std::vector<std::uint32_t> sorted(ord.begin(), ord.end());
        std::sort(sorted.begin(), sorted.end());
        bool perm = true;
        for (std::uint32_t i = 0; i < nc; ++i) perm = perm && sorted[i] == i;
        CHECK(perm);
        CHECK(std::is_sorted(dep.begin(), dep.end()));
        CHECK(std::equal(ord.begin(), ord.end(), bk2.Order(b).begin()));
        CHECK(std::equal(dep.begin(), dep.end(), bk2.Depth(b).begin()));
        CHECK(bk.NearTriangleCount(b, nc) == cs.TrianglePermutation().size());
    }

    // Near(): prefix == { c : key_c >= tau }, key = -(proj - eye.w), tau = -d.
    const Vector3 fwd = bk.BinDirection(GenericBin(bk));
    const std::uint32_t bin = bk.BinOf(fwd);
    const Vector3 w = bk.BinDirection(bin);
    std::uint32_t prevCount = 0;
    for (float d = -50.0f; d <= 500.0f; d += 25.0f) {
        const float tau = -d;
        const OccBucketRange r = bk.Near(fwd, eye, d);
        CHECK(r.bin == bin && r.first == 0);
        std::vector<std::uint8_t> inPrefix(nc, 0), brute(nc, 0);
        for (std::uint32_t k = 0; k < r.count; ++k) inPrefix[bk.Order(bin)[k]] = 1;
        for (std::uint32_t c = 0; c < nc; ++c) {
            const float key = -(Dot(w, cs.Clusters()[c].centroid) - Dot(w, eye));
            brute[c] = key >= tau ? 1 : 0;
        }
        CHECK(inPrefix == brute);
        CHECK(r.count >= prevCount);
        prevCount = r.count;
    }

    // Zero allocation + determinism of the lookup.
    nosp::test::WarmUpAllocator();
    OccBucketRange a{}, b{};
    std::uint32_t tris = 0;
    NOSP_EXPECT_NO_ALLOC({
        a = bk.Near(fwd, eye, 150.0f);
        b = bk.Near(fwd, eye, 150.0f);
        tris = bk.NearTriangleCount(a.bin, a.count);
    });
    CHECK(a.bin == b.bin && a.count == b.count);
    CHECK(tris == a.count * 64u);
}

void TestFidelity(const TriangleClusterSet& cs, const OccClusterBuckets& bk, std::span<const Triangle> tris,
                  Vector3 w, Vector3 eye) {
    // Known answer: plate 0 (nearest) owns pixels, plates 1..3 none.
    std::vector<TriangleViewStats> stats(tris.size());
    for (std::size_t t = 0; t < tris.size(); ++t) {
        const Triangle& tr = tris[t];
        const Vector3 c{ (tr.v0.x + tr.v1.x + tr.v2.x) / 3.0f - eye.x, (tr.v0.y + tr.v1.y + tr.v2.y) / 3.0f - eye.y,
                         (tr.v0.z + tr.v1.z + tr.v2.z) / 3.0f - eye.z };
        stats[t].centroidDepth = Dot(w, c);
        stats[t].area = 0.005f;
        stats[t].frustumSurvivor = true;
        stats[t].frontFacing = true;
        stats[t].pixels = t < 64 ? 10u : 0u; // plates were emitted nearest first
    }
    CHECK(cs.Clusters().size() == 4);
    for (const Cluster& c : cs.Clusters()) CHECK(c.triCount == 64);

    ViewFrame frame;
    frame.eye = eye;
    frame.forward = w;
    frame.valid = true;

    std::vector<float> keys(tris.size());
    std::vector<std::uint32_t> sortScratch(tris.size());
    std::vector<std::uint8_t> triNear(tris.size()), clusterNear(cs.Clusters().size());
    const OccBucketFidelityScratch sc{ keys, sortScratch, triNear, clusterNear };

    OccBucketFidelity f;
    NOSP_EXPECT_NO_ALLOC({ f = OccBucketFidelityCheck::Compare(bk, cs, stats, frame, 0.0025f, sc); });
    CHECK(!f.degenerate);
    CHECK(f.exact.feasible);
    CHECK(std::fabs(f.exact.score.skipped - 0.75f) < 1e-6f);
    CHECK(f.exact.score.pixelLoss == 0.0f);
    CHECK(f.atExactCut.count == 1);
    CHECK(f.atBudget.count == 1);
    CHECK(std::fabs(f.dSAtExactCut) < 1e-6f && std::fabs(f.dPAtExactCut) < 1e-6f);
    CHECK(std::fabs(f.dSAtBudget) < 1e-6f && std::fabs(f.dPAtBudget) < 1e-6f);
    // The near cluster is the one containing triangle 0.
    CHECK(bk.Order(f.atBudget.bin)[0] == cs.ClusterOfTriangle()[0]);

    // Off-bin forward: snapped to a bin, budget respected.
    ViewFrame tilted = frame;
    tilted.forward = Norm({ w.x + 0.03f, w.y - 0.02f, w.z + 0.01f });
    const OccBucketFidelity g = OccBucketFidelityCheck::Compare(bk, cs, stats, tilted, 0.0025f, sc);
    CHECK(g.clusterAtBudget.pixelLoss <= 0.0025f);
}

} // namespace

int main() {
    // Bin direction first (needs a build); plates are placed along it.
    const std::vector<Triangle> probe = MakePlates({ 0.577f, 0.577f, 0.577f });
    const OccClusterBuckets probeBk = OccClusterBuckets::Build(TriangleClusterSet::Build(probe));
    const Vector3 w = probeBk.BinDirection(GenericBin(probeBk));

    const std::vector<Triangle> tris = MakePlates(w);
    const TriangleClusterSet cs = TriangleClusterSet::Build(tris);
    const OccClusterBuckets bk = OccClusterBuckets::Build(cs);
    const Vector3 eye{ 3.0f, -2.0f, 5.0f };

    TestBuildAndNear(cs, bk, eye);
    TestFidelity(cs, bk, tris, w, eye);

    CHECK(nosp::test::GetFailureCount() == 0);
    std::printf("occ_cluster_buckets: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
