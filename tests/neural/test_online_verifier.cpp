// Tests for OnlineVerifier (onion-operational-inference-layer, online-self-healing).
#include "nosp/neural/OnlineVerifier.hpp"

#include <cstdio>
#include <limits>
#include <vector>

using namespace nosp::neural;

namespace {
int g_failures = 0, g_checks = 0;
#define CHECK(cond)                                                                                    \
    do {                                                                                               \
        ++g_checks;                                                                                    \
        if (!(cond)) {                                                                                 \
            ++g_failures;                                                                              \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);                       \
        }                                                                                              \
    } while (0)

void TestSampler() {
    for (double rate : {0.01, 0.015, 0.02}) {
        OnlineSampler s(42, rate);
        const int n = 200000;
        int hits = 0;
        for (int i = 0; i < n; ++i) hits += s.Next();
        const double f = static_cast<double>(hits) / n;
        std::printf("  rate %.3f -> measured %.4f\n", rate, f);
        CHECK(f >= 0.0095 && f <= 0.0205);
    }
    OnlineSampler a(7, 0.015), b(7, 0.015), c(8, 0.015);
    bool same = true, diff = false;
    for (int i = 0; i < 5000; ++i) {
        const bool x = a.Next(), y = b.Next(), z = c.Next();
        same = same && x == y;
        diff = diff || x != z;
    }
    CHECK(same);
    CHECK(diff);
    OnlineSampler z(1, 0.0), o(1, 1.0);
    bool anyZ = false, allO = true;
    for (int i = 0; i < 1000; ++i) {
        anyZ = anyZ || z.Next();
        allO = allO && o.Next();
    }
    CHECK(!anyZ && allO);
    a.Reset();
    OnlineSampler d(7, 0.015);
    for (int i = 0; i < 100; ++i) CHECK(a.Next() == d.Next());
}

void TestDrift() {
    CHECK(DriftViolated(0.94f));
    CHECK(!DriftViolated(0.95f));
    CHECK(!DriftViolated(0.99f));
    CHECK(DriftViolated(std::numeric_limits<float>::quiet_NaN()));
}

void TestContraction() {
    AnisotropicRadiusMap m;
    m.quantizer = {1.0e-3f, 1.0f};
    std::vector<AnisoAnchor> an(2);
    an[0].pos = {0, 0, 0};
    an[1].pos = {2, 0, 0};
    for (std::size_t b = 0; b < static_cast<std::size_t>(kAnisoDirBins); ++b) {
        an[0].q[b] = 200;
        an[1].q[b] = 150;
    }
    m.SetAnchors(an);

    const Vec3f x{0.3f, 0.1f, -0.2f};
    const int bin = OctBin(x);
    const float before = m.AnchorRadius(0, x);
    const auto r = ContractNearest(m, x, 0.8f);
    CHECK(r.contracted && r.anchor == 0 && r.bin == bin);
    const float after = m.AnchorRadius(0, x);
    const float step = m.quantizer.RelativeStep();
    CHECK(after <= 0.8f * before);                         // never over-promises
    CHECK(after >= 0.8f * before / (1.0f + step) - 1e-9f); // within one code step of exact 0.8
    for (int b = 0; b < kAnisoDirBins; ++b)
        if (b != bin) CHECK(m.anchors()[0].q[static_cast<std::size_t>(b)] == an[0].q[static_cast<std::size_t>(b)]);
    CHECK(m.anchors()[1].q == an[1].q);

    std::uint8_t prev = m.anchors()[0].q[static_cast<std::size_t>(bin)];
    for (int i = 0; i < 400; ++i) {
        ContractNearest(m, x, 0.8f);
        const std::uint8_t q = m.anchors()[0].q[static_cast<std::size_t>(bin)];
        CHECK(q <= prev);
        prev = q;
    }
    CHECK(prev == 0);
    const std::uint8_t q1 = m.anchors()[1].q[0];
    ContractNearest(m, {2.5f, 0, 0}, 1.5f); // gamma >= 1 never expands
    for (std::uint8_t q : m.anchors()[1].q) CHECK(q <= q1);
    AnisotropicRadiusMap empty;
    CHECK(!ContractNearest(empty, x).contracted);
}

void TestSwitchCost() {
    SwitchCostParams p;
    p.cSah = 2.0f;
    p.cOpt = 1.0f;
    p.horizonFrames = 10.0f;
    p.nRays = 100.0f;
    CHECK(SwitchGain(0.99f, 0.90f, p) > 89.9f && SwitchGain(0.99f, 0.90f, p) < 90.1f);
    p.cInfer = 50.0f;
    p.cSwitch = 30.0f;
    CHECK(ShouldReinfer(0.99f, 0.90f, p)); // 90 > 80
    p.cSwitch = 41.0f;
    CHECK(!ShouldReinfer(0.99f, 0.90f, p)); // 90 < 91
    CHECK(!ShouldReinfer(0.90f, 0.99f, p)); // negative gain
}
} // namespace

int main() {
    TestSampler();
    TestDrift();
    TestContraction();
    TestSwitchCost();
    std::printf("test_online_verifier: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
