// k-means Bucket Gate (idea 35), Stage 3 Item 1: SelectTrainRows, Calibrate and FitFinalGate on synthetic rows.
#include "nosp/kbg/GateCalibration.hpp"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <string>
#include <utility>
#include <vector>

using namespace nosp::kbg;
using nosp::dsb::DsbCandidateCost;
using nosp::dsb::DsbDataset;
using nosp::dsb::DsbRow;

namespace {

int g_checks = 0, g_fail = 0;
#define CHECK(c)                                                                                \
    do {                                                                                        \
        ++g_checks;                                                                             \
        if (!(c)) { ++g_fail; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } \
    } while (0)

constexpr double kStaticCull = 10.0;
constexpr double kStaticRay = 100.0;
constexpr double kWinnerRay = 99.9;   // gain 0.001 against kStaticRay

// Stage A candidates 0..14 at kStaticRay; candidate 0 is the winner at `winnerRay`.
// `dim0` is the only non-zero descriptor entry, so it is the only gate feature with variance.
DsbRow MakeRow(const char* id, float dim0, double winnerRay = kWinnerRay) {
    DsbRow row{};
    for (std::size_t i = 0; i < sizeof(row.sceneId) && id[i] != '\0'; ++i) row.sceneId[i] = id[i];
    row.descriptor.fill(0.0f);
    row.descriptor[0] = dim0;
    row.staticRay = kStaticRay;
    row.staticCull = kStaticCull;
    row.winnerCandidate = 0;
    for (std::uint32_t c = 0; c < 15; ++c) row.searched.push_back(DsbCandidateCost{c, kStaticRay, kStaticCull, 0});
    row.searched[0].rayComposite = winnerRay;
    return row;
}

// Three bases S01..S03, two rows each: one group at dim0 = 0 and one at dim0 = 1. Every row has gain 0.001.
std::vector<DsbRow> GroupStore(const std::vector<const char*>& bases) {
    std::vector<DsbRow> store;
    for (const char* b : bases) {
        store.push_back(MakeRow(b, 0.0f));
        store.push_back(MakeRow(b, 1.0f));
    }
    return store;
}

std::vector<const DsbRow*> Ptrs(const std::vector<DsbRow>& store) {
    std::vector<const DsbRow*> p;
    p.reserve(store.size());
    for (const DsbRow& r : store) p.push_back(&r);
    return p;
}

CalibrationGrid Grid(std::vector<std::uint32_t> k, std::vector<double> sg, std::vector<double> pr, std::vector<double> rq) {
    CalibrationGrid g;
    g.k = std::move(k);
    g.staticGainMax = std::move(sg);
    g.paramRegretMax = std::move(pr);
    g.radiusQuantile = std::move(rq);
    return g;
}

GateThresholds BaseTh() {
    GateThresholds th;
    th.minRows = 2;     // minBases stays 2
    return th;
}

bool SameRow(const CalibrationRow& a, const CalibrationRow& b) {
    return a.k == b.k && a.th.staticGainMax == b.th.staticGainMax && a.th.paramRegretMax == b.th.paramRegretMax &&
           a.th.radiusQuantile == b.th.radiusQuantile && a.th.minRows == b.th.minRows && a.th.minBases == b.th.minBases &&
           a.skipRate == b.skipRate && a.pooledRegret == b.pooledRegret && a.worstFoldRegret == b.worstFoldRegret &&
           a.t0 == b.t0 && a.t1 == b.t1 && a.t2 == b.t2 && a.feasible == b.feasible;
}

void TestSelectTrainRows() {
    DsbDataset ds;
    ds.rows.push_back(MakeRow("S01", 0.0f));
    ds.rows.push_back(MakeRow("S02@E", 0.0f));
    ds.rows.push_back(MakeRow("V03_01", 0.0f));
    ds.rows.push_back(MakeRow("S03@E", 0.0f));
    std::vector<const DsbRow*> sel;
    std::string err;
    CHECK(SelectTrainRows(ds, sel, err));
    CHECK(sel.size() == 2);
    CHECK(sel.size() == 2 && SceneIdOf(*sel[0]) == "S01" && SceneIdOf(*sel[1]) == "V03_01");

    const char* refused[] = {"S08", "S09", "S10", "S08@E", "S09@E", "S10@E", "S3"};
    for (const char* id : refused) {
        DsbDataset bad;
        bad.rows.push_back(MakeRow("S01", 0.0f));
        bad.rows.push_back(MakeRow(id, 0.0f));
        std::vector<const DsbRow*> out;
        std::string e;
        CHECK(!SelectTrainRows(bad, out, e));
    }
}

void TestFewerThanTwoBasesRefused() {
    std::vector<DsbRow> store{MakeRow("S01", 0.0f), MakeRow("S01", 1.0f), MakeRow("S01@E", 0.0f)};
    const std::vector<const DsbRow*> rows = Ptrs(store);
    CalibrationResult out;
    std::string err;
    CHECK(!Calibrate(rows, Grid({1}, {0.01}, {0.01}, {0.95}), CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 1, out, err));
}

void TestEmptyGridDimensionRefused() {
    std::vector<DsbRow> store = GroupStore({"S01", "S02", "S03"});
    const std::vector<const DsbRow*> rows = Ptrs(store);
    CalibrationResult out;
    std::string err;
    CHECK(!Calibrate(rows, Grid({}, {0.01}, {0.01}, {0.95}), CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 1, out, err));
    CHECK(!Calibrate(rows, Grid({1}, {}, {0.01}, {0.95}), CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 1, out, err));
    CHECK(!Calibrate(rows, Grid({1}, {0.01}, {}, {0.95}), CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 1, out, err));
    CHECK(!Calibrate(rows, Grid({1}, {0.01}, {0.01}, {}), CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 1, out, err));
}

// Two bases, all descriptors equal. Leave-one-base-out trains on ONE base, so minBases = 2 makes every training
// cluster T2 and nothing is skipped: 4 T2 rows, skipRate 0. If a fold leaked its held base into training, the single
// cluster would hold both bases, be T0 (gain 0.001 <= 0.01) and skip the held rows.
void TestFoldCannotUseItsOwnHeldBase() {
    std::vector<DsbRow> store{MakeRow("S01", 0.0f), MakeRow("S01", 0.0f), MakeRow("S02", 0.0f), MakeRow("S02", 0.0f)};
    const std::vector<const DsbRow*> rows = Ptrs(store);
    CalibrationResult out;
    std::string err;
    CHECK(Calibrate(rows, Grid({1}, {0.01}, {0.01}, {0.95}), CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 1, out, err));
    CHECK(out.rows.size() == 1);
    if (out.rows.size() == 1) {
        CHECK(out.rows[0].t0 == 0 && out.rows[0].t1 == 0 && out.rows[0].t2 == 4);
        CHECK(out.rows[0].skipRate == 0.0);
        CHECK(out.rows[0].feasible);
    }
    CHECK(out.anyFeasible);
}

// Three bases, every row gain 0.001. Each fold trains on two bases: one cluster (k = 1) is T0 and skips all six rows.
// Regret per row 100/99.9 - 1 both pooled and per fold.
void TestAllSkippedHandComputed() {
    std::vector<DsbRow> store = GroupStore({"S01", "S02", "S03"});
    const std::vector<const DsbRow*> rows = Ptrs(store);
    CalibrationResult out;
    std::string err;
    CHECK(Calibrate(rows, Grid({1}, {0.01}, {0.01}, {0.95}), CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 1, out, err));
    CHECK(out.rows.size() == 1);
    if (out.rows.size() == 1) {
        const double expected = kStaticRay / kWinnerRay - 1.0;
        CHECK(out.rows[0].t0 == 6 && out.rows[0].t1 == 0 && out.rows[0].t2 == 0);
        CHECK(std::fabs(out.rows[0].skipRate - 1.0) <= 1e-12);
        CHECK(std::fabs(out.rows[0].pooledRegret - expected) <= 1e-9);
        CHECK(std::fabs(out.rows[0].worstFoldRegret - expected) <= 1e-9);
        CHECK(out.rows[0].feasible);
    }
    CHECK(out.anyFeasible && out.chosen.k == 1 && out.chosen.skipRate == 1.0);
}

// Regret of 0.001 is above 0.0001, so every setting that skips anything is infeasible.
void TestNothingFeasible() {
    std::vector<DsbRow> store = GroupStore({"S01", "S02", "S03"});
    const std::vector<const DsbRow*> rows = Ptrs(store);
    CalibrationConstraint strict;
    strict.pooledRegretMax = 0.0001;
    CalibrationResult out;
    std::string err;
    CHECK(Calibrate(rows, Grid({1}, {0.01}, {0.01}, {0.95}), strict, KMeansConfig{}, BaseTh(), 1, out, err));
    CHECK(out.rows.size() == 1);
    if (out.rows.size() == 1) {
        CHECK(out.rows[0].skipRate == 1.0);
        CHECK(!out.rows[0].feasible);
    }
    CHECK(!out.anyFeasible);
}

// Under the strict constraint the sg = 0.01 setting skips everything (T0) but is infeasible. sg = 0.0005 skips nothing
// (gain 0.001 > 0.0005) and is feasible, so it is the chosen one despite the lower skip rate. paramRegretMax = -1 rules
// out T1: candidate 0 is a Stage A id and the winner, so its regret is 0 and it would otherwise qualify.
void TestChosenIsHighestFeasibleSkipRate() {
    std::vector<DsbRow> store = GroupStore({"S01", "S02", "S03"});
    const std::vector<const DsbRow*> rows = Ptrs(store);
    CalibrationConstraint strict;
    strict.pooledRegretMax = 0.0001;
    CalibrationResult out;
    std::string err;
    CHECK(Calibrate(rows, Grid({1}, {0.0005, 0.01}, {-1.0}, {0.95}), strict, KMeansConfig{}, BaseTh(), 1, out, err));
    CHECK(out.rows.size() == 2);
    CHECK(out.anyFeasible);
    CHECK(out.chosen.th.staticGainMax == 0.0005);
    CHECK(out.chosen.skipRate == 0.0);
    CHECK(out.chosen.feasible);
}

// k = 2 and k = 1 both skip everything under the default constraints, so the tie goes to the smaller k even though
// k = 2 comes first in the grid. Groups X and Y are separated, so k = 2 finds them and every cluster keeps 2 bases.
void TestTieTakesSmallerK() {
    std::vector<DsbRow> store = GroupStore({"S01", "S02", "S03"});
    const std::vector<const DsbRow*> rows = Ptrs(store);
    CalibrationResult out;
    std::string err;
    CHECK(Calibrate(rows, Grid({2, 1}, {0.01}, {0.01}, {0.95}), CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 1, out, err));
    CHECK(out.rows.size() == 2);
    if (out.rows.size() == 2) {
        CHECK(out.rows[0].k == 2 && out.rows[1].k == 1);
        CHECK(out.rows[0].t0 == 6 && out.rows[1].t0 == 6);
        CHECK(out.rows[0].feasible && out.rows[1].feasible);
    }
    CHECK(out.anyFeasible && out.chosen.k == 1);
}

// k larger than a fold's training rows is recorded as infeasible, not as an error.
void TestKLargerThanFoldIsInfeasible() {
    std::vector<DsbRow> store = GroupStore({"S01", "S02", "S03"});   // a fold trains on 4 rows
    const std::vector<const DsbRow*> rows = Ptrs(store);
    CalibrationResult out;
    std::string err;
    CHECK(Calibrate(rows, Grid({1, 100}, {0.01}, {0.01}, {0.95}), CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 1, out, err));
    CHECK(out.rows.size() == 2);
    if (out.rows.size() == 2) {
        CHECK(out.rows[0].feasible);
        CHECK(!out.rows[1].feasible);
        CHECK(out.rows[1].t2 == 6 && out.rows[1].skipRate == 0.0);
    }
    CHECK(out.anyFeasible && out.chosen.k == 1);
}

// Four bases, eight rows, a grid with 8 settings. threads 1, 4 and 0 (treated as 1) must agree on every field.
void TestThreadsGiveIdenticalResult() {
    std::vector<DsbRow> store = GroupStore({"S01", "S02", "S03", "S04"});
    const std::vector<const DsbRow*> rows = Ptrs(store);
    const CalibrationGrid grid = Grid({1, 2}, {0.005, 0.01}, {0.01}, {0.9, 0.95});
    CalibrationResult a, b, c;
    std::string err;
    CHECK(Calibrate(rows, grid, CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 1, a, err));
    CHECK(Calibrate(rows, grid, CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 4, b, err));
    CHECK(Calibrate(rows, grid, CalibrationConstraint{}, KMeansConfig{}, BaseTh(), 0, c, err));
    CHECK(a.rows.size() == 8 && b.rows.size() == a.rows.size() && c.rows.size() == a.rows.size());
    if (a.rows.size() == b.rows.size() && a.rows.size() == c.rows.size()) {
        for (std::size_t i = 0; i < a.rows.size(); ++i) {
            CHECK(SameRow(a.rows[i], b.rows[i]));
            CHECK(SameRow(a.rows[i], c.rows[i]));
        }
    }
    CHECK(a.anyFeasible == b.anyFeasible && a.anyFeasible == c.anyFeasible);
    CHECK(SameRow(a.chosen, b.chosen) && SameRow(a.chosen, c.chosen));
}

void TestFitFinalGate() {
    std::vector<DsbRow> store = GroupStore({"S01", "S02", "S03"});
    const std::vector<const DsbRow*> rows = Ptrs(store);
    GateThresholds th = BaseTh();
    th.radiusQuantile = 0.95;

    KbgModel forced;
    std::string err;
    CHECK(FitFinalGate(rows, 1, th, KMeansConfig{}, true, forced, err));
    CHECK(forced.clusters.size() == 1 && forced.centroids.size() == 1);
    if (forced.clusters.size() == 1) {
        CHECK(forced.clusters[0].tier == Tier::RunModel);
        CHECK(forced.clusters[0].candidateId == kStaticCandidateId);
        CHECK(forced.clusters[0].rows == 6 && forced.clusters[0].bases == 3);
    }

    // Same fit without forcing: the one cluster has gain 0.001 <= 0.01 and three bases, so it is T0.
    KbgModel normal;
    CHECK(FitFinalGate(rows, 1, th, KMeansConfig{}, false, normal, err));
    CHECK(normal.clusters.size() == 1);
    if (normal.clusters.size() == 1) CHECK(normal.clusters[0].tier == Tier::ReuseStatic);
}

} // namespace

int main() {
    TestSelectTrainRows();
    TestFewerThanTwoBasesRefused();
    TestEmptyGridDimensionRefused();
    TestFoldCannotUseItsOwnHeldBase();
    TestAllSkippedHandComputed();
    TestNothingFeasible();
    TestChosenIsHighestFeasibleSkipRate();
    TestTieTakesSmallerK();
    TestKLargerThanFoldIsInfeasible();
    TestThreadsGiveIdenticalResult();
    TestFitFinalGate();
    std::printf("test_gate_calibration: %d checks, %d failed\n", g_checks, g_fail);
    return g_fail == 0 ? 0 : 1;
}
