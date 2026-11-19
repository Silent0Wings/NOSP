// Tests for Gate D (nosp::spatial::RunDepthAudit) and PairPruner (backlog
// partitioner-gradient-algorithm-depth, sub-tasks gate-d-depth-audit and
// pair-pruner; plan HTP rows depth_audit_rules, greedy_fixture,
// fit_on_train_only).
//
// Every expected number is computed by hand from the cost tables below.

#include "nosp/spatial/DepthAudit.hpp"
#include "nosp/spatial/PairPruner.hpp"

#include <cmath>
#include <limits>
#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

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

#define CHECK_NEAR(a, b, eps)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        const double _a = (a), _b = (b);                                             \
        if (!(std::fabs(_a - _b) <= (eps))) {                                        \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s = %.9f, expected %.9f\n", __FILE__, \
                         __LINE__, #a, _a, _b);                                      \
        }                                                                            \
    } while (0)

// Two entrants (ids 1 and 3), two rungs each. Slots: 0 = e1 r0 (default),
// 1 = e1 r1, 2 = e3 r0 (default), 3 = e3 r1.
DepthAuditInput MakeInput(std::vector<DepthAuditCell> cells) {
    DepthAuditInput in;
    in.name = "hand";
    in.workload = GradientWorkload::RayTraversal;
    in.slots = {
        { 1, 0, true, 100 }, { 1, 1, false, 200 }, { 3, 0, true, 300 }, { 3, 1, false, 400 },
    };
    in.cells = std::move(cells);
    return in;
}

DepthAuditCell Cell(std::int32_t level, std::uint32_t pose, std::vector<double> cost) {
    DepthAuditCell c;
    c.depthLevel = level;
    c.poseId = pose;
    c.cost = std::move(cost);
    return c;
}

// Per-level construction: 100 cells of cost 100 on the best fixed pair, with the
// last cell dropping to `special` when a different rung is used.
//   slot0 (e1 r0): 100 everywhere  -> best fixed rung of e1 (total smallest)
//   slot1 (e1 r1): 200 everywhere except one cell that costs `special`
// Pair oracle (a) = 99*100 + special; (b) = 100*100 -> gain = 1 - a/b.
std::vector<DepthAuditCell> LevelCells(std::int32_t level, std::uint32_t basePose, double special) {
    std::vector<DepthAuditCell> cells;
    for (std::uint32_t i = 0; i < 100; ++i) {
        const double s1 = (i == 0) ? special : 200.0;
        cells.push_back(Cell(level, basePose + i, { 100.0, s1, 500.0, 500.0 }));
    }
    return cells;
}

void TestRowsAndFixedRungSufficeVerdict() {
    // Level 0: cell A prefers e1 r0 (10), cell B prefers e1 r1 (10).
    // Level 1: both prefer e3 r0 (20 / 30).
    auto in = MakeInput({
        Cell(0, 0, { 10.0, 50.0, 40.0, 40.0 }),
        Cell(0, 1, { 50.0, 10.0, 40.0, 40.0 }),
        Cell(1, 2, { 30.0, 30.0, 20.0, 99.0 }),
        Cell(1, 3, { 30.0, 30.0, 30.0, 99.0 }),
    });
    const DepthAuditResult r = RunDepthAudit(in);
    CHECK(r.valid);
    CHECK(r.entrants.size() == 2);
    // Slot totals: s0 = 10+50+30+30 = 120, s1 = 50+10+30+30 = 120, s2 = 40+40+20+30 = 130,
    // s3 = 40+40+99+99. e1 best fixed rung: tie -> rung 0. e3: rung 0.
    CHECK(r.bestFixedRung[0] == 0);
    CHECK(r.bestFixedRung[1] == 0);
    CHECK(r.bestFixedPairSlot == 0);
    CHECK(r.rows.size() == 3); // two levels + pooled

    const DepthAuditRow& l0 = r.rows[0];
    CHECK(l0.depthLevel == 0 && l0.cells == 2);
    CHECK_NEAR(l0.costA, 20.0, 1e-9);   // 10 + 10
    CHECK_NEAR(l0.costB, 10.0 + 40.0, 1e-9); // cell A min(10,40)=10; cell B min(50,40)=40
    CHECK_NEAR(l0.costC, 50.0, 1e-9);   // default rungs = slots 0 and 2
    CHECK_NEAR(l0.costD, 60.0, 1e-9);   // slot 0 only: 10 + 50
    CHECK_NEAR(l0.gainDepthPct, 100.0 * (1.0 - 20.0 / 50.0), 1e-9);
    CHECK(l0.reachesThreshold);
    // (e) e1: cell B's best rung is 1 != 0 -> 1 of 2 cells. e3: ties -> 0.
    CHECK_NEAR(l0.spread[0], 0.5, 1e-12);
    CHECK_NEAR(l0.spread[1], 0.0, 1e-12);

    const DepthAuditRow& l1 = r.rows[1];
    CHECK_NEAR(l1.costA, 20.0 + 30.0, 1e-9);
    CHECK_NEAR(l1.costB, 50.0, 1e-9);
    CHECK_NEAR(l1.gainDepthPct, 0.0, 1e-9);
    CHECK(!l1.reachesThreshold);

    const DepthAuditRow& pooled = r.rows[2];
    CHECK(pooled.depthLevel == kPooledDepthLevel);
    CHECK(pooled.cells == 4);
    CHECK_NEAR(pooled.costA, 70.0, 1e-9);
    CHECK(!pooled.reachesThreshold); // the pooled row never counts as a level

    CHECK(r.levelsReachingThreshold == 1);
    CHECK(!r.depthWorthLearning);
    CHECK(r.verdict == "fixed rungs suffice");
}

void TestWorthLearningAndBoundary() {
    // Exactly 1 % on 2 levels -> worth learning (>=). special = 0 would be a
    // 1 % gain: a = 99*100 + 0 -> no; use special so a = 9900 + 0... choose
    // special = 0 -> a = 9900, b = 10000, gain exactly 1.0 %.
    {
        std::vector<DepthAuditCell> cells = LevelCells(0, 0, 0.0);
        const std::vector<DepthAuditCell> l1 = LevelCells(1, 1000, 0.0);
        cells.insert(cells.end(), l1.begin(), l1.end());
        const auto in = MakeInput(cells);
        const DepthAuditResult r = RunDepthAudit(in);
        CHECK_NEAR(r.rows[0].gainDepthPct, 1.0, 1e-9);
        CHECK_NEAR(r.rows[1].gainDepthPct, 1.0, 1e-9);
        CHECK(r.rows[0].reachesThreshold && r.rows[1].reachesThreshold);
        CHECK(r.levelsReachingThreshold == 2);
        CHECK(r.depthWorthLearning);
        CHECK(r.verdict == "depth worth learning");
    }
    // Exactly 1 % on only ONE level (the other 0.9 %) -> fixed rungs suffice.
    {
        std::vector<DepthAuditCell> cells = LevelCells(0, 0, 0.0);
        // special = 1 -> a = 9901, gain = 0.99 %.
        const std::vector<DepthAuditCell> l1 = LevelCells(1, 1000, 1.0);
        cells.insert(cells.end(), l1.begin(), l1.end());
        const DepthAuditResult r = RunDepthAudit(MakeInput(cells));
        CHECK(r.rows[0].reachesThreshold);
        CHECK(!r.rows[1].reachesThreshold);
        CHECK_NEAR(r.rows[1].gainDepthPct, 0.99, 1e-9);
        CHECK(r.levelsReachingThreshold == 1);
        CHECK(!r.depthWorthLearning);
        CHECK(r.verdict == "fixed rungs suffice");
    }
    // 1 % on two levels but pooled-only gain does not substitute for levels.
    {
        std::vector<DepthAuditCell> cells = LevelCells(0, 0, 0.0);
        const DepthAuditResult r = RunDepthAudit(MakeInput(cells));
        CHECK(r.levelsReachingThreshold == 1);
        CHECK(!r.depthWorthLearning);
    }
}

constexpr double kInfCost = std::numeric_limits<double>::infinity();

// A cell where every entrant's fixed slot is rejected (+inf) must leave ALL of
// A/B/C/D, not only the infinite ones: before the fix X added 10 to A and 0 to B.
//   X = {inf, 10, inf, inf}: (b) = inf -> skipped.
//   Y = {100, inf, 500, 500}: makes slot 1's total inf too, so e1 stays on slot 0.
//   A = 99*100 + 0 (special) + 100 (Y) = 10000; B = 100*100 + 100 = 10100.
void TestNonFiniteCellsSkippedConsistently() {
    std::vector<DepthAuditCell> cells = LevelCells(0, 0, 0.0);
    cells.push_back(Cell(0, 500, { kInfCost, 10.0, kInfCost, kInfCost }));
    cells.push_back(Cell(0, 501, { 100.0, kInfCost, 500.0, 500.0 }));
    const DepthAuditResult r = RunDepthAudit(MakeInput(cells));
    const DepthAuditRow* level0 = nullptr;
    for (const DepthAuditRow& row : r.rows) {
        if (row.depthLevel == 0) level0 = &row;
    }
    CHECK(level0 != nullptr);
    if (level0) {
        CHECK(level0->cellsSkippedNonFinite == 1u);
        CHECK(level0->cells == 101u);
        CHECK_NEAR(level0->costA, 10000.0, 1e-9);
        CHECK_NEAR(level0->costB, 10100.0, 1e-9);
    }
}

void TestEmittersAndDegenerate() {
    const auto in = MakeInput({ Cell(0, 0, { 10.0, 50.0, 40.0, 40.0 }), Cell(1, 1, { 1.0, 2.0, 3.0, 4.0 }) });
    const DepthAuditResult r = RunDepthAudit(in);
    const std::string md = DepthAuditMarkdown(in, r);
    const std::string js = DepthAuditJson(in, r);
    CHECK(md.find("Gate D") != std::string::npos);
    CHECK(md.find("fixed rungs suffice") != std::string::npos);
    CHECK(md.find("pooled") != std::string::npos);
    CHECK(js.find("\"verdict\": \"fixed rungs suffice\"") != std::string::npos);
    CHECK(js.find("\"cost_a\"") != std::string::npos);

    // Mismatched / all-infinite cells are skipped; no usable cell -> invalid.
    DepthAuditInput bad = MakeInput({ Cell(0, 0, { 1.0 }),
                                      Cell(0, 1, { INFINITY, INFINITY, INFINITY, INFINITY }) });
    const DepthAuditResult rb = RunDepthAudit(bad);
    CHECK(!rb.valid);
    CHECK(!rb.depthWorthLearning);
    CHECK(DepthAuditMarkdown(bad, rb).find("no usable cells") != std::string::npos);
}

// ---------------------------------------------------------------------------
// Pair pruner
// ---------------------------------------------------------------------------

// 6 cells x 4 slots; oracle per cell = min. tolerance 1 %.
//        s0   s1   s2   s3
//  c0    10   99   99   50
//  c1    10   99   99   50
//  c2    10   99   20   99     (s0 does NOT cover: 10 is oracle? no -> oracle=10)
//  c3    99   10   99   99
//  c4    99   10   99   99
//  c5    99   99   99   10
// oracle: 10 everywhere. Covering sets: s0 = {c0,c1,c2}, s1 = {c3,c4}, s2 = {}, s3 = {c5}.
const std::vector<double> kCosts = {
    10, 99, 99, 50,
    10, 99, 99, 50,
    10, 99, 20, 99,
    99, 10, 99, 99,
    99, 10, 99, 99,
    99, 99, 99, 10,
};
const std::vector<std::size_t> kMem = { 1000, 2000, 4000, 8000 };

PairCostTable Table() {
    PairCostTable t;
    t.costs = kCosts;
    t.cellCount = 6;
    t.slotCount = 4;
    t.slotMemoryBytes = kMem;
    return t;
}

void TestGreedyFixture() {
    const std::vector<std::uint32_t> all = { 0, 1, 2, 3, 4, 5 };
    const PruneResult r = PrunePairs(Table(), all, 0.01f, 64);
    // Greedy: s0 (3 cells), then s1 (2), then s3 (1); s2 never covers; stops at full cover.
    CHECK(r.keptSlots.size() == 3);
    CHECK(r.keptSlots[0] == 0 && r.keptSlots[1] == 1 && r.keptSlots[2] == 3);
    CHECK(r.curve.size() == 3);
    CHECK_NEAR(r.curve[0].coverage, 3.0 / 6.0, 1e-6);
    CHECK_NEAR(r.curve[1].coverage, 5.0 / 6.0, 1e-6);
    CHECK_NEAR(r.curve[2].coverage, 1.0, 1e-6);
    CHECK(r.curve[0].memoryBytes == 1000);
    CHECK(r.curve[1].memoryBytes == 3000);
    CHECK(r.curve[2].memoryBytes == 11000);
    for (std::size_t i = 1; i < r.curve.size(); ++i) {
        CHECK(r.curve[i].coverage >= r.curve[i - 1].coverage);
        CHECK(r.curve[i].memoryBytes >= r.curve[i - 1].memoryBytes);
        CHECK(r.curve[i].meanRegret <= r.curve[i - 1].meanRegret + 1e-6f);
        CHECK(r.curve[i].k == r.curve[i - 1].k + 1);
    }
    // Regret after k=1: cells c3,c4,c5 keep 99 -> 8.9 each; c0..c2 = 0 -> mean 8.9/2.
    CHECK_NEAR(r.curve[0].meanRegret, (3 * 8.9) / 6.0, 1e-5);
    CHECK_NEAR(r.curve[2].meanRegret, 0.0, 1e-6);
    CHECK(r.fullCoverageK.has_value() && *r.fullCoverageK == 3);
    CHECK(r.fitCells == 6);
    CHECK(r.kneeK >= 1 && r.kneeK <= 3);

    // kMax caps the curve.
    const PruneResult capped = PrunePairs(Table(), all, 0.01f, 2);
    CHECK(capped.keptSlots.size() == 2);
    CHECK(!capped.fullCoverageK.has_value());

    // Tolerance widens coverage: at 100 % tolerance cost 20 covers a cell with oracle 10.
    const PruneResult wide = PrunePairs(Table(), all, 1.0f, 64);
    CHECK(wide.keptSlots.size() == 3); // s2 now covers c2 only; s0 still wins first
}

void TestKneeOnKnownCurve() {
    // 8 slots, 10 cells: slot k covers exactly the cells in group k, with group
    // sizes 5,2,1,1,1 -> coverage 0.5,0.7,0.8,0.9,1.0; steep early, flat late.
    const std::uint32_t cells = 10, slots = 5;
    const std::uint32_t groupOf[10] = { 0, 0, 0, 0, 0, 1, 1, 2, 3, 4 };
    std::vector<double> costs(cells * slots, 100.0);
    for (std::uint32_t c = 0; c < cells; ++c) costs[c * slots + groupOf[c]] = 10.0;
    PairCostTable t;
    t.costs = costs;
    t.cellCount = cells;
    t.slotCount = slots;
    std::vector<std::uint32_t> idx(cells);
    for (std::uint32_t i = 0; i < cells; ++i) idx[i] = i;
    const PruneResult r = PrunePairs(t, idx);
    CHECK(r.curve.size() == 5);
    CHECK_NEAR(r.curve[0].coverage, 0.5, 1e-6);
    CHECK_NEAR(r.curve[4].coverage, 1.0, 1e-6);
    // Normalized chord distance peaks at k = 2 (x=0.25, y=0.4 vs chord 0.25) ... k=2: 0.4-0.25;
    // k=3: 0.6-0.5=0.1 ... verify by recomputing the Kneedle input.
    CHECK(r.kneeK == 2);
}

void TestFitOnTrainOnly() {
    // Fit on cells {0,1,2} only. The held-out cells c3..c5 must not influence
    // anything: changing their costs leaves the result bit-identical.
    const std::vector<std::uint32_t> train = { 0, 1, 2 };
    const PruneResult a = PrunePairs(Table(), train, 0.01f, 64);
    CHECK(a.keptSlots.size() == 1 && a.keptSlots[0] == 0);
    CHECK(a.fitCells == 3);
    CHECK(a.fullCoverageK.has_value() && *a.fullCoverageK == 1);

    std::vector<double> altered = kCosts;
    for (std::size_t c = 3; c < 6; ++c) {
        for (std::size_t s = 0; s < 4; ++s) altered[c * 4 + s] = (s == 2) ? 1.0 : 1e6;
    }
    PairCostTable t2 = Table();
    t2.costs = altered;
    const PruneResult b = PrunePairs(t2, train, 0.01f, 64);
    CHECK(b.keptSlots == a.keptSlots);
    CHECK(b.curve.size() == a.curve.size());
    CHECK(b.curve[0].coverage == a.curve[0].coverage);
    CHECK(b.curve[0].meanRegret == a.curve[0].meanRegret);

    // Held-out quality of the train-fit subset is measured separately and is worse.
    const std::vector<std::uint32_t> held = { 3, 4, 5 };
    const SubsetEvaluation ev = EvaluatePairSubset(Table(), a.keptSlots, held, 0.01f);
    CHECK(ev.cells == 3);
    CHECK_NEAR(ev.coverage, 0.0, 1e-9);
    CHECK_NEAR(ev.oracleCost, 30.0, 1e-9);
    CHECK_NEAR(ev.subsetCost, 297.0, 1e-9);
    CHECK(ev.memoryBytes == 1000);

    // Invalid inputs throw.
    bool threw = false;
    try {
        (void)PrunePairs(Table(), std::vector<std::uint32_t>{}, 0.01f, 8);
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);
    threw = false;
    try {
        (void)PrunePairs(Table(), std::vector<std::uint32_t>{ 6 }, 0.01f, 8);
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);
}

} // namespace

int main() {
    TestRowsAndFixedRungSufficeVerdict();
    TestWorthLearningAndBoundary();
    TestEmittersAndDegenerate();
    TestNonFiniteCellsSkippedConsistently();
    TestGreedyFixture();
    TestKneeOnKnownCurve();
    TestFitOnTrainOnly();
    std::printf("gate_d_and_pruner: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
