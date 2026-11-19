// k-means Bucket Gate (idea 35), Stage 3 Item 1: BaseOfSceneId, QuantileLower and LabelClusters on synthetic rows.
#include "nosp/kbg/ClusterLabels.hpp"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

using namespace nosp::kbg;
using nosp::dsb::DsbCandidateCost;
using nosp::dsb::DsbRow;

namespace {

int g_checks = 0, g_fail = 0;
#define CHECK(c)                                                                                \
    do {                                                                                        \
        ++g_checks;                                                                             \
        if (!(c)) { ++g_fail; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } \
    } while (0)

constexpr double kStaticCull = 10.0;

bool Near(double a, double b, double tol = 1e-9) { return std::fabs(a - b) <= tol; }

// Stage A candidates 0..14 all at staticRay / kStaticCull; the winner is set with SetWinner.
DsbRow MakeRow(const char* id, double staticRay) {
    DsbRow row{};
    for (std::size_t i = 0; i < sizeof(row.sceneId) && id[i] != '\0'; ++i) row.sceneId[i] = id[i];
    row.staticRay = staticRay;
    row.staticCull = kStaticCull;
    for (std::uint32_t c = 0; c < kStageACount; ++c) row.searched.push_back(DsbCandidateCost{c, staticRay, kStaticCull, 0});
    return row;
}

void SetCost(DsbRow& row, std::uint32_t id, double ray, double cull, std::uint8_t refused = 0) {
    for (DsbCandidateCost& c : row.searched) {
        if (c.candidateId == id) {
            c.rayComposite = ray;
            c.cullTests = cull;
            c.refused = refused;
            return;
        }
    }
    row.searched.push_back(DsbCandidateCost{id, ray, cull, refused});
}

void SetWinner(DsbRow& row, std::uint32_t id, double ray) {
    SetCost(row, id, ray, kStaticCull);
    row.winnerCandidate = id;
}

GateThresholds Th(std::uint32_t minRows, std::uint32_t minBases, double paramRegretMax = 0.01) {
    GateThresholds th;
    th.minRows = minRows;
    th.minBases = minBases;
    th.paramRegretMax = paramRegretMax;
    return th;
}

std::vector<const DsbRow*> Ptrs(const std::vector<DsbRow>& store) {
    std::vector<const DsbRow*> p;
    p.reserve(store.size());
    for (const DsbRow& r : store) p.push_back(&r);
    return p;
}

void TestBaseOfSceneId() {
    CHECK(BaseOfSceneId("S03") == 3);
    CHECK(BaseOfSceneId("V03_07") == 3);
    CHECK(BaseOfSceneId("S03@E") == 3);
    CHECK(BaseOfSceneId("S3") == -1);
    CHECK(BaseOfSceneId("") == -1);
    CHECK(BaseOfSceneId("03") == -1);
    CHECK(BaseOfSceneId("SxY") == -1);
}

void TestQuantileLower() {
    std::vector<double> v{5.0, 1.0, 4.0, 2.0, 3.0};
    CHECK(Near(QuantileLower(v, 0.5), 3.0));    // floor(0.5 * 4) = 2 -> 3
    CHECK(Near(QuantileLower(v, 0.9), 4.0));    // floor(3.6) = 3 -> 4
    CHECK(Near(QuantileLower(v, 0.25), 2.0));   // floor(1.0) = 1 -> 2
    CHECK(Near(QuantileLower(v, 1.0), 5.0));
    CHECK(Near(QuantileLower(v, 0.0), 1.0));
    CHECK(v.size() == 5 && v[0] == 1.0 && v[4] == 5.0);   // sorted in place
    std::vector<double> w{40.0, 10.0, 30.0, 20.0};
    CHECK(Near(QuantileLower(w, 0.5), 20.0));   // floor(1.5) = 1 of 10,20,30,40
    std::vector<double> e;
    CHECK(Near(QuantileLower(e, 0.9), 0.0));
}

// Four rows over four bases in one cluster, winner id 0 at 99.5 on staticRay 100: gain 0.005.
void TestLowGainIsT0() {
    std::vector<DsbRow> store{MakeRow("S01", 100.0), MakeRow("S02", 100.0), MakeRow("S01", 100.0), MakeRow("S02", 100.0)};
    for (DsbRow& r : store) SetWinner(r, 0, 99.5);
    const std::vector<const DsbRow*> rows = Ptrs(store);
    const std::vector<std::uint32_t> assign{0, 0, 0, 0};
    const std::vector<double> dist{1.0, 1.0, 1.0, 1.0};
    std::vector<ClusterRecord> out;
    std::string err;
    CHECK(LabelClusters(rows, assign, dist, 1, Th(3, 2), out, err));
    CHECK(out.size() == 1);
    if (out.size() == 1) {
        CHECK(out[0].tier == Tier::ReuseStatic);
        CHECK(out[0].candidateId == 1);
        CHECK(out[0].rows == 4 && out[0].bases == 2);
        CHECK(Near(out[0].gainP90, 0.005, 1e-9));
        CHECK(Near(out[0].gainMean, 0.005, 1e-9));
        CHECK(Near(out[0].radius, 1.0));
    }
}

// Winner = forced id 20 at 50 (gain 0.5). Stage A: id 4 at 50.2, id 7 at 50.6, the rest at 100. Forced id 21 at 10
// is the cheapest candidate but must never be chosen. Hand computation: T1 candidate 4, regretP90 = 50.2/50 - 1 = 0.004.
std::vector<DsbRow> TightRegretStore() {
    std::vector<DsbRow> store{MakeRow("S01", 100.0), MakeRow("S02", 100.0), MakeRow("S03", 100.0), MakeRow("S04", 100.0)};
    for (DsbRow& r : store) {
        SetWinner(r, 20, 50.0);
        SetCost(r, 4, 50.2, kStaticCull);
        SetCost(r, 7, 50.6, kStaticCull);
        SetCost(r, 21, 10.0, kStaticCull);
    }
    return store;
}

void TestTightRegretIsT1WithHandComputedCandidate() {
    std::vector<DsbRow> store = TightRegretStore();
    const std::vector<const DsbRow*> rows = Ptrs(store);
    const std::vector<std::uint32_t> assign{0, 0, 0, 0};
    const std::vector<double> dist{1.0, 1.0, 1.0, 1.0};
    std::vector<ClusterRecord> out;
    std::string err;
    CHECK(LabelClusters(rows, assign, dist, 1, Th(3, 2), out, err));
    if (out.size() == 1) {
        CHECK(out[0].tier == Tier::CentroidParams);
        CHECK(out[0].candidateId == 4);
        CHECK(Near(out[0].gainP90, 0.5, 1e-9));
        CHECK(Near(out[0].regretP90, 0.004, 1e-9));
        CHECK(Near(out[0].cullRatioMean, 1.0, 1e-9));
    }
}

void TestHighRegretIsT2() {
    // Every Stage A candidate costs 100 against a winner of 50: best regret is 1.0.
    std::vector<DsbRow> store{MakeRow("S01", 100.0), MakeRow("S02", 100.0), MakeRow("S03", 100.0), MakeRow("S04", 100.0)};
    for (DsbRow& r : store) SetWinner(r, 20, 50.0);
    const std::vector<const DsbRow*> rows = Ptrs(store);
    const std::vector<std::uint32_t> assign{0, 0, 0, 0};
    const std::vector<double> dist{1.0, 1.0, 1.0, 1.0};
    std::vector<ClusterRecord> out;
    std::string err;
    CHECK(LabelClusters(rows, assign, dist, 1, Th(3, 2), out, err));
    if (out.size() == 1) {
        CHECK(out[0].tier == Tier::RunModel);
        CHECK(out[0].candidateId == 1);
        CHECK(Near(out[0].regretP90, 1.0, 1e-9));
    }
}

void TestMinRowsAndMinBasesForceT2() {
    // Low gain (T0 by measure) but only 4 rows: minRows 5 forces T2.
    std::vector<DsbRow> store{MakeRow("S01", 100.0), MakeRow("S02", 100.0), MakeRow("S01", 100.0), MakeRow("S02", 100.0)};
    for (DsbRow& r : store) SetWinner(r, 0, 99.5);
    const std::vector<const DsbRow*> rows = Ptrs(store);
    const std::vector<std::uint32_t> assign{0, 0, 0, 0};
    const std::vector<double> dist{1.0, 1.0, 1.0, 1.0};
    std::vector<ClusterRecord> out;
    std::string err;
    CHECK(LabelClusters(rows, assign, dist, 1, Th(5, 2), out, err));
    if (out.size() == 1) CHECK(out[0].tier == Tier::RunModel);

    // Same gain, four rows, all from one base: minBases 2 forces T2.
    std::vector<DsbRow> one{MakeRow("S01", 100.0), MakeRow("S01", 100.0), MakeRow("S01", 100.0), MakeRow("S01", 100.0)};
    for (DsbRow& r : one) SetWinner(r, 0, 99.5);
    const std::vector<const DsbRow*> oneRows = Ptrs(one);
    std::vector<ClusterRecord> out2;
    CHECK(LabelClusters(oneRows, assign, dist, 1, Th(3, 2), out2, err));
    if (out2.size() == 1) {
        CHECK(out2[0].bases == 1);
        CHECK(out2[0].tier == Tier::RunModel);
    }
}

void TestRefusedStageACandidateIsIneligible() {
    // Candidate 4 (the cheapest) is refused on one member, so candidate 7 is chosen: regret 50.6/50 - 1 = 0.012.
    std::vector<DsbRow> store = TightRegretStore();
    SetCost(store[2], 4, 50.2, kStaticCull, 1);
    const std::vector<const DsbRow*> rows = Ptrs(store);
    const std::vector<std::uint32_t> assign{0, 0, 0, 0};
    const std::vector<double> dist{1.0, 1.0, 1.0, 1.0};
    std::vector<ClusterRecord> out;
    std::string err;
    CHECK(LabelClusters(rows, assign, dist, 1, Th(3, 2, 0.02), out, err));
    if (out.size() == 1) {
        CHECK(out[0].tier == Tier::CentroidParams);
        CHECK(out[0].candidateId == 7);
        CHECK(Near(out[0].regretP90, 0.012, 1e-9));
    }
}

void TestCullRatioAboveBoundPreventsT1() {
    // Candidate 4 is the chosen one (ray only decides it), but its cull is 1.02 x static: cullRatioMean 1.02 > 1.01.
    std::vector<DsbRow> store = TightRegretStore();
    for (DsbRow& r : store) SetCost(r, 4, 50.2, kStaticCull * 1.02);
    const std::vector<const DsbRow*> rows = Ptrs(store);
    const std::vector<std::uint32_t> assign{0, 0, 0, 0};
    const std::vector<double> dist{1.0, 1.0, 1.0, 1.0};
    std::vector<ClusterRecord> out;
    std::string err;
    CHECK(LabelClusters(rows, assign, dist, 1, Th(3, 2), out, err));
    if (out.size() == 1) {
        CHECK(out[0].tier == Tier::RunModel);
        CHECK(out[0].candidateId == kStaticCandidateId);
        CHECK(Near(out[0].cullRatioMean, 1.02, 1e-9));
    }
}

void TestEmptyClusterGetsDefaultRecord() {
    std::vector<DsbRow> store{MakeRow("S01", 100.0), MakeRow("S02", 100.0), MakeRow("S01", 100.0), MakeRow("S02", 100.0)};
    for (DsbRow& r : store) SetWinner(r, 0, 99.5);
    const std::vector<const DsbRow*> rows = Ptrs(store);
    const std::vector<std::uint32_t> assign{0, 0, 2, 2};
    const std::vector<double> dist{1.0, 1.0, 1.0, 1.0};
    std::vector<ClusterRecord> out;
    std::string err;
    CHECK(LabelClusters(rows, assign, dist, 3, Th(1, 1), out, err));
    CHECK(out.size() == 3);
    if (out.size() == 3) {
        CHECK(out[1].rows == 0 && out[1].bases == 0);
        CHECK(out[1].tier == Tier::RunModel);
        CHECK(out[1].candidateId == kStaticCandidateId);
        CHECK(Near(out[1].radius, 0.0));
    }
}

void TestRefusedInputs() {
    std::vector<DsbRow> store{MakeRow("S01", 100.0), MakeRow("S02", 100.0), MakeRow("S01", 100.0), MakeRow("S02", 100.0)};
    for (DsbRow& r : store) SetWinner(r, 0, 99.5);
    const std::vector<const DsbRow*> rows = Ptrs(store);
    const std::vector<std::uint32_t> assign{0, 0, 0, 0};
    std::vector<ClusterRecord> out;
    std::string err;

    // Length mismatch between memberDist and rows.
    const std::vector<double> shortDist{1.0, 1.0, 1.0};
    CHECK(!LabelClusters(rows, assign, shortDist, 1, Th(3, 2), out, err));

    // A row whose winner is not searched.
    std::vector<DsbRow> bad = store;
    bad[1].winnerCandidate = 99;
    const std::vector<const DsbRow*> badPtrs = Ptrs(bad);
    const std::vector<double> dist{1.0, 1.0, 1.0, 1.0};
    CHECK(!LabelClusters(badPtrs, assign, dist, 1, Th(3, 2), out, err));

    // A row whose winner is refused.
    std::vector<DsbRow> refused = store;
    SetCost(refused[3], 0, 99.5, kStaticCull, 1);
    const std::vector<const DsbRow*> refusedPtrs = Ptrs(refused);
    CHECK(!LabelClusters(refusedPtrs, assign, dist, 1, Th(3, 2), out, err));

    // A row with staticRay 0.
    std::vector<DsbRow> zeroStatic = store;
    zeroStatic[0].staticRay = 0.0;
    const std::vector<const DsbRow*> zeroPtrs = Ptrs(zeroStatic);
    CHECK(!LabelClusters(zeroPtrs, assign, dist, 1, Th(3, 2), out, err));
}

} // namespace

int main() {
    TestBaseOfSceneId();
    TestQuantileLower();
    TestLowGainIsT0();
    TestTightRegretIsT1WithHandComputedCandidate();
    TestHighRegretIsT2();
    TestMinRowsAndMinBasesForceT2();
    TestRefusedStageACandidateIsIneligible();
    TestCullRatioAboveBoundPreventsT1();
    TestEmptyClusterGetsDefaultRecord();
    TestRefusedInputs();
    std::printf("test_cluster_labels: %d checks, %d failed\n", g_checks, g_fail);
    return g_fail == 0 ? 0 : 1;
}
