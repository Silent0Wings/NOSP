// Tests for nosp/spatial/DepthBudgetSweep.hpp (asymmetric-split-depth-experiment:
// far-share-diagnostic pre-gate, sweep-engine-and-cli grids + report, occlusion-pareto-readout).
// Pure functions on hand-built tables; no mesh, no builder. Own main(), PASS/FAIL.

#include "nosp/spatial/DepthBudgetSweep.hpp"

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

namespace sw = nosp::spatial::sweep;

namespace {

int g_fail = 0;
int g_checks = 0;

#define CHECK(cond)                                                                   \
    do {                                                                              \
        ++g_checks;                                                                   \
        if (!(cond)) {                                                                \
            ++g_fail;                                                                 \
            std::fprintf(stderr, "FAIL %s:%d  %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                             \
    } while (0)

bool Contains(const std::string& s, const char* needle) { return s.find(needle) != std::string::npos; }

void TestMedian() {
    CHECK(std::isnan(sw::Median({})));
    CHECK(sw::Median({ 3.0 }) == 3.0);
    CHECK(sw::Median({ 3.0, 1.0, 2.0 }) == 2.0);
    CHECK(sw::Median({ 4.0, 1.0, 2.0, 3.0 }) == 2.5);
    CHECK(sw::Median({ 1.0, std::nan(""), 5.0 }) == 3.0); // NaN ignored
}

void TestPreGate() {
    // bunny 0.15, contrast one 0.5, contrast two 0.19 -> pass (>= 1 contrast <= 0.2)
    auto v = sw::ComputePreGate({ { "bunny", 0.15, 48 }, { "elongated_diagonal", 0.5, 16 }, { "high_depth_complexity", 0.19, 16 } });
    CHECK(v.pass && v.bunnyOk && v.contrastOk);
    CHECK(Contains(v.text, "PASS") && Contains(v.text, "high_depth_complexity"));
    // boundary: exactly 0.2 passes
    v = sw::ComputePreGate({ { "bunny", 0.2, 1 }, { "x", 0.2, 1 } });
    CHECK(v.pass);
    // bunny fails
    v = sw::ComputePreGate({ { "bunny", 0.21, 48 }, { "x", 0.05, 16 } });
    CHECK(!v.pass && !v.bunnyOk && v.contrastOk);
    CHECK(Contains(v.text, "FAIL") && Contains(v.text, "occlusion does not leave the far side idle"));
    // no contrast mesh at all
    v = sw::ComputePreGate({ { "bunny", 0.01, 48 } });
    CHECK(!v.pass && v.bunnyOk && !v.contrastOk);
    // contrast fails
    v = sw::ComputePreGate({ { "bunny", 0.1, 48 }, { "a", 0.3, 16 }, { "b", 0.9, 16 } });
    CHECK(!v.pass);
    // NaN median never passes
    v = sw::ComputePreGate({ { "bunny", std::nan(""), 0 }, { "a", 0.1, 16 } });
    CHECK(!v.pass && !v.bunnyOk);
    // empty
    CHECK(!sw::ComputePreGate({}).pass);
    // json carries the verdict and parses as plain text
    const std::string j = sw::PreGateJson(sw::ComputePreGate({ { "bunny", 0.15, 48 }, { "a", 0.1, 16 } }));
    CHECK(Contains(j, "\"pass\": true") && Contains(j, "\"mesh\": \"bunny\"") && Contains(j, "0.150000"));
    CHECK(Contains(sw::PreGateJson(sw::ComputePreGate({ { "bunny", std::nan(""), 0 } })), "null"));
}

void TestFarShareCsv() {
    const std::string a = "mesh,pose_index,far_share\nbunny,0,0.1\nbunny,1,0.3\nbunny,2,0.2\n";
    const std::string b = "mesh,pose_index,far_share\nhigh,0,0.4\nhigh,1,\r\nhigh,2,0.6\r\n";
    const auto m = sw::FarShareMedians({ a, b });
    CHECK(m.size() == 2);
    CHECK(m[0].mesh == "bunny" && std::fabs(m[0].median - 0.2) < 1e-12 && m[0].views == 3);
    CHECK(m[1].mesh == "high" && std::fabs(m[1].median - 0.5) < 1e-12 && m[1].views == 2); // blank skipped
    CHECK(sw::FarShareMedians({ "garbage\n1,2\n" }).empty());
}

void TestGrids() {
    const auto a = sw::EnumerateModeA();
    CHECK(a.size() == 16);
    CHECK(a.front() == (sw::GridPoint{ 0, 0, 0 }) && a[1] == (sw::GridPoint{ 0, 0, 1 }) && a.back() == (sw::GridPoint{ 0, 3, 3 }));
    const auto b = sw::EnumerateModeB();
    CHECK(b.size() == 36 + 16);
    CHECK(b[0] == (sw::GridPoint{ 0, 1, 1 }) && b[35] == (sw::GridPoint{ 0, 32, 32 }));
    CHECK(b[36] == (sw::GridPoint{ 1, 4, 4 }) && b.back() == (sw::GridPoint{ 1, 48, 48 }));
    int diagLeaf = 0, diagDepth = 0;
    for (const auto& p : b) {
        if (p.nearParam == p.farParam) (p.kind == 0 ? diagLeaf : diagDepth)++;
        CHECK(p.kind == 0 ? (p.nearParam >= 1 && p.nearParam <= 32) : (p.nearParam >= 4 && p.nearParam <= 48));
    }
    CHECK(diagLeaf == 6 && diagDepth == 4);
    // uniqueness
    for (std::size_t i = 0; i < b.size(); ++i)
        for (std::size_t j = i + 1; j < b.size(); ++j) CHECK(!(b[i] == b[j]));
    // roles
    CHECK(std::string(sw::ModeBRole(0, 4, 4)) == "symmetric");
    CHECK(std::string(sw::ModeBRole(0, 4, 16)) == "coarse_far");
    CHECK(std::string(sw::ModeBRole(0, 16, 4)) == "coarse_near");
    CHECK(std::string(sw::ModeBRole(1, 48, 8)) == "coarse_far");
    CHECK(std::string(sw::ModeBRole(1, 8, 48)) == "coarse_near");
}

void TestNodeRef() {
    CHECK(sw::PickNodeRef({ 100, 200, 400 }, 202) == 1);
    CHECK(sw::PickNodeRef({ 100, 200, 400 }, 250) == -1);       // none within 2 %
    CHECK(sw::PickNodeRef({ 100, 102 }, 101) == 0);             // equally close -> lowest index
    CHECK(sw::PickNodeRef({ 0, 200 }, 200) == 1);               // unavailable entry skipped
    CHECK(sw::PickNodeRef({ 100 }, 0) == -1);
    CHECK(sw::PickNodeRef({ 100 }, 102.0, 0.02) == 0);          // 100 vs 102: 1.96 %
    CHECK(sw::PickNodeRef({ 100 }, 103.0, 0.02) == -1);
}

void TestPareto() {
    using P = std::array<double, 2>;
    // front: (1,5) (2,3) (4,1); dominated: (2,5) (3,3) (5,5)
    std::vector<P> pts{ { 1, 5 }, { 2, 3 }, { 4, 1 }, { 2, 5 }, { 3, 3 }, { 5, 5 } };
    CHECK((sw::ParetoFront(pts) == std::vector<std::size_t>{ 0, 1, 2 }));
    // exact duplicates are both kept; a point equal in one objective and worse in the other is dominated
    pts = { { 1, 1 }, { 1, 1 }, { 1, 2 }, { 2, 1 } };
    CHECK((sw::ParetoFront(pts) == std::vector<std::size_t>{ 0, 1 }));
    // ties on one axis, better on other: (1,3) and (2,3): (1,3) dominates
    pts = { { 2, 3 }, { 1, 3 } };
    CHECK((sw::ParetoFront(pts) == std::vector<std::size_t>{ 1 }));
    // single, empty, NaN dropped
    CHECK((sw::ParetoFront({ { 7, 7 } }) == std::vector<std::size_t>{ 0 }));
    CHECK(sw::ParetoFront({}).empty());
    CHECK((sw::ParetoFront({ { std::nan(""), 0 }, { 3, 3 } }) == std::vector<std::size_t>{ 1 }));
    // trade-off chain all on the front
    pts = { { 1, 4 }, { 2, 3 }, { 3, 2 }, { 4, 1 } };
    CHECK(sw::ParetoFront(pts).size() == 4);
}

std::string ModeBRow(const char* mesh, int shell, const char* kind, int nn, int ff, double ratio, double nodes,
                     double ms, double f) {
    char b[256];
    std::snprintf(b, sizeof b, "%s,0,%d,1,0,%s,%d,%d,ok,%.9g,1,1,1,1,1,%.9g,,,,,1,%.6f,%.6g\n", mesh, shell, kind, nn,
                  ff, nodes, ratio, f, ms);
    return b;
}

const char* kBHeader =
    "mesh,pose_index,shell,shell_scale,direction,kind,near_param,far_param,status,node_count,leaf_count,box_tests,"
    "tri_tests,cost_c,sah_cost,ratio_to_sah,sym_ref_param,sym_ref_nodes,sym_ref_cost,ratio_to_sym_ref,"
    "budget_within_tol,far_share,build_ms\n";

void TestParetoReadoutAndGate() {
    // Two views averaged for the same setting.
    std::string csv = kBHeader;
    csv += ModeBRow("bunny", 0, "leaf", 4, 4, 1.00, 1000, 10, 0.1);
    csv += ModeBRow("bunny", 0, "leaf", 4, 4, 1.02, 1000, 10, 0.3);   // mean ratio 1.01, f 0.2
    csv += ModeBRow("bunny", 0, "leaf", 4, 16, 1.015, 700, 9, 0.2);   // coarse far: 1.015 <= 1.01*1.01, nodes -30 %
    csv += ModeBRow("bunny", 0, "leaf", 16, 4, 1.20, 700, 9, 0.2);    // coarse near: worse C
    csv += ModeBRow("bunny", 0, "leaf", 2, 2, 1.30, 1500, 12, 0.2);   // dominated
    const auto agg0 = sw::AggregateModeB({ csv });
    CHECK(agg0.size() == 4);
    CHECK(std::fabs(agg0[0].meanRatio - 1.01) < 1e-12 && agg0[0].n == 2 && std::fabs(agg0[0].meanFarShare - 0.2) < 1e-12);

    auto rows = agg0;
    sw::MarkParetoFronts(rows);
    CHECK(rows[0].onFrontNodes);           // symmetric default: best C
    CHECK(rows[1].onFrontNodes);           // fewer nodes
    CHECK(!rows[2].onFrontNodes);          // (1.20, 700) dominated by (1.015, 700)
    CHECK(!rows[3].onFrontNodes);          // dominated
    CHECK(rows[1].onFrontBuild);
    const std::string pcsv = sw::ParetoCsv(rows);
    CHECK(Contains(pcsv, "coarse_far") && Contains(pcsv, "on_front_nodes"));

    // Gate: bunny wins on shells 0 and 1, a contrast mesh on shells 0 and 3, otherwise not.
    std::string g = kBHeader;
    for (int s : { 0, 1, 2 }) {
        g += ModeBRow("bunny", s, "leaf", 4, 4, 1.0, 1000, 10, 0.1);
        g += ModeBRow("bunny", s, "leaf", 4, 16, 1.005, s == 2 ? 900 : 700, 10, 0.1); // shell 2: only 10 % fewer nodes, same time
    }
    for (int s : { 0, 3 }) {
        g += ModeBRow("high", s, "depth", 48, 48, 1.0, 1000, 10, 0.4);
        g += ModeBRow("high", s, "depth", 48, 8, 1.0, 1000, 7, 0.4);  // 30 % less build time
    }
    auto gr = sw::AggregateModeB({ g });
    sw::MarkParetoFronts(gr);
    auto pg = sw::ParetoGate(gr);
    CHECK(pg.pass);
    CHECK(pg.winShells["bunny"] == 2 && pg.totalShells["bunny"] == 3);
    CHECK(pg.winShells["high"] == 2);
    CHECK(Contains(pg.text, "PASS"));

    // Contrast mesh only wins on one shell -> fail.
    std::string h = kBHeader;
    for (int s : { 0, 1 }) {
        h += ModeBRow("bunny", s, "leaf", 4, 4, 1.0, 1000, 10, 0.1);
        h += ModeBRow("bunny", s, "leaf", 4, 16, 1.0, 600, 10, 0.1);
    }
    h += ModeBRow("high", 0, "depth", 48, 48, 1.0, 1000, 10, 0.4);
    h += ModeBRow("high", 0, "depth", 48, 8, 1.0, 500, 5, 0.4);
    h += ModeBRow("high", 1, "depth", 48, 48, 1.0, 1000, 10, 0.4);
    h += ModeBRow("high", 1, "depth", 48, 8, 1.05, 500, 5, 0.4); // C too high
    pg = sw::ParetoGate(sw::AggregateModeB({ h }));
    CHECK(!pg.pass && Contains(pg.text, "FAIL") && pg.winShells["high"] == 1);

    // Coarse NEAR never counts as a win (P4).
    std::string c = kBHeader;
    for (int s : { 0, 1 }) {
        c += ModeBRow("bunny", s, "leaf", 4, 4, 1.0, 1000, 10, 0.1);
        c += ModeBRow("bunny", s, "leaf", 16, 4, 1.0, 400, 3, 0.1);
        c += ModeBRow("high", s, "leaf", 4, 4, 1.0, 1000, 10, 0.1);
        c += ModeBRow("high", s, "leaf", 16, 4, 1.0, 400, 3, 0.1);
    }
    CHECK(!sw::ParetoGate(sw::AggregateModeB({ c })).pass);
    // Empty input fails cleanly.
    CHECK(!sw::ParetoGate({}).pass);
}

const char* kAHeader =
    "mesh,pose_index,shell,shell_scale,direction,d_near,d_far,status,root_axis,root_t,plane_count,node_count,"
    "leaf_count,box_tests,tri_tests,cost_c,sah_cost,root_only_cost,ratio_to_sah,sym_ref_c,sym_ref_planes,"
    "sym_ref_cost,ratio_to_sym_ref,budget_exact,plane_gap,build_ms\n";

std::string ModeARow(const char* mesh, int shell, int dn, int df, double ratioSah, double ratioRef, int exact) {
    char b[256];
    std::snprintf(b, sizeof b, "%s,0,%d,1,0,%d,%d,ok,0,0,3,1,1,1,1,1,1,1,%.9g,0,3,1,%.9g,%d,0,1\n", mesh, shell, dn, df,
                  ratioSah, ratioRef, exact);
    return b;
}

void TestModeAGateAndReport() {
    std::string a = kAHeader;
    for (const char* mesh : { "bunny", "high" }) {
        for (int s : { 0, 1 }) {
            a += ModeARow(mesh, s, 1, 1, 0.97, 1.0, 1);
            a += ModeARow(mesh, s, 2, 0, 0.96, 0.985, 1);   // wins by 1.5 %
            a += ModeARow(mesh, s, 0, 2, 0.96, 0.995, 1);   // only 0.5 %
            a += ModeARow(mesh, s, 3, 0, 0.90, 0.80, 0);    // inexact budget: not eligible
        }
    }
    auto sh = sw::AggregateModeA({ a });
    CHECK(sh.size() == 4);
    CHECK(sh[0].win && sh[0].bestNear == 2 && sh[0].bestFar == 0);
    CHECK(std::fabs(sh[0].cell[1][1].meanRatioSah - 0.97) < 1e-12);
    CHECK(sh[0].cell[3][0].nExact == 0 && sh[0].cell[0][2].nExact == 1);
    auto g = sw::ModeAGate(sh);
    CHECK(g.pass && Contains(g.text, "USEFUL") && !Contains(g.text, "NOT USEFUL"));

    // Only the bunny wins -> not useful.
    std::string b = kAHeader;
    for (int s : { 0, 1 }) {
        b += ModeARow("bunny", s, 2, 0, 0.96, 0.98, 1);
        b += ModeARow("high", s, 2, 0, 0.96, 1.02, 1);
    }
    g = sw::ModeAGate(sw::AggregateModeA({ b }));
    CHECK(!g.pass && Contains(g.text, "NOT USEFUL"));
    // A win on a single shell is not enough.
    std::string c = kAHeader;
    c += ModeARow("bunny", 0, 2, 0, 0.9, 0.9, 1);
    c += ModeARow("bunny", 1, 2, 0, 0.9, 1.0, 1);
    c += ModeARow("high", 0, 2, 0, 0.9, 0.9, 1);
    c += ModeARow("high", 1, 2, 0, 0.9, 0.9, 1);
    CHECK(!sw::ModeAGate(sw::AggregateModeA({ c })).pass);
    // Diagonal never counts as asymmetry.
    std::string d = kAHeader;
    for (const char* m : { "bunny", "high" })
        for (int s : { 0, 1 }) d += ModeARow(m, s, 2, 2, 0.9, 0.5, 1);
    CHECK(!sw::ModeAGate(sw::AggregateModeA({ d })).pass);
    CHECK(!sw::ModeAGate({}).pass);

    // Report contains every section, heat maps and computed verdicts.
    sw::ReportInput in;
    in.command = "nosp_depth_budget_sweep --out X";
    in.modeACsv = { a };
    in.modeBCsv = { std::string(kBHeader) + ModeBRow("bunny", 0, "leaf", 4, 4, 1.0, 1000, 10, 0.1) +
                    ModeBRow("bunny", 0, "leaf", 4, 16, 1.0, 600, 9, 0.1) };
    in.farShareCsv = { "mesh,pose_index,far_share\nbunny,0,0.1\nhigh,0,0.15\n" };
    const std::string rep = sw::BuildReport(in);
    CHECK(Contains(rep, "# Depth budget sweep report") && Contains(rep, "nosp_depth_budget_sweep --out X"));
    CHECK(Contains(rep, "Far-share pre-gate") && Contains(rep, "PASS"));
    CHECK(Contains(rep, "| dNear \\ dFar | 0 | 1 | 2 | 3 |") && Contains(rep, "0.9700"));
    CHECK(Contains(rep, "Mode A decision gate") && Contains(rep, "USEFUL"));
    CHECK(Contains(rep, "Pareto gate") && Contains(rep, "Not covered") && Contains(rep, "occlusion-camera-motion-cost"));
    // Empty report still builds with explicit "not supplied" notes.
    const std::string empty = sw::BuildReport({});
    CHECK(Contains(empty, "pre-gate not evaluated") && Contains(empty, "No mode A rows") && Contains(empty, "No mode B rows"));
}

} // namespace

int main() {
    TestMedian();
    TestPreGate();
    TestFarShareCsv();
    TestGrids();
    TestNodeRef();
    TestPareto();
    TestParetoReadoutAndGate();
    TestModeAGateAndReport();
    std::printf("depth_budget_sweep: %d checks, %d failures\n", g_checks, g_fail);
    std::printf(g_fail == 0 ? "PASS\n" : "FAIL\n");
    return g_fail == 0 ? 0 : 1;
}
