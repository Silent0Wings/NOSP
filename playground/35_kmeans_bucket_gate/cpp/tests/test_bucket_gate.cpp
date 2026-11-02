// k-means Bucket Gate (idea 35), Stage 1 Item 7: BucketGate::Decide tiers, radius, dropped dims, zero alloc.
#include "NoAllocTestHarness.hpp"
#include "nosp/kbg/BucketGate.hpp"

#include <array>
#include <cstddef>
#include <cstdio>
#include <initializer_list>
#include <vector>

using nosp::dsb::DirectionalBuildParams;
using nosp::kbg::BucketGate;
using nosp::kbg::ClusterRecord;
using nosp::kbg::GateDecision;
using nosp::kbg::GateFeatures;
using nosp::kbg::KbgModel;
using nosp::kbg::Tier;

namespace {

int g_checks = 0, g_fail = 0;
#define CHECK(c)                                                                                \
    do {                                                                                        \
        ++g_checks;                                                                             \
        if (!(c)) { ++g_fail; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } \
    } while (0)

using Desc = std::array<float, nosp::dsb::kDescriptorV1Dims>;

// Candidate 7 = {Sah, alpha idx 2, leaf idx 1}; a stored Stage A candidate for the T1 cluster.
constexpr std::uint32_t kT1Candidate = 7;

// The first 24 dims are the gate features; 24..34 are the dropped dims.
Desc Fill(float v) {
    Desc d{};
    for (std::size_t i = 0; i < 24; ++i) d[i] = v;
    return d;
}

// Identity scaler, three well separated centroids (all dims at 0, 10 and -10), one tier each. Radius 1.
KbgModel MakeGate() {
    KbgModel m;
    for (std::size_t d = 0; d < nosp::kbg::kGateFeatureDims; ++d) {
        m.scaler.mean[d] = 0.0;
        m.scaler.invStd[d] = 1.0;
    }
    const double at[3] = {0.0, 10.0, -10.0};
    for (double v : at) {
        GateFeatures c{};
        c.fill(v);
        m.centroids.push_back(c);
    }

    ClusterRecord t0;
    t0.rows = 20;
    t0.bases = 3;
    t0.radius = 1.0;
    t0.tier = Tier::ReuseStatic;
    t0.candidateId = nosp::kbg::kStaticCandidateId;

    ClusterRecord t1;
    t1.rows = 20;
    t1.bases = 3;
    t1.radius = 1.0;
    t1.tier = Tier::CentroidParams;
    t1.candidateId = kT1Candidate;

    ClusterRecord t2;
    t2.rows = 20;
    t2.bases = 3;
    t2.radius = 1.0;
    t2.tier = Tier::RunModel;
    t2.candidateId = nosp::kbg::kStaticCandidateId;

    m.clusters = {t0, t1, t2};
    return m;
}

bool SameParams(const DirectionalBuildParams& a, const DirectionalBuildParams& b) {
    return a.rootMode == b.rootMode && a.rootT == b.rootT && a.alphaIdx == b.alphaIdx && a.leafIdx == b.leafIdx;
}

bool SameDecision(const GateDecision& a, const GateDecision& b) {
    return a.tier == b.tier && a.cluster == b.cluster && a.distance == b.distance &&
           a.outsideRadius == b.outsideRadius && SameParams(a.params, b.params);
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    const BucketGate gate(MakeGate());
    CHECK(gate.Model().clusters.size() == 3);
    CHECK(gate.Model().centroids.size() == 3);

    const Desc d0 = Fill(0.0f);
    const Desc d1 = Fill(10.0f);
    const Desc d2 = Fill(-10.0f);
    const Desc dFar = Fill(3.0f);
    GateDecision out;

    // T0 at its centroid: static params
    gate.Decide(d0, out);
    CHECK(out.cluster == 0);
    CHECK(out.tier == Tier::ReuseStatic);
    CHECK(out.distance == 0.0);
    CHECK(!out.outsideRadius);
    CHECK(SameParams(out.params, nosp::dsb::FromCandidateIndex(nosp::kbg::kStaticCandidateId)));

    // T1 at its centroid: the stored candidate's params
    gate.Decide(d1, out);
    CHECK(out.cluster == 1);
    CHECK(out.tier == Tier::CentroidParams);
    CHECK(out.distance == 0.0);
    CHECK(!out.outsideRadius);
    CHECK(SameParams(out.params, nosp::dsb::FromCandidateIndex(kT1Candidate)));
    CHECK(nosp::dsb::CandidateIndex(out.params) == kT1Candidate);

    // T2 at its centroid: params stay at the default (Model D supplies them)
    gate.Decide(d2, out);
    CHECK(out.cluster == 2);
    CHECK(out.tier == Tier::RunModel);
    CHECK(!out.outsideRadius);
    CHECK(SameParams(out.params, DirectionalBuildParams{}));

    // outside the radius of the nearest centroid (cluster 0): T2 with outsideRadius, cluster still reported
    gate.Decide(dFar, out);
    CHECK(out.cluster == 0);
    CHECK(out.distance > 1.0);
    CHECK(out.outsideRadius);
    CHECK(out.tier == Tier::RunModel);
    CHECK(SameParams(out.params, DirectionalBuildParams{}));

    // dims 24..34 are dropped: changing them never changes the decision
    for (const Desc* base : {&d0, &d1, &d2, &dFar}) {
        GateDecision clean;
        gate.Decide(*base, clean);
        Desc noisy = *base;
        for (std::size_t i = 24; i < nosp::dsb::kDescriptorV1Dims; ++i) noisy[i] = 1000.0f + static_cast<float>(i);
        GateDecision other;
        gate.Decide(noisy, other);
        CHECK(SameDecision(clean, other));
    }

    // zero allocation over 10,000 decisions
    const Desc* descs[4] = {&d0, &d1, &d2, &dFar};
    nosp::test::ResetAllocCounters();
    NOSP_EXPECT_NO_ALLOC({
        for (int i = 0; i < 10000; ++i) gate.Decide(*descs[i % 4], out);
    });
    CHECK(nosp::test::GetFailureCount() == 0);
    CHECK(out.outsideRadius);   // i = 9999 -> dFar

    std::printf("test_bucket_gate: %d checks, %d failures\n", g_checks, g_fail);
    return (g_fail == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}
