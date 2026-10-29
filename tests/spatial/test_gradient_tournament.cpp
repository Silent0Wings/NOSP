// Tests for nosp::spatial::RunGate1 (backlog partitioner-gradient, sub-task
// gate1-tournament; HTP `U`: "tournament rules on a hand table").
// Every expected number below is computed by hand from the counts in the table:
// costs use ct = cn = 1 and ci = co = 0, so a cell's cost IS its node-test count.

#include "nosp/spatial/GradientTournament.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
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

GradientConfig UnitCosts() {
    GradientConfig g{};
    g.ct = 1.0;
    g.ci = 0.0;
    g.cn = 1.0;
    g.co = 0.0;
    return g;
}

/// One pose, one cell, two slots. `ray0/ray1` and `cull0/cull1` are the per-slot
/// node-test counts; labels are derived the way the labeler does (argmin, ties to
/// the lower slot).
GradientPoseRecord Pose(std::uint8_t level, std::uint32_t poseId, std::uint64_t ray0,
                        std::uint64_t ray1, std::uint64_t cull0, std::uint64_t cull1,
                        std::uint64_t cullOverhead = 0) {
    GradientPoseRecord r{};
    r.depthLevel = level;
    r.poseId = poseId;
    r.counts.resize(2);
    r.counts[0].rayNodeTests = ray0;
    r.counts[1].rayNodeTests = ray1;
    r.counts[0].cullNodeTests = cull0;
    r.counts[1].cullNodeTests = cull1;
    r.overhead.resize(1);
    r.overhead[0].cullNodeTests = cullOverhead;
    r.ray.resize(1);
    r.cull.resize(1);
    r.ray[0].winner = (ray1 < ray0) ? 1 : 0;
    r.ray[0].oracleCost = static_cast<double>(ray1 < ray0 ? ray1 : ray0);
    r.cull[0].winner = (cull1 < cull0) ? 1 : 0;
    r.cull[0].oracleCost = static_cast<double>((cull1 < cull0 ? cull1 : cull0) + cullOverhead);
    return r;
}

TournamentVariant Variant(const char* name, const std::vector<GradientPoseRecord>& records,
                          std::size_t memoryBytes) {
    TournamentVariant v{};
    v.name = name;
    v.cellCount = 1;
    v.slotCount = 2;
    v.memoryBytes = memoryBytes;
    v.records = records;
    v.config = UnitCosts();
    return v;
}

const TournamentRow* FindRow(const Gate1Result& r, const std::string& variant,
                             GradientWorkload w, std::int32_t level) {
    for (const TournamentRow& row : r.rows) {
        if (row.variant == variant && row.workload == w && row.depthLevel == level) return &row;
    }
    return nullptr;
}

const PairOutcome* FindOutcome(const Gate1Result& r, const std::string& variant,
                               GradientWorkload w) {
    for (const PairOutcome& o : r.outcomes) {
        if (o.variant == variant && o.workload == w) return &o;
    }
    return nullptr;
}

// Ray: slot 0 always cheapest (100 vs 110) -> oracle == global best -> 0 % everywhere.
// Cull, variant A: level 0 slot 1 wins (90 vs 100), level 1 slot 0 wins (100 vs 120).
//   pooled per slot: slot0 = 400, slot1 = 420 -> global best slot 0;
//   oracle = 90 + 90 + 100 + 100 = 380 -> pooled 1 - 380/400 = 5 %;
//   level 0: 1 - 180/200 = 10 %; level 1: 0 %.
std::vector<GradientPoseRecord> TableA() {
    return { Pose(0, 0, 100, 110, 100, 90), Pose(0, 1, 100, 110, 100, 90),
             Pose(1, 2, 100, 110, 100, 120), Pose(1, 3, 100, 110, 100, 120) };
}

// Variant B: like A but level 0 slot 1 only wins by 2 (98): pooled 1 - 396/400 = 1 %,
// level 0: 1 - 196/200 = 2 % (>= the 1 % threshold -> not NOTHING TO LEARN).
std::vector<GradientPoseRecord> TableB() {
    return { Pose(0, 0, 100, 110, 100, 98), Pose(0, 1, 100, 110, 100, 98),
             Pose(1, 2, 100, 110, 100, 120), Pose(1, 3, 100, 110, 100, 120) };
}

void TestHandTableRowsAndRules() {
    const auto a = TableA();
    const auto b = TableB();
    const TournamentVariant vs[] = { Variant("A", a, 1000), Variant("B", b, 1000) };
    const Gate1Result r = RunGate1(vs);

    // 2 variants x 2 workloads x (pooled + 2 levels) rows, 4 outcomes.
    CHECK(r.rows.size() == 12u);
    CHECK(r.outcomes.size() == 4u);

    const TournamentRow* aPooled = FindRow(r, "A", GradientWorkload::FrustumCulling, kPooledDepthLevel);
    const TournamentRow* aL0 = FindRow(r, "A", GradientWorkload::FrustumCulling, 0);
    const TournamentRow* aL1 = FindRow(r, "A", GradientWorkload::FrustumCulling, 1);
    CHECK(aPooled && aL0 && aL1);
    if (aPooled && aL0 && aL1) {
        CHECK(aPooled->globalBestSlot == 0);
        CHECK_NEAR(aPooled->globalBestCost, 400.0, 1e-9);
        CHECK_NEAR(aPooled->oracleCost, 380.0, 1e-9);
        CHECK_NEAR(aPooled->netGainPct, 5.0, 1e-9);
        CHECK_NEAR(aPooled->grossGainPct, 5.0, 1e-9);  // no overhead -> gross == net
        CHECK_NEAR(aL0->netGainPct, 10.0, 1e-9);
        CHECK_NEAR(aL1->netGainPct, 0.0, 1e-9);
        // view dependence: 2 of 4 cells pick slot 1 != global best; per level 1.0 / 0.0.
        CHECK_NEAR(aPooled->viewDependenceIndex, 0.5, 1e-12);
        CHECK_NEAR(aL0->viewDependenceIndex, 1.0, 1e-12);
        CHECK_NEAR(aL1->viewDependenceIndex, 0.0, 1e-12);
        // flat: level-1 cells (oracle == global best) are flat, level-0 cells (10 %) are not.
        CHECK_NEAR(aPooled->flatShare, 0.5, 1e-12);
        CHECK(aPooled->poses == 4u && aL0->poses == 2u && aPooled->cells == 4u);
        CHECK(aPooled->memoryBytes == 1000u);
    }

    const TournamentRow* bPooled = FindRow(r, "B", GradientWorkload::FrustumCulling, kPooledDepthLevel);
    const TournamentRow* bL0 = FindRow(r, "B", GradientWorkload::FrustumCulling, 0);
    CHECK(bPooled && bL0);
    if (bPooled && bL0) {
        CHECK_NEAR(bPooled->netGainPct, 1.0, 1e-9);
        CHECK_NEAR(bL0->netGainPct, 2.0, 1e-9);
    }

    // Rule 1: ray is 0 % on every level for both -> NOTHING TO LEARN; cull is not.
    const PairOutcome* aRay = FindOutcome(r, "A", GradientWorkload::RayTraversal);
    const PairOutcome* bRay = FindOutcome(r, "B", GradientWorkload::RayTraversal);
    const PairOutcome* aCull = FindOutcome(r, "A", GradientWorkload::FrustumCulling);
    const PairOutcome* bCull = FindOutcome(r, "B", GradientWorkload::FrustumCulling);
    CHECK(aRay && bRay && aCull && bCull);
    if (aRay && bRay && aCull && bCull) {
        CHECK(aRay->nothingToLearn && bRay->nothingToLearn);
        CHECK(!aCull->nothingToLearn && !bCull->nothingToLearn);
        // Rule 2: among the cull survivors the lowest pooled gain (B, 1 %) is dropped.
        CHECK(!aCull->dropped);
        CHECK(bCull->dropped);
        // Rule 2 ignores NOTHING TO LEARN pairs: no ray pair is marked dropped.
        CHECK(!aRay->dropped && !bRay->dropped);
    }
    // Rule 4: the only surviving workload is culling.
    CHECK(r.recommendation == "W_cull");
    CHECK(!r.allNothingToLearn);
}

void TestThresholdIsPerLevelNotPooled() {
    // Pooled 1 % but level 0 at 2 %: kept at threshold 1.5 % (a pooled-only rule
    // would call it NOTHING TO LEARN), NOTHING TO LEARN at 2.5 %.
    const auto b = TableB();
    const TournamentVariant vs[] = { Variant("B", b, 1) };
    const Gate1Result kept = RunGate1(vs, 1.5);
    const Gate1Result ntl = RunGate1(vs, 2.5);
    const PairOutcome* k = FindOutcome(kept, "B", GradientWorkload::FrustumCulling);
    const PairOutcome* n = FindOutcome(ntl, "B", GradientWorkload::FrustumCulling);
    CHECK(k && n);
    if (k && n) {
        CHECK(!k->nothingToLearn);
        CHECK(n->nothingToLearn);
        // A lone variant is never dropped by rule 2 (nothing to compare against).
        CHECK(!k->dropped);
    }
    CHECK(kept.recommendation == "W_cull");
    CHECK(ntl.allNothingToLearn);
    CHECK(ntl.recommendation == "none");
}

void TestTieDropsHigherMemory() {
    // B and C have identical tables (1 % pooled); C uses more memory -> C is dropped,
    // B survives; A (5 %) is untouched. Only ONE variant is dropped per workload.
    const auto a = TableA();
    const auto b = TableB();
    const auto c = TableB();
    const TournamentVariant vs[] = { Variant("A", a, 1000), Variant("B", b, 2000),
                                     Variant("C", c, 3000) };
    const Gate1Result r = RunGate1(vs);
    const PairOutcome* aCull = FindOutcome(r, "A", GradientWorkload::FrustumCulling);
    const PairOutcome* bCull = FindOutcome(r, "B", GradientWorkload::FrustumCulling);
    const PairOutcome* cCull = FindOutcome(r, "C", GradientWorkload::FrustumCulling);
    CHECK(aCull && bCull && cCull);
    if (aCull && bCull && cCull) {
        CHECK(!aCull->dropped);
        CHECK(!bCull->dropped);
        CHECK(cCull->dropped);
    }
}

void TestAllNothingToLearn() {
    // Slot 0 cheapest everywhere under both workloads -> every pair 0 %.
    const std::vector<GradientPoseRecord> flat = { Pose(0, 0, 100, 110, 100, 110),
                                                   Pose(1, 1, 100, 110, 100, 110) };
    const TournamentVariant vs[] = { Variant("A", flat, 1), Variant("B", flat, 2) };
    const Gate1Result r = RunGate1(vs);
    CHECK(r.allNothingToLearn);
    CHECK(r.recommendation == "none");
    for (const PairOutcome& o : r.outcomes) {
        CHECK(o.nothingToLearn);
        CHECK(!o.dropped);
        CHECK_NEAR(o.pooledNetGainPct, 0.0, 1e-12);
    }
    const std::string md = Gate1Markdown(vs, r);
    CHECK(md.find("Every (variant, workload) pair is NOTHING TO LEARN") != std::string::npos);
    const std::string js = Gate1Json(vs, r);
    CHECK(js.find("\"allNothingToLearn\": true") != std::string::npos);
    CHECK(js.find("\"recommendation\": \"none\"") != std::string::npos);
}

void TestOverheadNetVsGrossAndBaseline() {
    // Variant D = table A with 5 overhead node tests per cell on culling.
    // Without a baseline the global best carries the overhead too:
    //   global = 4 * (100 + 5) = 420; oracle = 2*95 + 2*105 = 400 -> net 1 - 400/420;
    //   gross = 1 - 380/400 = 5 %.
    std::vector<GradientPoseRecord> d = TableA();
    for (GradientPoseRecord& rec : d) {
        rec.overhead[0].cullNodeTests = 5;
        rec.cull[0].oracleCost += 5.0;
    }
    const TournamentVariant noBase[] = { Variant("D", d, 1) };
    const Gate1Result r1 = RunGate1(noBase);
    const TournamentRow* p1 = FindRow(r1, "D", GradientWorkload::FrustumCulling, kPooledDepthLevel);
    CHECK(p1 != nullptr);
    if (p1) {
        CHECK_NEAR(p1->globalBestCost, 420.0, 1e-9);
        CHECK_NEAR(p1->oracleCost, 400.0, 1e-9);
        CHECK_NEAR(p1->netGainPct, 100.0 * (1.0 - 400.0 / 420.0), 1e-9);
        CHECK_NEAR(p1->grossGainPct, 5.0, 1e-9);
    }

    // With the whole-view baseline (table A, no overhead) the status quo pays no
    // overhead: global = 400, oracle (with D's overhead) = 400 -> net 0 %, gross 5 %.
    const auto a = TableA();
    TournamentVariant withBase = Variant("D", d, 1);
    withBase.baseline = a;
    withBase.baselineCellCount = 1;
    const TournamentVariant vs2[] = { withBase };
    const Gate1Result r2 = RunGate1(vs2);
    const TournamentRow* p2 = FindRow(r2, "D", GradientWorkload::FrustumCulling, kPooledDepthLevel);
    CHECK(p2 != nullptr);
    if (p2) {
        CHECK_NEAR(p2->globalBestCost, 400.0, 1e-9);
        CHECK_NEAR(p2->netGainPct, 0.0, 1e-9);
        CHECK_NEAR(p2->grossGainPct, 5.0, 1e-9);
    }
    // A mismatched baseline size is ignored (falls back to the variant's own cells).
    TournamentVariant badBase = Variant("D", d, 1);
    const std::vector<GradientPoseRecord> shortBase(a.begin(), a.begin() + 2);
    badBase.baseline = shortBase;
    const TournamentVariant vs3[] = { badBase };
    const Gate1Result r3 = RunGate1(vs3);
    const TournamentRow* p3 = FindRow(r3, "D", GradientWorkload::FrustumCulling, kPooledDepthLevel);
    CHECK(p3 != nullptr);
    if (p3) CHECK_NEAR(p3->globalBestCost, 420.0, 1e-9);
}

void TestEmptyAndDegenerateVariantsSkipped() {
    const std::vector<GradientPoseRecord> none;
    TournamentVariant empty = Variant("E", none, 1);
    const auto a = TableA();
    TournamentVariant zeroSlots = Variant("Z", a, 1);
    zeroSlots.slotCount = 0;
    const TournamentVariant vs[] = { empty, zeroSlots };
    const Gate1Result r = RunGate1(vs);
    CHECK(r.rows.empty());
    CHECK(r.outcomes.empty());
    // No outcomes at all is not "every pair is NOTHING TO LEARN".
    CHECK(!r.allNothingToLearn);
    CHECK(r.recommendation == "none");
}

} // namespace

int main() {
    TestHandTableRowsAndRules();
    TestThresholdIsPerLevelNotPooled();
    TestTieDropsHigherMemory();
    TestAllNothingToLearn();
    TestOverheadNetVsGrossAndBaseline();
    TestEmptyAndDegenerateVariantsSkipped();
    std::printf("gradient_tournament: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
