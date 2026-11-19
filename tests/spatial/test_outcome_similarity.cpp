// Tests for nosp::spatial outcome-space similarity graph (onion-knn-prototype-solver,
// sub-task outcome-similarity). Hand matrices: symmetry, threshold boundary at exactly 0.97,
// components, no-plane anchors, CoveredByKept, CSV, and the RetentionMatrix overload.

#include "nosp/spatial/OutcomeSimilarity.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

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

constexpr float kNaN = std::numeric_limits<float>::quiet_NaN();
constexpr float kInf = std::numeric_limits<float>::infinity();

/// rho[anchor][other] = rho of other's plane at anchor's pose.
using Mat = std::vector<std::vector<float>>;

sp::SimilarityRhoFn FromMat(const Mat& m) {
    return [&m](std::uint32_t a, std::uint32_t b) { return m[a][b]; };
}

// 6 anchors: {0,1,2} chain 0-1, 1-2 (0 and 2 not directly similar), {3,4} pair, 5 isolated.
Mat HandMatrix() {
    Mat m(6, std::vector<float>(6, 0.5f));
    for (std::size_t i = 0; i < 6; ++i) m[i][i] = 1.0f;
    m[0][1] = m[1][0] = 0.99f;
    m[1][2] = m[2][1] = 0.98f;
    m[3][4] = m[4][3] = 1.0f;
    // One-directional: 2 accepts 3's plane, 3 rejects 2's plane -> no edge.
    m[2][3] = 0.99f;
    m[3][2] = 0.96f;
    return m;
}

void TestGraphSymmetryAndComponents() {
    const Mat m = HandMatrix();
    const sp::OutcomeSimilarityGraph g = sp::BuildOutcomeSimilarity(6, FromMat(m));
    CHECK(g.n == 6);
    CHECK(g.rowPtr.size() == 7);
    CHECK(g.EdgeCount() == 3);
    CHECK(g.col.size() == 6);

    CHECK(g.HasEdge(0, 1) && g.HasEdge(1, 0));
    CHECK(g.HasEdge(1, 2) && g.HasEdge(2, 1));
    CHECK(g.HasEdge(3, 4) && g.HasEdge(4, 3));
    CHECK(!g.HasEdge(0, 2));
    CHECK(!g.HasEdge(2, 3) && !g.HasEdge(3, 2));  // one-directional rho is not similarity
    CHECK(!g.HasEdge(5, 5) && !g.HasEdge(0, 0));  // no self loops
    CHECK(!g.HasEdge(0, 99));

    // Symmetry over every ordered pair, and every row sorted ascending.
    for (std::uint32_t a = 0; a < g.n; ++a) {
        const auto row = g.Neighbours(a);
        CHECK(std::is_sorted(row.begin(), row.end()));
        for (std::uint32_t b = 0; b < g.n; ++b) {
            CHECK(g.HasEdge(a, b) == g.HasEdge(b, a));
        }
    }
    CHECK(g.Degree(1) == 2 && g.Degree(0) == 1 && g.Degree(5) == 0);

    // The result does not depend on the matrix being symmetric as input: asymmetric rho on one
    // side only never makes an edge, in either argument order.
    Mat t = m;
    std::swap(t[2][3], t[3][2]); // 0.99 / 0.96 -> 0.96 / 0.99: still one side below 0.97
    CHECK(sp::BuildOutcomeSimilarity(6, FromMat(t)).EdgeCount() == 3);

    const sp::SimilarityComponents cc = sp::ConnectedComponents(g);
    CHECK(cc.count == 3);
    CHECK(cc.label == (std::vector<std::uint32_t>{ 0, 0, 0, 1, 1, 2 }));
    CHECK(cc.size == (std::vector<std::uint32_t>{ 3, 2, 1 }));

    const sp::SimilarityStats s = sp::ComputeSimilarityStats(g, cc);
    CHECK(s.n == 6 && s.edges == 3 && s.isolated == 1);
    CHECK(s.minDegree == 0 && s.maxDegree == 2);
    CHECK(std::fabs(s.meanDegree - 1.0) < 1e-12);
    CHECK(s.components == 3 && s.largestComponent == 3);
}

void TestThresholdBoundary() {
    // Exactly at rhoMin: an edge. One ulp below on either side: no edge.
    const float below = std::nextafter(0.97f, 0.0f);
    for (int variant = 0; variant < 3; ++variant) {
        Mat m(2, std::vector<float>(2, 1.0f));
        m[0][1] = 0.97f;
        m[1][0] = 0.97f;
        if (variant == 1) m[0][1] = below;
        if (variant == 2) m[1][0] = below;
        const sp::OutcomeSimilarityGraph g = sp::BuildOutcomeSimilarity(2, FromMat(m), 0.97f);
        CHECK(g.HasEdge(0, 1) == (variant == 0));
        CHECK(g.EdgeCount() == (variant == 0 ? 1u : 0u));
    }
    // The default threshold is 0.97.
    Mat m(2, std::vector<float>(2, 1.0f));
    m[0][1] = m[1][0] = 0.97f;
    CHECK(sp::BuildOutcomeSimilarity(2, FromMat(m)).EdgeCount() == 1);
    CHECK(sp::BuildOutcomeSimilarity(2, FromMat(m), 0.971f).EdgeCount() == 0);
}

void TestUndefinedAndNoPlane() {
    Mat m(3, std::vector<float>(3, 1.0f));
    m[0][1] = kNaN;  // flat-style undefined rho never passes
    m[1][2] = -kInf;
    const sp::OutcomeSimilarityGraph g = sp::BuildOutcomeSimilarity(3, FromMat(m));
    CHECK(!g.HasEdge(0, 1) && !g.HasEdge(1, 2) && g.HasEdge(0, 2));

    const std::vector<std::uint8_t> has{ 1, 1, 0 };  // anchor 2 has no plane
    const sp::OutcomeSimilarityGraph h = sp::BuildOutcomeSimilarity(3, FromMat(m), 0.97f, has);
    CHECK(h.EdgeCount() == 0);
    bool threw = false;
    try {
        (void)sp::BuildOutcomeSimilarity(3, FromMat(m), 0.97f, std::vector<std::uint8_t>{ 1, 1 });
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);

    const sp::OutcomeSimilarityGraph e = sp::BuildOutcomeSimilarity(0, FromMat(m));
    CHECK(e.n == 0 && e.EdgeCount() == 0);
    const sp::SimilarityComponents cc = sp::ConnectedComponents(e);
    CHECK(cc.count == 0);
    CHECK(sp::ComputeSimilarityStats(e, cc).largestComponent == 0);
}

void TestCoveredAndCsv() {
    const Mat m = HandMatrix();
    const sp::OutcomeSimilarityGraph g = sp::BuildOutcomeSimilarity(6, FromMat(m));
    const std::vector<std::uint32_t> kept{ 1, 3 };
    const std::vector<std::uint8_t> cov = sp::CoveredByKept(g, kept);
    CHECK(cov == (std::vector<std::uint8_t>{ 1, 1, 1, 1, 1, 0 }));
    bool threw = false;
    try {
        (void)sp::CoveredByKept(g, std::vector<std::uint32_t>{ 6 });
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);

    std::ostringstream os;
    const std::vector<std::uint32_t> rec{ 10, 11, 12, 13, 14, 15 };
    sp::WriteSimilarityCsv(os, g, sp::ConnectedComponents(g), rec);
    const std::string expected =
        "anchor,record_id,degree,component,component_size,neighbours\n"
        "0,10,1,0,3,1\n"
        "1,11,2,0,3,0 2\n"
        "2,12,1,0,3,1\n"
        "3,13,1,1,2,4\n"
        "4,14,1,1,2,3\n"
        "5,15,0,2,1,\n";
    CHECK(os.str() == expected);
}

void TestRetentionMatrixOverload() {
    // sah 100, best 0: rho(c) = (100 - c) / 100. Candidates: 0 -> cost 1 (0.99), 1 -> cost 2 (0.98),
    // 2 -> cost 10 (0.90), 3 -> cost 1 (0.99), the rest 100 (rho 0).
    const auto make = [](float c0, float c1, float c2, float c3) {
        nosp::spatial::DatasetRecord r{};
        for (float& v : r.costVector) v = 100.0f;
        r.costVector[0] = c0;
        r.costVector[1] = c1;
        r.costVector[2] = c2;
        r.costVector[3] = c3;
        r.sahCost = 100.0f;
        r.bestCost = 0.0f;
        return r;
    };
    std::vector<nosp::spatial::DatasetRecord> recs;
    recs.push_back(make(1.0f, 2.0f, 10.0f, 1.0f));  // pose 0
    recs.push_back(make(2.0f, 1.0f, 10.0f, 2.0f));  // pose 1
    recs.push_back(make(1.0f, 1.0f, 1.0f, 1.0f));   // pose 2
    nosp::spatial::DatasetRecord flat = make(0.0f, 0.0f, 0.0f, 0.0f);
    flat.sahCost = 100.0f;
    flat.bestCost = 99.9f;                          // headroom 0.1 % < 0.5 % -> flat pose
    for (float& v : flat.costVector) v = 100.0f;
    flat.costVector[0] = 99.9f;                     // within best * (1 + eps): covers
    flat.costVector[2] = 100.0f;                    // 100 <= 99.9 * 1.005: covers too
    flat.costVector[5] = 200.0f;                    // does not cover
    recs.push_back(flat);                           // pose 3

    const auto matrix = nosp::spatial::RetentionMatrix::FromDataset(recs);
    CHECK(matrix.IsFlat(3) && !matrix.IsFlat(0));

    // Anchor 0 at pose 0 carries candidate 0; anchor 1 at pose 1 candidate 1;
    // anchor 2 at pose 2 candidate 2; anchor 3 at pose 0 with no plane.
    const std::vector<std::uint32_t> poses{ 0, 1, 2, 0 };
    const std::vector<std::uint16_t> planes{ 0, 1, 2, sp::kNoSimilarityPlane };
    const sp::OutcomeSimilarityGraph g = sp::BuildOutcomeSimilarity(matrix, poses, planes);
    // 0-1: rho(c1 @ pose0) = 0.98 and rho(c0 @ pose1) = 0.98 -> edge.
    CHECK(g.HasEdge(0, 1) && g.HasEdge(1, 0));
    // 0-2: rho(c2 @ pose0) = 0.90 < 0.97 -> no edge although rho(c0 @ pose2) = 0.99.
    CHECK(!g.HasEdge(0, 2));
    CHECK(!g.HasEdge(1, 2));
    CHECK(g.Degree(3) == 0);  // no plane
    CHECK(g.EdgeCount() == 1);

    // Flat pose: Covers() decides (1 or -inf), so two anchors on the flat pose with covering
    // candidates are similar; a non-covering candidate breaks it.
    const std::vector<std::uint32_t> fp{ 3, 3 };
    const std::vector<std::uint16_t> fpl{ 0, 5 };
    CHECK(matrix.Covers(3, 0) && !matrix.Covers(3, 5));
    CHECK(sp::BuildOutcomeSimilarity(matrix, fp, fpl).EdgeCount() == 0);
    const std::vector<std::uint16_t> fpl2{ 0, 2 };
    CHECK(matrix.Covers(3, 2));
    CHECK(sp::BuildOutcomeSimilarity(matrix, fp, fpl2).EdgeCount() == 1);

    bool threw = false;
    try {
        (void)sp::BuildOutcomeSimilarity(matrix, std::vector<std::uint32_t>{ 9 }, std::vector<std::uint16_t>{ 0 });
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);
    threw = false;
    try {
        (void)sp::BuildOutcomeSimilarity(matrix, std::vector<std::uint32_t>{ 0 }, std::vector<std::uint16_t>{ 200 });
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);
}

} // namespace

int main() {
    TestGraphSymmetryAndComponents();
    TestThresholdBoundary();
    TestUndefinedAndNoPlane();
    TestCoveredAndCsv();
    TestRetentionMatrixOverload();
    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    return g_failures == 0 ? 0 : 1;
}
