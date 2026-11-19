// Tests for nosp::onionkm::ClusterOutcomes (playground idea 36). Fixtures are small
// hand-built cost vectors; each expected value follows from the rule in OutcomeClusters.hpp.

#include "nosp/onionkm/OutcomeClusters.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::onionkm;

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

constexpr float kSah = 20.0f;
constexpr float kBest = 10.0f;

/// Non-flat anchor: `winner` costs 10, every other plane 19 (rho 0.1), and `alsoGood`
/// (when valid) costs `alsoCost`.
Costs MakeCosts(std::uint16_t winner, std::uint16_t alsoGood = neural::kNoPlane, float alsoCost = kBest) {
    Costs c{};
    c.fill(19.0f);
    c[winner] = kBest;
    if (alsoGood != neural::kNoPlane) c[alsoGood] = alsoCost;
    return c;
}

neural::PoseKey KeyAt(float x) {
    neural::PoseKey k;
    k.x = { x, 0.0f, 0.0f, 0.0f };
    return k;
}

struct Fixture {
    std::vector<neural::PoseKey> keys;
    std::vector<Costs> costs;
    std::vector<float> sah;
    void Add(float x, const Costs& c) {
        keys.push_back(KeyAt(x));
        costs.push_back(c);
        sah.push_back(kSah);
    }
};

void TestServingLoss() {
    // Anchor 1 keeps 0.1 with anchor 0's plane, so it loses 0.9. The diagonal is 0.
    const std::vector<Costs> costs = { MakeCosts(3), MakeCosts(7) };
    const std::vector<float> sah = { kSah, kSah };
    const std::vector<double> d = BuildServingLoss(costs, sah, 0.005f, 0.97f);
    CHECK(d.size() == 4);
    CHECK(d[0] == 0.0 && d[3] == 0.0);
    CHECK(std::abs(d[1] - 0.9) < 1e-6);
    CHECK(std::abs(d[2] - 0.9) < 1e-6);
}

void TestAsymmetry() {
    // Anchor 0 tolerates plane 7 (cost 10.5, rho 0.95); anchor 1 does not tolerate plane 3.
    const std::vector<Costs> costs = { MakeCosts(3, 7, 10.5f), MakeCosts(7) };
    const std::vector<float> sah = { kSah, kSah };
    const std::vector<double> d = BuildServingLoss(costs, sah, 0.005f, 0.97f);
    CHECK(std::abs(d[1 * 2 + 0] - 0.05) < 1e-6);  // Plane of 1 serving 0
    CHECK(std::abs(d[0 * 2 + 1] - 0.9) < 1e-6);   // Plane of 0 serving 1
}

void TestRejectedPlaneIsFullLoss() {
    // A rejected candidate (+inf) at the served anchor gives -inf retention, clamped to loss 1.
    Costs servedCosts = MakeCosts(3);
    servedCosts[7] = std::numeric_limits<float>::infinity();
    const std::vector<Costs> costs = { MakeCosts(7), servedCosts };
    const std::vector<float> sah = { kSah, kSah };
    const std::vector<double> d = BuildServingLoss(costs, sah, 0.005f, 0.97f);
    CHECK(d[0 * 2 + 1] == 1.0);
}

void TestTwoPlaneGroupsSeparatedInPose() {
    // Plane 3 near x = 0, plane 7 near x = 10: two clusters, one component each.
    Fixture f;
    for (int i = 0; i < 4; ++i) f.Add(0.1f * static_cast<float>(i), MakeCosts(3));
    for (int i = 0; i < 4; ++i) f.Add(10.0f + 0.1f * static_cast<float>(i), MakeCosts(7));
    ClusterConfig cfg;
    cfg.clusters = 2;
    cfg.graphNeighbours = 2;
    ClusterResult r;
    std::string err;
    CHECK(ClusterOutcomes(f.keys, f.costs, f.sah, cfg, r, err));
    CHECK(r.clustersUsed == 2);
    CHECK(r.prototypes.size() == 2);
    CHECK(r.excludedNoPlane == 0);
    CHECK(r.pamCost == 0.0);
    // Every member is loss-free in its component, so ties keep the lowest anchor.
    CHECK(r.prototypes[0].anchor == 0 && r.prototypes[0].componentSize == 4);
    CHECK(r.prototypes[1].anchor == 4 && r.prototypes[1].componentSize == 4);
    CHECK(r.clusterOf[0] == r.clusterOf[3] && r.clusterOf[4] == r.clusterOf[7]);
    CHECK(r.clusterOf[0] != r.clusterOf[4]);
}

void TestScatteredClusterSplitsIntoComponents() {
    // One plane at two far-apart pose regions, with another plane's region between them in
    // the neighbour lists. K = 2 gives one plane-3 cluster, which must yield two prototypes.
    Fixture f;
    for (int i = 0; i < 3; ++i) f.Add(0.1f * static_cast<float>(i), MakeCosts(3));
    for (int i = 0; i < 3; ++i) f.Add(100.0f + 0.1f * static_cast<float>(i), MakeCosts(3));
    for (int i = 0; i < 3; ++i) f.Add(50.0f + 0.1f * static_cast<float>(i), MakeCosts(7));
    ClusterConfig cfg;
    cfg.clusters = 2;
    cfg.graphNeighbours = 2;
    ClusterResult r;
    std::string err;
    CHECK(ClusterOutcomes(f.keys, f.costs, f.sah, cfg, r, err));
    CHECK(r.clustersUsed == 2);
    CHECK(r.prototypes.size() == 3);
    CHECK(r.clusterOf[0] == r.clusterOf[3]);
    CHECK(r.prototypes[0].anchor == 0);
    CHECK(r.prototypes[1].anchor == 3);
    CHECK(r.prototypes[2].anchor == 6);
}

void TestComponentMedoidIsLowestLoss() {
    // Anchor 1's plane serves everyone in its component; anchors 0 and 2 only tolerate it.
    Fixture f;
    f.Add(0.0f, MakeCosts(3, 7, 10.1f));
    f.Add(0.1f, MakeCosts(7));
    f.Add(0.2f, MakeCosts(5, 7, 10.1f));
    ClusterConfig cfg;
    cfg.clusters = 1;
    cfg.graphNeighbours = 2;
    ClusterResult r;
    std::string err;
    CHECK(ClusterOutcomes(f.keys, f.costs, f.sah, cfg, r, err));
    CHECK(r.prototypes.size() == 1);
    CHECK(r.prototypes[0].anchor == 1);
    CHECK(r.prototypes[0].componentSize == 3);
}

void TestNoPlaneAnchorExcluded() {
    Fixture f;
    f.Add(0.0f, MakeCosts(3));
    Costs dead{};
    dead.fill(std::numeric_limits<float>::infinity());
    f.Add(0.1f, dead);
    f.Add(0.2f, MakeCosts(3));
    ClusterConfig cfg;
    cfg.clusters = 1;
    cfg.graphNeighbours = 2;
    ClusterResult r;
    std::string err;
    CHECK(ClusterOutcomes(f.keys, f.costs, f.sah, cfg, r, err));
    CHECK(r.excludedNoPlane == 1);
    CHECK(r.clusterOf[1] == kNoCluster);
    CHECK(r.prototypes.size() == 1 && r.prototypes[0].anchor == 0 && r.prototypes[0].componentSize == 2);
}

void TestDeterministic() {
    Fixture f;
    for (int i = 0; i < 40; ++i) {
        const std::uint16_t plane = static_cast<std::uint16_t>(i % 4);
        f.Add(static_cast<float>(i * 7 % 40), MakeCosts(plane, static_cast<std::uint16_t>((plane + 1) % 4), 10.2f));
    }
    ClusterConfig cfg;
    cfg.clusters = 3;
    ClusterResult a, b;
    std::string err;
    CHECK(ClusterOutcomes(f.keys, f.costs, f.sah, cfg, a, err));
    CHECK(ClusterOutcomes(f.keys, f.costs, f.sah, cfg, b, err));
    CHECK(a.clusterOf == b.clusterOf);
    CHECK(a.pamCost == b.pamCost);
    CHECK(a.prototypes.size() == b.prototypes.size());
    for (std::size_t i = 0; i < a.prototypes.size() && i < b.prototypes.size(); ++i) {
        CHECK(a.prototypes[i].anchor == b.prototypes[i].anchor);
    }
}

void TestRefusals() {
    Fixture f;
    f.Add(0.0f, MakeCosts(3));
    ClusterResult r;
    std::string err;
    ClusterConfig tooMany;
    tooMany.clusters = 2;
    CHECK(!ClusterOutcomes(f.keys, f.costs, f.sah, tooMany, r, err));
    ClusterConfig zero;
    zero.clusters = 0;
    CHECK(!ClusterOutcomes(f.keys, f.costs, f.sah, zero, r, err));
    ClusterConfig noGraph;
    noGraph.clusters = 1;
    noGraph.graphNeighbours = 0;
    CHECK(!ClusterOutcomes(f.keys, f.costs, f.sah, noGraph, r, err));
    const std::vector<float> shortSah;
    ClusterConfig ok;
    ok.clusters = 1;
    CHECK(!ClusterOutcomes(f.keys, f.costs, shortSah, ok, r, err));
}

} // namespace

int main() {
    TestServingLoss();
    TestAsymmetry();
    TestRejectedPlaneIsFullLoss();
    TestTwoPlaneGroupsSeparatedInPose();
    TestScatteredClusterSplitsIntoComponents();
    TestComponentMedoidIsLowestLoss();
    TestNoPlaneAnchorExcluded();
    TestDeterministic();
    TestRefusals();
    std::printf("outcome_clusters: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
